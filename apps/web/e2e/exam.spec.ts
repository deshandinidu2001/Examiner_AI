import { expect, test, type Page } from "@playwright/test";
import type { ExamMode, ExamView, QuizItem, TimerRule } from "../app/lib/exam";
import { sourcePdf } from "./fixtures/source-pdf";

async function fixtureApi(page: Page, withSource = false) {
  const subject = { id: 2, slug: "science", name_en: "Science", name_si: "විද්‍යාව" };
  const papers = [
    { id: 10, document_id: 11, year: 2025, type: "mcq", available_questions: 2 },
    { id: 20, document_id: 11, year: 2025, type: "essay", available_questions: 2 },
  ].map((paper) => ({ ...paper, subject_id: 2, duration_minutes: 8, status: "ready" }));
  let state: ExamView | undefined;
  await page.route("**/api/**", async (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    const method = request.method();
    if (path === "/api/auth/refresh") {
      await route.fulfill({ json: {
        access_token: "original-fixture-bearer", expires_in: 600,
        account: { id: 1, email: "exam@example.org", preferred_language: "en", role: "student" },
      } });
      return;
    }
    if (path === "/api/subjects" || path === "/api/exam/papers") {
      await route.fulfill({ json: path.endsWith("subjects") ? [subject] : papers });
      return;
    }
    if (path === "/api/documents/11/pdf") {
      return route.fulfill({ contentType: "application/pdf", body: sourcePdf() });
    }
    if (path === "/api/sessions" && method === "POST") {
      const settings = request.postDataJSON() as {
        mode: ExamMode;
        timer_mode: ExamView["timer_mode"];
        on_expiry: TimerRule | null;
      };
      const now = Date.now();
      const quiz = settings.mode === "mcq";
      const questions: QuizItem[] = [1, 2].map((position) => ({
        id: position, number: position, part: "", position, type: quiz ? "mcq" : "essay", source: "past_paper",
        text: quiz ? withSource && position === 2 ? "" : "Which container holds rainwater?" : "වැසි ජලය රැස් කිරීම විස්තර කරන්න.",
        ...(quiz && withSource ? { source_document_id: 11, source_pdf_page: 1 } : {}),
        marks: "1", selected_option_id: null, answer_text: null, flagged: false, locked: false,
        options: quiz ? [
          { id: position * 10 + 1, label: "A", text: "A water tank" },
          { id: position * 10 + 2, label: "B", text: "A sheet of paper" },
        ].map((option) => withSource && position === 2 ? { ...option, text: "" } : option) : [],
        question_deadline_at: settings.timer_mode === "per_question" && position === 1
          ? new Date(now + 150000).toISOString() : null,
        time_spent: 0,
      }));
      state = {
        ...settings, id: 25, status: "active", current_position: 1,
        paper: { document_id: 11, year: 2025, expected_questions: 40 },
        server_now: new Date(now).toISOString(), started_at: new Date(now).toISOString(),
        deadline_at: new Date(now + 420000).toISOString(), question_warning: false, questions,
      };
      await route.fulfill({ status: 201, json: state });
      return;
    }
    if (!state) {
      await route.fulfill({ status: 404, json: {} });
      return;
    }
    if (path.includes("/answers/")) {
      const id = Number(path.split("/").at(-1));
      const update = request.postDataJSON() as { option_id?: number; flagged?: boolean; answer_text?: string };
      const question = state.questions.find((item) => item.id === id);
      if (question) {
        if (update.option_id !== undefined) question.selected_option_id = update.option_id;
        if (update.flagged !== undefined) question.flagged = update.flagged;
        if (update.answer_text !== undefined) question.answer_text = update.answer_text.normalize("NFC");
      }
    } else if (path.endsWith("/advance")) {
      state.current_position = (request.postDataJSON() as { position: number }).position;
    } else if (path.endsWith("/submit") || path.endsWith("/result")) {
      state.status = "submitted";
      const questions = state.questions.map((item) => ({
        position: item.position, awarded: item.selected_option_id ? "1" : "0",
        possible: "1", time_spent: 15, selected_option_id: item.selected_option_id, correct_option_id: 11,
      }));
      await route.fulfill({ json: { attempt_id: 12, earned_marks: "1", possible_marks: "2",
        pending: state.mode === "essay", questions, topics: [] } });
      return;
    }
    await route.fulfill({ json: state });
  });
  return () => state;
}

test("a student can set up, flag, and submit a timed MCQ", async ({ page }) => {
  await fixtureApi(page);
  await page.goto("/");
  await page.getByRole("button", { name: "Timed practice", exact: true }).click();
  await expect(page.getByRole("button", { name: "Admin", exact: true })).toHaveCount(0);
  const sidebar = page.getByRole("navigation", { name: "Workspace" });
  await expect(page.getByRole("button", { name: "Sign out" })).toBeVisible();
  await page.getByRole("button", { name: "Hide sidebar" }).click();
  await expect(sidebar).toBeHidden();
  await page.reload();
  await expect(page.getByRole("button", { name: "Show sidebar" })).toHaveAttribute("aria-expanded", "false");
  await page.getByRole("button", { name: "Show sidebar" }).click();
  await expect(sidebar).toBeVisible();
  await page.getByRole("radio", { name: "Total and per question" }).check();
  await page.getByRole("button", { name: "Start practice" }).click();
  await expect(page.getByText("Past paper · 2025", { exact: true })).toBeVisible();
  await expect(page.getByLabel("Time remaining")).toBeVisible();
  await expect(page.getByLabel("Question time", { exact: true })).toBeVisible();
  await page.getByRole("radio", { name: /A water tank/ }).check();
  await page.getByRole("button", { name: "Flag for review" }).click();
  await expect(page.getByRole("button", { name: "Question 1", exact: true }))
    .toHaveAttribute("data-flagged", "true");
  await page.getByRole("button", { name: "Next question" }).click();
  await expect(page.getByRole("heading", { name: "Question 2 / 2" })).toBeVisible();
  await page.getByRole("button", { name: "Submit practice" }).click();
  await expect(page.getByRole("heading", { name: "Practice results" })).toBeVisible();
  await expect(page.getByText("1 / 2 marks")).toBeVisible();
});

test("MCQ practice puts answers beside the original PDF and follows the selected question", async ({ page }) => {
  await page.setViewportSize({ width: 1366, height: 768 });
  const snapshot = await fixtureApi(page, true);
  await page.goto("/");
  await page.getByRole("button", { name: "Timed practice", exact: true }).click();
  await page.getByRole("button", { name: "Start practice" }).click();
  const paper = page.getByRole("region", { name: "Original paper" });
  const canvas = paper.locator("canvas");
  const radio = page.getByRole("radio", { name: /A water tank/ });
  await expect(canvas).toBeVisible({ timeout: 15000 });
  const paperBox = (await paper.boundingBox())!;
  const radioBox = (await radio.boundingBox())!;
  expect(paperBox.x + paperBox.width).toBeLessThan(radioBox.x);
  expect(radioBox.y + radioBox.height).toBeLessThan(768);
  await radio.check();
  await expect.poll(() => snapshot()?.questions[0].selected_option_id).toBe(11);
  await paper.getByRole("button", { name: "Next page" }).click();
  await expect(paper.getByRole("status")).toHaveText("Page 2 / 2");
  await page.getByRole("button", { name: "Next question" }).click();
  await expect(paper.getByRole("status")).toHaveText("Page 1 / 2");
  await expect(page.getByRole("radio", { name: "Printed option A" })).toBeVisible();

  await page.getByRole("button", { name: "Hide sidebar" }).click();
  expect((await paper.boundingBox())!.width).toBeGreaterThan(paperBox.width);
  await page.setViewportSize({ width: 390, height: 844 });
  await expect(canvas).toBeVisible();
  const mobilePaper = (await paper.boundingBox())!;
  const mobileChoice = (await page.getByRole("radio", { name: "Printed option A" }).boundingBox())!;
  expect(mobilePaper.y + mobilePaper.height).toBeLessThan(mobileChoice.y);
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
});

test("a Sinhala essay answer survives autosave and browser reload", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.clock.install();
  const snapshot = await fixtureApi(page);
  await page.goto("/");
  await page.getByRole("button", { name: "Show sidebar" }).click();
  await page.getByRole("button", { name: "Timed practice", exact: true }).click();
  await page.getByLabel("Question type").selectOption("essay");
  await page.getByRole("button", { name: "Start practice" }).click();
  await page.getByRole("button", { name: "Show sidebar" }).click();
  await page.getByRole("button", { name: "සිංහල", exact: true }).click();
  await page.getByRole("button", { name: "පැති තීරුව සඟවන්න" }).click();
  const draft = "ශ්‍රී ලංකාවේ වැසි ජලය බඳුනක රැස් කරයි.";
  await page.getByRole("textbox", { name: "ඔබේ රචනා පිළිතුර" }).fill(draft);
  await page.clock.fastForward(12500);
  await expect(page.getByText("සුරකින ලදී", { exact: true })).toBeVisible();
  expect(snapshot()?.questions[0].answer_text).toBe(draft);
  await page.reload();
  await expect(page.getByRole("textbox", { name: "Your essay answer" })).toHaveValue(draft);
});
