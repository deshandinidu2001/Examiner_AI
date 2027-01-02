import { expect, test, type Page } from "@playwright/test";
import type { ExamMode, ExamView, QuizItem, TimerRule } from "../app/lib/exam";
import { preview } from "./preview";
import { sourcePdf } from "./fixtures/source-pdf";

async function fixtureApi(
  page: Page, withSource = false, lookupReady?: Promise<void>, transcriptions?: string[],
) {
  const subject = { id: 2, slug: "science", name_en: "Science", name_si: "විද්‍යාව" };
  const history = { id: 3, slug: "history", name_en: "History", name_si: "ඉතිහාසය" };
  const papers = [
    { id: 10, document_id: 11, year: 2025, type: "mcq", available_questions: 2 },
    { id: 20, document_id: 11, year: 2025, type: "essay", available_questions: 2 },
  ].map((paper) => ({ ...paper, subject_id: 2, duration_minutes: 8, status: "ready" }));
  let state: ExamView | undefined;
  await page.route("**/api/**", async (route) => {
    const request = route.request();
    const { pathname: path, searchParams } = new URL(request.url());
    const method = request.method();
    if (path === "/api/auth/refresh") {
      await route.fulfill({ json: {
        access_token: "original-fixture-bearer", expires_in: 600,
        account: { id: 1, email: "exam@example.org", preferred_language: "en", role: "student" },
      } });
      return;
    }
    if (path === "/api/subjects" || path === "/api/exam/papers") {
      await route.fulfill({ json: path.endsWith("subjects") ? [subject, history] : papers });
      return;
    }
    if (path === "/api/exam/resume") {
      return route.fulfill({ json: state?.status === "active" ? {
        id: state.id, mode: state.mode, subject_id: 2, year: 2025, remaining_seconds: 420,
      } : null });
    }
    if (path === "/api/exam/chapters") return route.fulfill({json:searchParams.get("subject_id")==="3"?
      [{id:12,grade:10,name:"Ancient kingdoms",sections:[],years:{2024:2,2025:1}}]:
      [{id:9,grade:10,name:"Water and resources",sections:["Storage"],years:{2025:2}}]});
    if (path === "/api/exam/topics") return route.fulfill({ json: [
      { id: 9, name: "Water and resources", available_questions: 2 },
    ] });
    if (path === "/api/exam/lecture-topics") return route.fulfill({ json: searchParams.get("subject_id") === "3" ? [
      { id: 12, name: "Ancient kingdoms", paper_years: [
        { year: 2025, available_questions: 3 }, { year: 2024, available_questions: 2 },
      ] },
    ] : [{ id: 9, name: "Water and resources", paper_years: [{ year: 2025, available_questions: 2 }] }] });
    if (path === "/api/documents/11/pdf" || path === "/api/documents/12/pdf") {
      return route.fulfill({ contentType: "application/pdf", body: sourcePdf() });
    }
    if (path === "/api/study/models") return route.fulfill({ json: {
      default: "local", models: [
        { id: "local", name: "Local (Ollama)", available: true },
        { id: "gemini-3.5-flash-lite", name: "Gemini 3.5 Flash-Lite", available: true },
      ],
    } });
    if (path === "/api/practice/generate") return route.fulfill({ json: {
      question_id: 31, document_id: 12, pdf_page: 2, book: "Water textbook",
    } });
    if (path === "/api/sessions" && method === "POST") {
      const settings = request.postDataJSON() as {
        mode: ExamMode;
        timer_mode: ExamView["timer_mode"];
        on_expiry: TimerRule | null;
        source?: string;
      };
      const now = Date.now();
      const quiz = settings.mode === "mcq";
      const questions: QuizItem[] = [1, 2].map((position) => ({
        id: position, number: settings.source === "lecture" ? position + 13 : position,
        part: "", position, type: quiz ? "mcq" : "essay", source: "past_paper",
        text: quiz ? withSource && position === 2 ? "" : "Which container holds rainwater?" : "වැසි ජලය රැස් කිරීම විස්තර කරන්න.",
        ...(withSource ? { source_document_id: 11, source_pdf_page: transcriptions ? position : quiz ? 1 : 2 } : {}),
        transcription_html: transcriptions?.[position - 1],
        ...(withSource && quiz ? { source_regions: [
          { left: 100, top: 100 * position, right: 900, bottom: 100 * position + 125 },
        ] } : {}),
        ...(settings.source === "lecture" ? {
          source_document_id: 11, source_pdf_page: 2, source_year: 2025, topic_name: "Water and resources",
        } : {}),
        marks: "1", selected_option_id: null, answer_text: null, flagged: false, locked: false,
        options: quiz ? [
          { id: position * 10 + 1, position: 1, label: "A", text: "A water tank" },
          { id: position * 10 + 2, position: 2, label: "B", text: "A sheet of paper" },
          ...(withSource ? [
            { id: position * 10 + 3, position: 3, label: "C", text: "A plant" },
            { id: position * 10 + 4, position: 4, label: "D", text: "A pencil" },
          ] : []),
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
    if (path === "/api/sessions/25/review/2") {
      const correct_options = [{ id: 21, position: 1, label: "A", text: "A water tank" }];
      if (searchParams.get("include_textbook") === "false") {
        return route.fulfill({ json: { correct_options, paper: { document_id: 11, pdf_page: 1 } } });
      }
      await lookupReady;
      return route.fulfill({ json: {
        correct_options,
        location: {
          document_id: 12, book: "Water textbook", pdf_page: 2, printed_page: "7",
          quote: "A water tank holds rainwater.",
          chapter: "Water in our environment", section: "Collecting rainwater",
          topic: "Rainwater storage", match: "topic",
        },
        topic: "Rainwater storage",
        paper: null,
      } });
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
        question_id: item.id, position: item.position, awarded: item.selected_option_id ? "1" : "0",
        possible: "1", time_spent: 15, selected_option_id: item.selected_option_id, correct_option_id: 11,
      }));
      await route.fulfill({ json: { session_id: 25, attempt_id: 12, earned_marks: "1", possible_marks: "2",
        pending: state.mode === "essay", questions, topics: [] } });
      return;
    }
    await route.fulfill({ json: state });
  });
  return () => state;
}

test("a lesson pack opens offline and syncs an original quiz after reconnect", async ({ page, context }) => {
  await fixtureApi(page);
  const lesson = { id: 71, document_id: 11, grade: 10, title: "Water storage fixture", chapter: "Water",
    language: "si", position: 1, description: "A clean tank protects stored water", mcqs: 1, written: 0,
    content: { key_theory: [], notes: {}, examples: [], references: [{ pdf_page: 1, label: "Water" }],
      sections: [{ title: "Tank", paragraphs: ["Use a clean tank."] }] } };
  const packId = "f2c39ea7-f37a-4493-b69e-22479681a119";
  let synced = 0;
  await page.route(/\/api\/lessons\/71(?:[/?]|$)/, route => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith("/progress")) return route.fulfill({ json: { reading: "in_progress", checks: [] } });
    if (path.endsWith("/drill")) return route.fulfill({ json: [] });
    if (path.endsWith("/studio")) return route.fulfill({ json: {} });
    return route.fulfill({ json: lesson });
  });
  await page.route("**/api/offline/packs/71", route => route.fulfill({ status: 201, json: {
    id: packId, lesson_id: lesson.id, title: lesson.title, owner: 1, language: "si",
    expires_at: new Date(Date.now() + 86400000).toISOString(), notes: ["පිරිසිදු ටැංකියක් භාවිත කරන්න."],
    questions: [{ prompt: "Which tank is suitable?", choices: { 21: "Clean tank", 22: "Broken tank" }, correct: [21] }],
  } }));
  await page.route("**/api/offline/sync", route => {
    expect(route.request().headers().authorization).toBe("Bearer original-fixture-bearer");
    expect(route.request().postDataJSON()).toMatchObject({ pack_id: packId, choices: [21] });
    synced += 1;
    return route.fulfill({ json: { correct: 1, total: 1 } });
  });

  await page.goto("/subjects/science/lessons/71");
  await page.getByRole("button", { name: "Download for offline revision" }).click();
  await page.getByRole("link", { name: "Open downloaded packs" }).click();
  await expect(page.getByRole("heading", { name: lesson.title })).toBeVisible();
  await context.setOffline(true);
  await page.reload({ waitUntil: "domcontentloaded" });
  await expect(page.getByText(/Offline · Quiz results/)).toBeVisible();
  await page.getByText("Short notes", { exact: true }).click();
  await expect(page.getByText("පිරිසිදු ටැංකියක් භාවිත කරන්න.")).toBeVisible();
  await page.getByText("Flashcards", { exact: true }).click();
  const cards = page.locator("details").filter({ has: page.locator("summary", { hasText: /^Flashcards$/ }) });
  await cards.getByText("Which tank is suitable?").click();
  await expect(cards.getByText("Clean tank")).toBeVisible();
  await page.getByText("Quiz", { exact: true }).click();
  await page.getByRole("radio", { name: "Clean tank", exact: true }).check();
  await page.getByRole("button", { name: "Check answers" }).click();
  await expect(page.locator("output")).toHaveText("1 / 1");
  expect(synced).toBe(0);
  await context.setOffline(false);
  await expect(page.getByText("Quiz results synced")).toBeVisible();
  expect(synced).toBe(1);
  await page.evaluate(() => localStorage.setItem("examiner.offline.owner", "2"));
  await page.reload();
  await expect(page.getByText(/No packs for the signed-in account/)).toBeVisible();
  await page.evaluate(() => localStorage.setItem("examiner.offline.owner", "1"));
  await page.reload();
  await page.getByRole("button", { name: "Delete download" }).click();
  await expect(page.getByRole("heading", { name: lesson.title })).toHaveCount(0);
});

async function startPaper(page:Page, mode="MCQ") {
  await page.getByRole("button",{name:mode+" Paper",exact:true}).click();
  await page.getByRole("button",{name:/2025/}).click();
  await page.getByRole("button",{name:"Start exam"}).click();
}

async function openPaper(page: Page) {
  await page.goto("/");
  await page.getByRole("button", { name: /^Science/ }).click();
  await page.getByRole("button", { name: "Paper Practice" }).click();
}

test("Word transcription renders in the question pane with numbered answers", async ({ page }) => {
  const readState = await fixtureApi(page, true, undefined, [
    "<p>1. ජලය</p><table><tbody><tr><td>(1) H<sub>2</sub>O</td></tr></tbody></table>",
    "<p>2. දෙවන ප්‍රශ්නය</p>",
  ]);
  await openPaper(page);
  await startPaper(page);
  const question = page.locator(".word-question");
  await expect(question).toContainText("1. ජලය");
  await expect(question.locator("table sub")).toHaveText("2");
  await expect(page.locator(".document-viewport")).toHaveCount(0);
  await page.getByRole("radio", { name: "Answer 1", exact: true }).check();
  await expect.poll(() => readState()?.questions[0].selected_option_id).toBe(11);
  await page.getByRole("button", { name: "read the original paper question" }).click();
  const original = page.getByRole("dialog");
  await expect(original.locator("canvas")).toBeVisible();
  await expect(original.getByRole("status")).toHaveText("Page 1 / 2");
  await page.keyboard.press("Escape");
  await expect(original).toHaveCount(0);
  await expect(page.getByRole("radio", { name: "Answer 1", exact: true })).toBeChecked();
  await page.getByRole("button", { name: "Next question" }).click();
  await expect(question).toContainText("2. දෙවන ප්‍රශ්නය");
  await expect(question).not.toContainText("1. ජලය");
  await page.setViewportSize({ width: 390, height: 844 });
  await expect(question).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
  await page.getByRole("button", { name: "read the original paper question" }).click();
  await expect(original.getByRole("status")).toHaveText("Page 2 / 2");
});

test("contextual header supports keyboard, language, account actions and sign-out retry", async ({ page }) => {
  await fixtureApi(page);
  let logoutCount = 0;
  await page.route("**/api/auth/logout", (route) => route.fulfill({ status: ++logoutCount === 1 ? 503 : 204 }));
  await page.goto("/");
  const header = page.getByRole("banner");
  const account = header.getByRole("button", { name: "Account" });
  await expect(header.getByRole("heading", { name: "Examiner AI" })).toBeVisible();
  await expect(page.locator(".workspace-sidebar, .sidebar-toggle, .workspace-nav")).toHaveCount(0);
  await account.focus();
  await page.keyboard.press("Enter");
  await expect(header.getByText("exam@example.org")).toBeVisible();
  await expect(header.getByRole("button", { name: "Admin", exact: true })).toHaveCount(0);
  await page.keyboard.press("Tab");
  await expect(header.getByRole("button", { name: "O/L Readiness Check" })).toBeFocused();
  for (const name of ["My classes", "My subscription", "Skill practice", "Offline revision"]) {
    await page.keyboard.press("Tab");
    await expect(header.getByRole("link", { name, exact: true })).toBeFocused();
  }
  await page.keyboard.press("Tab");
  await expect(header.getByRole("button", { name: "Sign out" })).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(account).toBeFocused();
  await expect(account).toHaveAttribute("aria-expanded", "false");
  await page.setViewportSize({ width: 320, height: 720 });
  await account.click();
  await header.getByRole("button", { name: "සිංහල" }).click();
  await expect(header.getByText("exam@example.org")).toBeHidden();
  await header.getByRole("button", { name: "ගිණුම" }).click();
  await expect(header.getByRole("button", { name: "ඉවත් වන්න" })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(320);
  await header.getByRole("button", { name: "English" }).click();
  await account.click();
  await header.getByRole("button", { name: "Sign out" }).click();
  await expect(header.getByRole("alert")).toBeVisible();
  await header.getByRole("button", { name: "Sign out" }).click();
  await expect(page.getByRole("heading", { name: "Welcome back" })).toBeVisible();
  await expect(header).toHaveCount(0);
});

test("a student can set up, flag, and submit a timed MCQ", async ({ page }) => {
  const lookup = Promise.withResolvers<void>();
  await fixtureApi(page, false, lookup.promise);
  await openPaper(page);
  await page.reload();
  await expect(page.getByRole("banner").getByRole("button", { name: "Science" })).toBeVisible();
  await expect(page.getByRole("main").locator(".choices .choice")).toHaveCount(3);
  await expect(page.getByRole("button", { name: "Browse PDFs in Library" })).toBeVisible();
  await startPaper(page);
  await expect(page.getByText("Past paper · 2025", { exact: true })).toBeVisible();
  await expect(page.getByLabel("Time remaining")).toBeVisible();
  await expect(page.getByLabel("Question time", { exact: true })).toHaveCount(0);
  await page.getByRole("radio", { name: /A water tank/ }).check();
  await page.getByRole("button", { name: "Flag for review" }).click();
  await expect(page.getByRole("button", { name: "Question 1", exact: true }))
    .toHaveAttribute("data-flagged", "true");
  await page.getByRole("button", { name: "Next question" }).click();
  await expect(page.getByRole("heading", { name: "Question 2 / 2" })).toBeVisible();
  await page.getByRole("button", { name: "Submit practice" }).click();
  await expect(page.getByRole("dialog")).toContainText("Unanswered");
  await page.getByRole("button",{name:"Confirm submission"}).click();
  await expect(page.getByRole("heading", { name: "Practice results" })).toBeVisible();
  await expect(page.locator(".result-header").getByRole("button", { name: "Start another exam" })).toBeVisible();
  await expect(page.getByText("1 / 2 marks")).toBeVisible();
  await page.getByRole("button",{name:"Skipped · 1"}).click();
  await expect(page.locator(".answer-card")).toHaveCount(1);
  await page.getByRole("button",{name:"All · 2"}).click();
  await preview(page,12);
  await page.getByRole("button", { name: "Review answer", exact: true }).click();
  try {
    await expect(page.getByText("1 · A water tank", { exact: true })).toBeVisible();
    await expect(page.getByRole("button", { name: "Original paper · Page 1" })).toBeVisible();
    await expect(page.getByText("Searching textbooks…")).toBeVisible();
    await expect(page.getByText("A water tank holds rainwater.")).toHaveCount(0);
  } finally {
    lookup.resolve();
  }
  await expect(page.getByText("A water tank holds rainwater.")).toBeVisible();
  await expect(page.getByText("Topic covered · Rainwater storage")).toBeVisible();
  await expect(page.getByText("Water in our environment", { exact: true })).toBeVisible();
  await expect(page.getByText("Collecting rainwater", { exact: true })).toBeVisible();
  await expect(page.getByText("Related textbook passage for this topic")).toBeVisible();
  await page.getByRole("button", { name: "Open textbook page · Water textbook (Page 7)" }).click();
  const viewer = page.getByRole("dialog", { name: "Water textbook" });
  await expect(viewer.getByRole("status")).toHaveText("Page 2 / 2");
  await expect(viewer.locator('[data-pdf-page="2"] canvas')).toBeInViewport();
});

test("MCQ practice puts answers beside the original PDF and follows the selected question", async ({ page }) => {
  await page.setViewportSize({ width: 1366, height: 768 });
  const snapshot = await fixtureApi(page, true);
  await openPaper(page);
  await startPaper(page);
  const paper = page.getByRole("region", { name: "Original paper" });
  const canvas = paper.locator("canvas");
  const radio = page.getByRole("radio", { name: "Answer 1", exact: true });
  await expect(canvas).toBeVisible({ timeout: 15000 });
  await preview(page,7);
  const crop = paper.locator(".document-region");
  await expect(crop).toBeVisible();
  expect((await crop.boundingBox())!.height).toBeLessThan((await canvas.boundingBox())!.height);
  await expect(page.getByRole("heading", { name: "Original question 1", exact: true })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Question 1 / 2", exact: true })).toHaveCount(0);
  await expect(page.getByRole("radio", { name: /^Answer [1-4]$/ })).toHaveCount(4);
  await expect(page.locator(".quiz-main").getByText("Which container holds rainwater?")).toHaveCount(0);
  const paperBox = (await paper.boundingBox())!;
  const radioBox = (await radio.boundingBox())!;
  expect(paperBox.x + paperBox.width).toBeLessThan(radioBox.x);
  expect(radioBox.y + radioBox.height).toBeLessThan(768);
  await radio.check();
  await expect.poll(() => snapshot()?.questions[0].selected_option_id).toBe(11);
  await paper.getByRole("button", { name: "Full page" }).click();
  await expect(crop).toHaveCount(0);
  await paper.getByRole("button", { name: "Next page" }).click();
  await expect(paper.getByRole("status")).toHaveText("Page 2 / 2");
  await page.getByRole("button", { name: "read the original paper question" }).click();
  await expect(paper.getByRole("status")).toHaveText("Page 1 / 2");
  await expect(paper.locator(".document-question-outline")).toBeVisible();
  await expect(paper).toBeFocused();
  await page.getByRole("button", { name: "Next question" }).click();
  await expect(paper.getByRole("status")).toHaveText("Page 1 / 2");
  await expect(crop).toBeVisible();
  await expect(page.getByRole("heading", { name: "Original question 2", exact: true })).toBeVisible();
  await page.getByRole("radio", { name: "Answer 4", exact: true }).check();
  await expect.poll(() => snapshot()?.questions[1].selected_option_id).toBe(24);

  expect(paperBox.x).toBeLessThan(24);
  expect(paperBox.y + paperBox.height).toBeLessThanOrEqual(768);
  await page.setViewportSize({ width: 390, height: 844 });
  await expect(canvas).toBeVisible();
  const mobilePaper = (await paper.boundingBox())!;
  const mobileChoice = (await radio.boundingBox())!;
  expect(mobilePaper.y + mobilePaper.height).toBeLessThan(mobileChoice.y);
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
});

test("an essay opens its original paper beside the editor", async ({ page }) => {
  await fixtureApi(page, true);
  await page.setViewportSize({ width: 1366, height: 768 });
  await openPaper(page);
  await startPaper(page,"Essay");
  const paper = page.getByRole("region", { name: "Original paper" });
  await expect(paper.getByRole("status")).toHaveText("Page 2 / 2", { timeout: 15000 });
  const box = (await paper.boundingBox())!;
  const field = (await page.getByRole("textbox", { name: "Your essay answer" }).boundingBox())!;
  expect(box.x + box.width).toBeLessThan(field.x);
});

test("Mark Recovery compares a saved Sinhala rewrite with the original written result", async ({ page }) => {
  await fixtureApi(page, true);
  await page.setViewportSize({ width: 360, height: 800 });
  const label = "වැසි ජලය රැස් කිරීම";
  const point = { position: 1, text: label, awarded: "0", possible: "1", evidence: null, location: null };
  const original = {
    answer: "ජලය අවශ්‍යයි.",
    feedback: { awarded: "0", possible: "1", points: [point], model_answer: label },
  };
  await page.route("**/api/sessions/25/submit", route => route.fulfill({ json: {
    session_id: 25, attempt_id: 12, earned_marks: "0", possible_marks: "1", pending: false,
    questions: [{ question_id: 1, position: 1, awarded: "0", possible: "1", time_spent: 15,
      selected_option_id: null, correct_option_id: null, feedback: { essay: original.feedback } }],
    topics: [],
  } }));
  const rewritten = "වැසි ජලය රැස් කිරීම සඳහා ටැංකියක් භාවිත කරයි.";
  await page.route("**/api/sessions/25/recovery/1", route => {
    const posting = route.request().method() === "POST";
    if (posting) expect(route.request().postDataJSON().answer).toBe(rewritten);
    return route.fulfill({ json: { question: "ජලය රැස් කරන්නේ කෙසේද?",
      original, rewrite: posting ? { answer: rewritten, feedback: { ...original.feedback, awarded: "1",
        points: [{ ...point, awarded: "1", evidence: label }] } } : null } });
  });
  await openPaper(page);
  await startPaper(page, "Essay");
  await page.getByRole("button", { name: "Submit practice" }).click();
  await page.getByRole("button", { name: "Confirm submission" }).click();
  await page.getByText("Mark Recovery", { exact: true }).click();
  const compare = page.locator(".recovery-panel");
  await expect(compare.getByText(original.answer)).toBeVisible();
  await compare.getByRole("textbox", { name: "Your rewrite" }).fill(rewritten);
  await compare.getByRole("button", { name: "Check rewrite" }).click();
  await expect(compare.getByRole("status")).toHaveText("Recovered marks +1");
  await expect(compare.getByText("Before 0 / 1 · After 1 / 1")).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(360);
});

test("Science Part II loads numbered answer spaces and opens the original page", async ({ page }) => {
  await fixtureApi(page, true);
  const now = new Date();
  const session = {
    id: 35, mode: "essay", status: "active", current_position: 1, questions: [],
    booklet: { subject: "science", count: 2, start_page: 1, scheme_start: 1, pages: { 2: 2 }, maps: [] },
    paper: { document_id: 11, year: 2025 }, started_at: now.toISOString(),
    server_now: now.toISOString(), deadline_at: new Date(+now + 600000).toISOString(),
  };
  const questions = [
    { number: 1, labels: ["1. (A) (i)", "1. (A) (ii) (a)"], html: "<p>1. මුල් ප්‍රශ්නය</p>" },
    { number: 2, labels: ["2. (B) (i)"], html: "<p>2. දෙවන ප්‍රශ්නය</p><table><tbody><tr><td>Cell</td></tr></tbody></table>" },
  ];
  let script: unknown = { type: "doc", content: [{ type: "paragraph" }] };
  await page.route("**/api/exam/papers", route => route.fulfill({ json: [{
    id: 30, document_id: 11, subject_id: 2, type: "essay", year: 2025, booklet: true,
    duration_minutes: 180, available_questions: 2,
  }] }));
  await page.route("**/api/sessions**", route => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    if (path.endsWith("/questions")) return route.fulfill({ json: questions });
    if (path.endsWith("/booklet")) {
      if (request.method() === "PUT") script = request.postDataJSON();
      return route.fulfill({ body: JSON.stringify(script), contentType: "application/json" });
    }
    return route.fulfill({ json: session });
  });
  await openPaper(page);
  await startPaper(page, "Essay");
  const writing = page.locator(".tiptap");
  await expect(writing.locator("strong")).toHaveText(questions.flatMap(item => item.labels));
  await expect(writing.locator("p").nth(1)).toBeEmpty();
  await writing.locator("p").nth(1).click();
  await page.keyboard.insertText("A");
  await expect(page.getByText("Saved", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Question 2", exact: true }).click();
  await expect(page.locator(".word-question")).toContainText("2. දෙවන ප්‍රශ්නය");
  await page.getByRole("button", { name: "read the original paper question" }).click();
  await expect(page.getByRole("dialog").getByRole("status")).toHaveText("Page 2 / 2");
  await page.keyboard.press("Escape");
  await page.reload();
  await expect(writing.locator("p").nth(1)).toHaveText("A");
});

test("Part II keeps only chosen answers, tables, drawings, map labels and scanned pages", async ({ page }) => {
  await fixtureApi(page, true);
  const info = { subject: "history", start_page: 1, scheme_start: 1, count: 9, pages: { 7: 2 }, maps: [1] };
  let script: unknown = null;
  const original = "වැව් ඉදි කළහ.";
  const rewrite = "වගාව සඳහා ජලය රැස් කිරීමට වැව් ඉදි කළහ.";
  const criterion = "Explain why reservoirs were built.";
  const comparison = { prompt: "What were the reservoirs used for?", scheme_page: 2,
    scanned_pages: 2, rubric: [{ text: criterion, marks: "1.00" }], original: null, rewrite: null };
  const score = (answer: string, awarded: string, evidence: string | null) => ({ answer, feedback: {
    awarded, possible: "1.00", points: [{ position: 1, text: criterion, awarded, possible: "1.00", evidence }],
  } });
  const now = Date.now();
  const session = {
    id: 35, booklet: info, mode: "essay", status: "active", current_position: 1, questions: [],
    paper: { document_id: 11, year: 2025 }, started_at: new Date(now).toISOString(),
    server_now: new Date(now).toISOString(), deadline_at: new Date(now + 600000).toISOString(),
  };
  await page.route("**/api/exam/papers", (route) => route.fulfill({ json: [{
    id: 30, document_id: 11, subject_id: 3, type: "essay", year: 2025, booklet: true,
    duration_minutes: 180, available_questions: 9,
  }] }));
  await page.route("**/api/sessions**", async (route) => {
    const req = route.request();
    const path = new URL(req.url()).pathname;
    if (path === "/api/sessions") expect(req.postDataJSON()).toMatchObject({ booklet: true, paper_id: 30 });
    if (path.endsWith("/booklet")) {
      if (req.method() === "PUT") script = req.postDataJSON();
      return route.fulfill({ contentType: "application/json", body: JSON.stringify(script) });
    }
    if (path.endsWith("/scheme")) return route.fulfill({ contentType: "application/pdf", body: sourcePdf() });
    if (path.endsWith("/recovery/7")) {
      if (req.method() === "GET") return route.fulfill({ json: comparison });
      expect(req.postDataJSON()).toMatchObject({ transcript: original, answer: rewrite });
      return route.fulfill({ json: { ...comparison, original: score(original, "0.00", null),
        rewrite: score(rewrite, "1.00", "වගාව සඳහා ජලය රැස් කිරීමට") } });
    }
    if (path.endsWith("/recovery/7/scan/2") && req.method() === "POST") {
      return route.fulfill({ json: { text: "වැව් ඉදු කළහ.", confidence: 0.65 } });
    }
    if (/\/recovery\/7\/scan\/[12]$/.test(path)) {
      return route.fulfill({ contentType: "image/svg+xml", body: '<svg xmlns="http://www.w3.org/2000/svg" width="40" height="40"><rect width="40" height="40" fill="white"/></svg>' });
    }
    if (path.endsWith("/submit") || path.endsWith("/review")) {
      const review = path.endsWith("/review") ? { note: "Only question seven reviewed", questions: [
        { number: 7, scheme_page: 2, awarded: 3, possible: 4, feedback: "Give another reason." },
      ] } : null;
      return route.fulfill({ json: { session_id: 35, booklet: { ...info, review }, questions: [],
        topics: [], earned_marks: review ? "3" : "0", possible_marks: review ? "4" : "0" } });
    }
    return route.fulfill({ json: session });
  });
  const click = (name: string) => page.getByRole("button", { name, exact: true }).click();
  await page.goto("/subjects/history");
  await click("Paper Practice");
  await startPaper(page,"Essay");
  await click("Question 7");
  await expect(page.getByText("Page 2 / 2")).toBeVisible();
  await click("Insert number");
  await page.keyboard.type("One test response");
  await expect(page.locator(".tiptap strong")).toHaveText(["7. "]);
  await expect(page.locator(".tiptap")).toContainText("One test response");
  await click("Insert i.");
  await page.keyboard.type("gama palanaya karanawa");
  await click("Insert අ.");
  await page.keyboard.type("jala");
  await expect(page.locator(".tiptap")).toContainText("i. gama palanaya karanawa");
  await expect(page.locator(".tiptap")).toContainText("අ. jala");
  await click("Table");
  await click("Add row");
  await expect(page.locator(".tiptap tr")).toHaveCount(4);
  await preview(page,8);
  await click("Draw");
  await page.getByLabel("Drawing tool").selectOption("Arrow");
  await page.locator("dialog canvas").click();
  await click("Insert drawing");
  await click("Mark map 1");
  await page.getByLabel("Map or figure label").fill("අ");
  await page.locator("dialog canvas").click();
  await click("Insert drawing");
  await page.locator("input[type=file]").setInputFiles({ name: "scan.pdf", mimeType: "application/pdf", buffer: sourcePdf() });
  await click("Move earlier 2");
  await click("Insert pages");
  await expect(page.locator(".tiptap > img")).toHaveCount(4);
  await click("Save");
  await expect(page.getByText("Saved", { exact: true })).toBeVisible();
  await page.reload();
  await expect(page.locator(".tiptap > img")).toHaveCount(4);
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
  await click("Submit practice");
  await expect(page.getByText("0 / 0 marks")).toHaveCount(0);
  await click("Review with Gemini");
  await expect(page.getByText("3 / 4 marks")).toBeVisible();
  const recovery = page.locator(".recovery-panel");
  await recovery.locator("summary").click();
  await recovery.getByRole("combobox", { name: "Submitted scan", exact: true }).selectOption("2");
  await expect(recovery.getByRole("img", { name: "Submitted scan" })).toBeVisible();
  await recovery.getByRole("button", { name: "Read scan" }).click();
  const transcription = recovery.getByRole("textbox", { name: "Confirmed original answer" });
  await expect(transcription).toHaveValue("වැව් ඉදු කළහ.");
  await transcription.fill(original);
  await recovery.getByRole("textbox", { name: "Your rewrite" }).fill(rewrite);
  await expect(recovery.getByRole("button", { name: "Compare answers" })).toBeDisabled();
  await recovery.getByRole("checkbox").check();
  await recovery.getByRole("button", { name: "Compare answers" }).click();
  await expect(recovery.getByText("Practice comparison · Original 0 → Rewrite 1 / 1")).toBeVisible();
  await expect(page.getByText("3 / 4 marks")).toBeVisible();
  await click("Marking scheme · Page 2");
  await expect(page.locator("dialog [role=status]")).toHaveText("Page 2 / 2");
});

test("a Sinhala essay answer survives autosave and browser reload", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.clock.install();
  const snapshot = await fixtureApi(page);
  await openPaper(page);
  await page.getByRole("button",{name:"Essay Paper"}).click();
  await page.getByRole("button",{name:"සිංහල"}).click();
  await page.getByRole("button",{name:/2025/}).click();
  await page.getByRole("button",{name:"අරඹන්න"}).click();
  const draft = "ශ්‍රී ලංකාවේ වැසි ජලය බඳුනක රැස් කරයි.";
  await page.getByRole("textbox", { name: "ඔබේ රචනා පිළිතුර" }).fill(draft);
  await page.clock.fastForward(12500);
  await expect(page.getByText("සුරකින ලදී", { exact: true })).toBeVisible();
  expect(snapshot()?.questions[0].answer_text).toBe(draft);
  await page.reload();
  await expect(page.getByRole("textbox", { name: "Your essay answer" })).toHaveValue(draft);
});

test("grade topics are searchable and scoped to one book",async ({page})=>{
  await fixtureApi(page);
  await page.goto("/subjects/science/mcqs");
  await expect(page.getByRole("button",{name:"Grade 11"})).toBeVisible();
  await preview(page,9);
  await page.getByRole("button",{name:"Grade 10"}).click();
  await expect(page.getByText("Water and resources")).toBeVisible();
  await page.getByRole("searchbox").fill("energy");
  await expect(page.getByText("Water and resources")).toHaveCount(0);
  await page.getByRole("searchbox").fill("");
  await page.getByText("Sections · 1").click();
  await expect(page.getByText("Storage")).toBeVisible();
});

test("Subjects opens the filtered library and resumes an owned exam on a new device", async ({ page }) => {
  await fixtureApi(page);
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Choose a subject" })).toBeVisible();
  await expect(page.getByRole("button", { name: "History", exact: true })).toBeVisible();
  const science = page.getByRole("button", { name: "Science", exact:true });
  await science.focus();
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/\/subjects\/science$/);
  const activities = page.getByRole("navigation", { name: "Science" });
  await expect(activities.getByRole("button")).toHaveCount(6);
  await expect(activities.locator(".sketch")).toHaveCount(6);
  await activities.getByRole("button", { name: "Library" }).click();
  await expect(page.getByRole("combobox", { name: "Subject" })).toHaveValue("2");
  await page.goBack();
  await expect(activities).toBeVisible();
  await page.goForward();
  await expect(page).toHaveURL(/\/subjects\/science\/library$/);
  await page.reload();
  await expect(page.getByRole("combobox", { name: "Subject" })).toHaveValue("2");
  await page.getByRole("banner").getByRole("button", { name: "Science" }).click();
  await activities.getByRole("button", { name: "Paper Practice" }).click();
  await startPaper(page);
  await page.getByRole("button", { name: "Next question" }).click();
  await expect(page.getByRole("heading", { name: "Question 2 / 2" })).toBeVisible();
  await page.evaluate(() => {
    localStorage.clear();
    sessionStorage.clear();
  });
  await page.goto("/");
  await expect(page.getByRole("button", { name: /Resume practice/ })).toHaveCount(0);
  await science.click();
  await activities.getByRole("button", { name: "Paper Practice" }).click();
  await page.getByRole("button", { name: /Resume practice/ }).click();
  await expect(page.getByRole("heading", { name: "Question 2 / 2" })).toBeVisible();
  await page.getByRole("button", { name: "Submit practice" }).click();
  await expect(page.getByRole("dialog")).toContainText("Unanswered");
  await page.getByRole("button",{name:"Confirm submission"}).click();
  await expect(page.getByRole("heading", { name: "Practice results" })).toBeVisible();
  await page.getByRole("button", { name: "Start another exam", exact: true }).click();
  await expect(science).toBeVisible();
  await expect(page.getByRole("button", { name: /Resume practice/ })).toHaveCount(0);
});

test("a catalogue failure can be retried and is distinct from an empty catalogue", async ({ page }) => {
  await fixtureApi(page);
  const pending = Promise.withResolvers<void>();
  let failed = false;
  await page.route("**/api/subjects", async (route) => {
    await pending.promise;
    if (failed) return route.fulfill({ json: [] });
    failed = true;
    return route.fulfill({ status: 503, json: {} });
  });
  await page.goto("/");
  await expect(page.getByText("Loading subjects…")).toBeVisible();
  pending.resolve();
  await page.getByRole("button", { name: "Try again" }).click();
  await expect(page.getByText("No subjects have been added yet.")).toBeVisible();
});

test("a direct subject link survives login and browser history in Sinhala", async ({ page }) => {
  await fixtureApi(page);
  await page.route("**/api/auth/refresh", (route) => route.fulfill({ status: 401, json: {} }));
  await page.route("**/api/auth/login", (route) => route.fulfill({ json: {
    account: { id: 1, role: "student", preferred_language: "si", email: "student@example.org" },
    access_token: "fixture", expires_in: 600,
  } }));
  await page.setViewportSize({ width: 360, height: 780 });
  await page.goto("/subjects/history/study?next=https://example.org");
  await page.getByLabel("Email address").fill("student@example.org");
  await page.getByLabel("Password", {exact:true}).fill("fixture password");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("button", { name:"ඉතිහාසය",exact:true })).toBeVisible();
  await expect(page).toHaveTitle("ඉතිහාසය · අධ්‍යයන කවුළුව · Examiner AI");
  await page.getByRole("button", { name: "ඉතිහාසය", exact: true }).click();
  await expect(page).toHaveTitle("ඉතිහාසය · Examiner AI");
  await expect(page.getByRole("heading", { name: "ඉතිහාසය" })).toBeVisible();
  await page.goBack();
  await expect(page.getByRole("button", { name:"ඉතිහාසය",exact:true })).toBeVisible();
});

test("subject routes select paper or topic setup and reject unavailable destinations", async ({ page }) => {
  await fixtureApi(page);
  await page.goto("/subjects/history");
  const activities = page.getByRole("navigation", { name: "History" });
  await activities.getByRole("button", { name: "MCQ Practice" }).click();
  await expect(page.getByRole("button",{name:"Grade 10"})).toBeVisible();
  await page.goBack();
  await activities.getByRole("button", { name: "Paper Practice" }).click();
  await expect(page.getByLabel("Question source")).toHaveCount(0);
  await page.getByRole("button",{name:"Full Paper"}).click();
  await expect(page.getByText("No playable papers yet.")).toBeVisible();
  await page.goto("/subjects/unknown/study");
  await expect(page.getByRole("main").getByRole("alert")).toHaveText("This subject is unavailable.");
  await expect(page.getByRole("heading", { name: "Study desk" })).toHaveCount(0);
  await page.goto("/admin");
  await expect(page).toHaveURL("/console");
  await expect(page.getByRole("heading", { name: "Subject and document admin" })).toHaveCount(0);
});
test("registration checks matching passwords and restores the selected language", async ({page}) => {
  await fixtureApi(page);
  await page.route("**/api/auth/refresh", route => route.fulfill({status:401}));
  await page.route("**/api/auth/register", route => {
    expect(route.request().postDataJSON().preferred_language).toBe("si");
    return route.fulfill({json:{access_token:"test", expires_in:800, account:{id:4, email:"demo@example.org", preferred_language:"si", role:"student"}}});
  });
  await page.goto("/login");
  await page.getByRole("button",{name:"Create account"}).click();
  await expect(page).toHaveURL("/register");
  await page.getByLabel("Email address").fill("demo@example.org");
  await page.locator("#password").fill("example password");
  await page.getByRole("button",{name:"Show password"}).click();
  await expect(page.locator("#password")).toHaveAttribute("type","text");
  await page.locator("#confirm").fill("other password");
  await page.locator("button[type=submit]").click();
  await expect(page.locator("form").getByRole("alert")).toContainText("match");
  await page.locator("#confirm").fill("example password");
  await page.getByRole("button",{name:"සිංහල"}).click();
  await page.locator("button[type=submit]").click();
  await expect(page.getByRole("heading",{name:"විෂයක් තෝරන්න"})).toBeVisible();
});
test("full paper pairs the source document and uses official time",async ({page})=>{
  await fixtureApi(page);
  await openPaper(page);
  await page.getByRole("button",{name:"Full Paper"}).click();
  await page.getByRole("button",{name:/2025/}).click();
  await expect(page.getByRole("dialog")).toContainText("4 questions · 16 min");
  const request=page.waitForRequest("**/api/sessions");
  await page.getByRole("button",{name:"Start exam"}).click();
  expect((await request).postDataJSON()).toMatchObject({paper_id:10,mode:"full",timer_mode:"total_only"});
});
test("lecture MCQs include only checked years and preserve original numbers",async({page})=>{
  await fixtureApi(page);
  await page.goto("/subjects/history/mcqs/10");
  await page.getByText("Ancient kingdoms").click();
  await page.getByRole("button",{name:"Past Paper MCQs"}).click();
  const start=page.getByRole("button",{name:"Start practice"});
  await page.getByRole("button",{name:"Clear"}).click();
  await expect(start).toBeDisabled();
  await page.getByLabel(/^2024/).check();
  await expect(page.getByText("2 questions · 2:00")).toBeVisible();
  await preview(page,10);
  const request=page.waitForRequest("**/api/sessions");
  await start.click();
  expect((await request).postDataJSON()).toEqual({mode:"mcq",source:"lecture",subject_id:3,chapter_id:12,years:[2024]});
  await expect(page.getByText("Original question 14",{exact:true})).toBeVisible();
  await expect(page.locator(".quiz-numbers button")).toHaveText(["1","2"]);
  await page.locator(".quiz-numbers button").nth(1).click();
  await expect(page.getByRole("heading",{name:"Original question 15"})).toBeVisible();
  await expect(page.getByRole("radio",{name:"Answer 1",exact:true})).toBeVisible();
});
test("model MCQs start only the verified subset",async({page})=>{
  await fixtureApi(page);
  await page.route("**/api/practice/mcqs",route=>route.fulfill({json:{ids:[8,9]}}));
  await page.goto("/subjects/science/mcqs/10/9/model");
  await page.getByLabel("Difficulty").selectOption("hard");
  const req=page.waitForRequest("**/api/practice/mcqs");
  await page.getByRole("button",{name:"Generate questions"}).click();
  expect((await req).postDataJSON()).toEqual({count:5,model:"gemini-3.5-flash-lite",chapter_id:9,subject_id:2,difficulty:"hard"});
  await expect(page.getByText("2 / 5 questions verified")).toBeVisible();
  await preview(page,11);
  const begin=page.waitForRequest("**/api/sessions");
  await page.getByRole("button",{name:"Start practice"}).click();
  expect((await begin).postDataJSON().generated_ids).toEqual([8,9]);
});
test("progress compares only compatible paper attempts",async({page})=>{
  await fixtureApi(page);
  await page.route("**/api/progress/2",route=>route.fulfill({json:Object.fromEntries([1,2,3].map(id=>[id,{
    id,paper:id===3?7:6,year:2025,mode:"mcq",date:"2026-11-12T12:00:00Z",seconds:90-id,
    earned:id===1?0:1,possible:1,ai:false,pending:false,
    items:[{id:21,number:7,time:20,topic:"Water",awarded:id===1?0:1,possible:1,skipped:false}]
  }]))}));
  await page.goto("/subjects/science/progress");
  await expect(page.locator(".progress-metrics > div").filter({hasText:"Graded papers"})).toContainText("3");
  await preview(page,13);
  await page.getByRole("button",{name:"Past papers"}).click();
  await expect(page.getByText("Compare attempts")).toHaveCount(1);
  await expect(page.getByText(/\+1 marks/)).toBeVisible();
  await page.getByRole("button",{name:"Mistakes"}).click();
  await expect(page.getByText(/Q7 · Water/)).toBeVisible();
  await page.locator(".progress-filters input[type=date]").fill("2026-12-30");
  await expect(page.getByText("No matching results yet.")).toBeVisible();
  await page.getByRole("button",{name:"Clear filters"}).click();
  await expect(page.getByText(/Q7 · Water/)).toBeVisible();
  await page.setViewportSize({width:360,height:760});
  expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBeLessThanOrEqual(360);
});
test("retired shortcuts return to subjects and Sinhala grade choices fit",async({page})=>{
  await fixtureApi(page);
  await page.setViewportSize({width:360,height:740});
  await page.goto("/progress");
  await expect(page).toHaveURL("/");
  await page.getByRole("button",{name:"Science",exact:true}).click();
  await page.getByRole("button",{name:"සිංහල",exact:true}).click();
  await expect(page.locator(".choice")).toHaveCount(6);
  await preview(page,15);
  await page.locator(".choice").nth(2).click();
  await expect(page.getByText("11 ශ්‍රේණිය")).toBeVisible();
  expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBeLessThanOrEqual(360);
});


test("learn lessons saves and reopens a note on a narrow phone", async ({ page }) => {
  await fixtureApi(page);
  await page.setViewportSize({ width: 320, height: 740 });
  const card = {
    id: 71, document_id: 11, grade: 10, chapter: "1", position: 1, language: "si",
    title: "පාසල් වත්තේ වැසි ජලය එකතු කිරීම", description: "වැසි ජලය රැස් කිරීම", sample: true,
  };
  const source = { pdf_page: 2, printed_page: "7", label: "ජලය" };
  const firstPoint = "වහලයේ ජලය ටැංකියට යොමු වේ.";
  const secondPoint = "පිරුණු ටැංකියෙන් අතිරික්ත ජලය පිට වේ.";
  const lesson = { ...card, mcqs: 1, written: 0, content: { blocks: [firstPoint,secondPoint].map((text,i)=>({page:i+2,title:"ජලය "+(i+2),paragraphs:[text]})),
    sections: [{ title: "ජලය රැස් කිරීම", paragraphs: ["ජලය ටැංකියකට එකතු කරන්න."] }],
    examples: [], references: [source], key_theory: ["වැසි ජලය රැස් කළ හැක."],
    notes: { short: ["ජලය රැස් කරන්න."], medium: ["ජලය පිරිසිදු ටැංකියක රැස් කරන්න."] },
  } };
  let saved = false;
  let attempts = 0;
  let studioState = { saved: [], cards: {}, audio: 0, slide: 0, memo: "" };
  await page.route(/\/api\/lessons(?:[/?]|$)/, async route => {
    const pathname = new URL(route.request().url()).pathname;
    if (pathname.includes("/figure/reading/")) return route.fulfill({
      contentType: "image/svg+xml", body: '<svg xmlns="http://www.w3.org/2000/svg" width="320" height="450"/>',
    });
    if (pathname.endsWith("/drill")) return route.fulfill({json:[{
      id:1,stem:"ජලය රැස් කිරීමට සුදුසු ටැංකිය කුමක් ද?",why:"පිරිසිදු ටැංකියක් භාවිත කරන්න.",page:2,
      options:["පිරිසිදු ටැංකිය","අපිරිසිදු ටැංකිය","බිඳුණු ටැංකිය","කාන්දු වන ටැංකිය"].map((text,i)=>({id:i+1,text,correct:i===0}))
    },{id:2,stem:"Which tank should be used?",why:"Use a clean tank.",page:2,
      options:[{id:1,text:"A clean tank",correct:true},{id:2,text:"A broken tank",correct:false}]}]});
    if (pathname.endsWith("/studio")) {
      if (route.request().method()==="PUT") studioState={...studioState,...route.request().postDataJSON()};
      return route.fulfill({json:studioState});
    }
    if (pathname === "/api/lessons") return route.fulfill({ json: [card] });
    if (pathname.endsWith("/saved")) return route.fulfill({
      json: saved ? [{ ...card, variant: "medium" }] : [],
    });
    if (pathname.endsWith("/notes/medium")) {
      expect(route.request().headers()["content-type"]).toBe("application/json");
      if (++attempts === 1) return route.fulfill({ status: 503, json: {} });
      ({ saved } = route.request().postDataJSON());
      return route.fulfill({ json: { saved } });
    }
    if (pathname.endsWith("/progress")) {
      if (route.request().method() === "PUT") {
        expect(route.request().headers()["content-type"]).toBe("application/json");
      }
      return route.fulfill({ json: { reading: "in_progress", checks: [] } });
    }
    return route.fulfill({ json: lesson });
  });
  await page.goto("/subjects/science");
  await page.getByRole("button", { name: "Learn Lessons" }).click();
  await page.getByRole("button", { name: "Grade 11" }).click();
  await expect(page.getByText("No reviewed lessons are available for this grade yet.")).toBeVisible();
  await page.getByRole("button", { name: "Grade 10" }).click();
  await page.getByRole("button", { name: new RegExp(card.title) }).click();
  await expect(page.getByRole("heading", { name: card.title })).toBeVisible();
  await expect(page.getByText(firstPoint,{exact:true})).toBeVisible();
  await preview(page, 24);
  for(const name of ["Slide Deck","Flashcards","Audio Overview","Quiz"]){
    await page.getByRole("button",{name,exact:true}).click();
    const dialog=page.getByRole("dialog");
    await expect(dialog).toBeVisible();
    if(name==="Quiz"){
      await dialog.getByRole("button",{name:"අපිරිසිදු ටැංකිය",exact:true}).click();
      await expect(dialog.getByText("පිරිසිදු ටැංකියක් භාවිත කරන්න.")).toBeVisible();
      await dialog.getByRole("button",{name:"See result"}).click();
      await expect(dialog.getByText("0 / 1")).toBeVisible();
    }
    if(name==="Slide Deck") {
      await dialog.getByRole("button",{name:"Next slide"}).click();
      await expect(dialog.getByRole("status")).toHaveText(/^2 \//);
    }
    if(name==="Audio Overview") await expect(dialog.getByRole("slider")).toBeVisible();
    if(name==="Flashcards") {
      await expect(dialog.getByText(/ජලය රැස් කිරීම පිළිබඳ/u)).toBeVisible();
      await dialog.getByRole("button",{name:"Reveal answer"}).click();
      await expect(dialog.getByText("ජලය ටැංකියකට එකතු කරන්න.",{exact:true})).toBeVisible();
      await expect(dialog.getByRole("button",{name:"Good",exact:true})).toBeVisible();
      await dialog.getByRole("button",{name:"Save flashcard"}).click();
      await expect(dialog.getByRole("button",{name:"Save flashcard"})).toHaveAttribute("aria-pressed","true");
    }
    await page.keyboard.press("Escape");
    await expect(dialog).toBeHidden();
  }
  await page.getByRole("button",{name:"Mind Map"}).click();
  const map = page.getByRole("dialog");
  await expect(map.getByRole("heading",{name:"ප්‍රධාන සංකල්ප"})).toBeVisible();
  await map.getByRole("searchbox").fill("ජලය රැස් කිරීම");
  await expect(map.getByRole("button",{name:"ජලය රැස් කිරීම",exact:true})).toHaveAttribute("aria-pressed","true");
  await expect(map.getByRole("button",{name:"Read in lesson"})).toBeVisible();
  const mapNav = map.getByRole("navigation",{name:"Studio tools"}).getByRole("button",{name:"Mind Map"});
  await expect(mapNav).toHaveAttribute("aria-current","page");
  await expect.poll(()=>mapNav.evaluate(button=>button.getBoundingClientRect().right<=button.parentElement!.getBoundingClientRect().right+1)).toBe(true);
  await map.getByRole("button", { name: "Close", exact: true }).click();
  await expect(map).toBeHidden();
  await page.getByRole("button",{name:"Short Note",exact:true}).click();
  await expect(page.getByRole("dialog").getByRole("searchbox")).toBeVisible();
  await page.getByRole("textbox",{name:"My annotations"}).fill("Review how water enters the tank.");
  await page.getByRole("button",{name:"Save annotations"}).click();
  await expect(page.getByRole("dialog").getByText("Saved",{exact:true})).toBeVisible();
  expect(studioState.memo).toBe("Review how water enters the tank.");
  await page.keyboard.press("Escape");
  await page.getByRole("button", { name: "Next section" }).click();
  await expect(page.getByText(secondPoint,{exact:true})).toBeVisible();
  await expect(page.getByRole("button", { name: "Next section" })).toBeDisabled();
  await expect(page.getByRole("button", {name:"Start or resume quick check"})).toBeVisible();
  await page.getByRole("button", { name: "Medium", exact: true }).click();
  await page.getByRole("button", { name: "Save note", exact: true }).click();
  await expect(page.getByText("Couldn’t update saved notes.", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Save note", exact: true }).click();
  await expect(page.getByRole("button", { name: "Remove bookmark" })).toBeVisible();
  await page.getByRole("banner").getByRole("button", { name: "Learn Lessons" }).click();
  await page.getByRole("button", { name: "Saved notes" }).click();
  await page.getByRole("button", { name: new RegExp(card.title + ".*Medium") }).click();
  await expect(page).toHaveURL(/\/lessons\/71\/medium$/);
  await page.reload();
  await expect(page.getByText("ජලය පිරිසිදු ටැංකියක රැස් කරන්න.")).toBeVisible();
  await page.getByRole("button", { name: /ජලය .*Page 7/ }).click();
  await expect(page.getByRole("dialog").locator('[data-pdf-page="2"] canvas')).toBeInViewport();
  await page.keyboard.press("Escape");
  await page.getByRole("button", { name: "සිංහල", exact: true }).click();
  await expect(page.getByRole("heading", { name: "ප්‍රධාන න්‍යාය" })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(320);
});

test("textbook notes link original assets and switch chapters from the mobile outline", async ({ page }) => {
  await fixtureApi(page);
  await page.setViewportSize({ width: 390, height: 844 });
  const first = { id: 71, document_id: 11, grade: 10, chapter: "1", position: 1,
    title: "ජලය හා වගාව", description: "ජලය රැස් කිරීම", language: "si" };
  const second = { ...first, id: 72, chapter: "2", position: 2, title: "පස" };
  const region = { left: 120, top: 160, right: 840, bottom: 490 };
  const content = {
    sections: [{ title: "ජලය", paragraphs: ["වැසි ජලය රැස් කරන්න."] }],
    references: [{ pdf_page: 2, label: "ජලය" }], notes: {}, examples: [], key_theory: [],
    reader: [
      { page: 1, title: "ජලය රැස් කිරීම", needs_review: false, ocr: true, items: [
        { kind: "heading", text: "ජලය රැස් කිරීම" },
        { kind: "paragraph", text: "වැසි ජලය\nටැංකියකට යොමු කරන්න." },
      ] },
      { page: 2, title: "ජල ප්‍රවාහය", printed_page: "61", needs_review: true, items: [
        { kind: "figure", region, caption: "ජල චක්‍රයේ රූපය" },
        { kind: "table", region, caption: "ජල ප්‍රමාණය", rows: [["දිනය", "ලීටර"], ["සඳුදා", "20"]] },
        { kind: "heading", text: "නිරීක්ෂණ" },
        { kind: "paragraph", text: "ලීටර විස්සක් රැස් විය." },
      ] },
    ],
  };
  await page.route(/\/api\/lessons(?:[/?]|$)/, route => {
    const path = new URL(route.request().url()).pathname;
    if (path === "/api/lessons") return route.fulfill({ json: [first, second] });
    if (path.endsWith("/saved")) return route.fulfill({ json: [] });
    if (path.endsWith("/progress")) return route.fulfill({ json: { reading: "in_progress", checks: [] } });
    if (path.endsWith("/studio")) return route.fulfill({ json: { saved: [], cards: {}, audio: 0, slide: 0, memo: "" } });
    if (path.includes("/figure/page/") || path.endsWith("/figure/notes/2/0")) return route.fulfill({ contentType: "image/png",
      body: Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVQIHWP4z8DwHwAFgAI/ScLbtAAAAABJRU5ErkJggg==", "base64"),
    });
    return route.fulfill({ json: { ...(path.endsWith("/72") ? second : first), mcqs: 0, written: 0, content } });
  });

  await page.goto("/subjects/science/lessons/71");
  await expect(page.getByRole("button", { name: "Original layout" })).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByRole("img", { name: "Original layout · Page 1" })).toBeVisible();
  await page.getByRole("button", { name: "Selectable text" }).click();
  await expect(page.getByText("වැසි ජලය ටැංකියකට යොමු කරන්න.")).toBeVisible();
  const toggle = page.getByRole("button", { name: "In this chapter" });
  await expect(toggle).toHaveAttribute("aria-expanded", "false");
  await toggle.click();
  await page.getByRole("navigation", { name: "In this chapter" }).getByRole("link", { name: /ජල ප්‍රවාහය/ }).click();
  await expect(page).toHaveURL(/#page-2$/);
  await expect(toggle).toHaveAttribute("aria-expanded", "false");
  await expect(page.locator("#page-2")).toBeFocused();
  await expect(page.getByRole("img", { name: "ජල චක්‍රයේ රූපය" })).toBeVisible();
  await expect(page.getByRole("table", { name: "ජල ප්‍රමාණය" }).getByRole("cell", { name: "20" })).toBeVisible();
  await page.getByRole("button", { name: "Open textbook page 2", exact: true }).click();
  await expect(page.getByRole("dialog").locator('[data-pdf-page="2"] canvas')).toBeInViewport();
  await page.keyboard.press("Escape");
  await expect.poll(() => page.evaluate(() => sessionStorage.getItem("chapter-71"))).toBe("2");
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(390);
  await page.getByRole("combobox", { name: "Grade 10 · Chapter" }).selectOption("72");
  await expect(page).toHaveURL(/\/lessons\/72$/);
  await expect(page.getByRole("heading", { name: "පස", exact: true })).toBeVisible();
});

test("study planner persists task completion and opens revision views", async ({ page }) => {
  await fixtureApi(page);
  const preferences = {
    exam_date: "2026-12-31", subject_ids: [2], weekdays: [0, 1, 2, 3, 4],
    daily_minutes: 45, timezone: "Asia/Colombo",
  };
  let hasPlan = false;
  let completed: string | null = null;
  const plan = { preferences, today: "2026-12-21", days_remaining: 10, study_days: 8, study_minutes: 360 };
  const schedule = () => ({ ...plan, lessons_completed: 1, lessons_available: 2, tasks: [
    { key: "lesson-71", kind: "lesson", title: "Water and resources", reason: "unassessed",
      minutes: 15, scheduled_for: plan.today, completed_at: completed, href: "/subjects/science/lessons/71" },
  ] });
  await page.route(/\/api\/study-plan(?:\/|$)/, async route => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith("/study-plan")) {
      if (route.request().method() === "PUT") {
        expect(route.request().headers()["content-type"]).toBe("application/json");
        const payload = route.request().postDataJSON();
        if (payload.timezone === "Invalid/Zone") return route.fulfill({
          status: 422, json: { detail: [{ loc: ["body", "timezone"], type: "value_error" }] },
        });
        expect(payload).toMatchObject(preferences);
        hasPlan = true;
      }
      return route.fulfill({ json: hasPlan ? plan : null });
    }
    if (path.endsWith("/schedule")) return route.fulfill({ json: schedule() });
    if (path.includes("/tasks/")) {
      completed = plan.today + "T10:00:00Z";
      return route.fulfill({ json: schedule() });
    }
    if (path.endsWith("/daily")) return route.fulfill({ json: [] });
    return route.fulfill({ json: { week_of: plan.today, lessons: ["Water and resources"],
      mcqs: 1, written: 1, latest_session: null } });
  });
  await page.goto("/");
  await page.getByRole("button", { name: "My Study Plan" }).click();
  await page.getByLabel("Exam date").fill(preferences.exam_date);
  await page.getByRole("checkbox", { name: "Science", exact: true }).check();
  await page.getByLabel("Time zone").fill("Invalid/Zone");
  await page.getByRole("button", { name: "Save plan" }).click();
  await expect(page.getByText("Use a valid time zone such as Asia/Colombo.")).toBeVisible();
  await page.getByLabel("Time zone").fill(" Asia/Colombo ");
  await page.getByRole("button", { name: "Save plan" }).click();
  await expect(page.getByText("Water and resources", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Mark done", exact: true }).click();
  await expect(page.getByText("Done", { exact: true })).toBeVisible();
  await page.reload();
  await expect(page.getByText("Done", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Exam countdown" }).click();
  await expect(page.getByText("10 days remaining", { exact: false })).toBeVisible();
  await page.getByRole("link", { name: "Daily revision" }).click();
  await expect(page.getByText("No questions are due today.")).toBeVisible();
  await page.getByRole("link", { name: "My Study Plan" }).click();
  await page.getByRole("link", { name: "Weekly revision" }).click();
  await expect(page.getByText("1 MCQs · 1 written")).toBeVisible();
});

test("O/L readiness check saves answers and links the first study week", async ({ page }) => {
  await fixtureApi(page);
  await page.setViewportSize({ width: 360, height: 800 });
  const result = {
    correct: 4, total: 6,
    topics: [
      { grade: 10, chapter: "3", title: "පදාර්ථයේ ව්‍යුහය", correct: 0, total: 2 },
      { grade: 10, chapter: "6", title: "ශාක හා සත්ත්ව සෛල", correct: 2, total: 2 },
      { grade: 11, chapter: "10", title: "විදුලි ජවය හා ශක්තිය", correct: 2, total: 2 },
    ],
    week: [{ day: 1, kind: "lesson", title: "පදාර්ථයේ ව්‍යුහය", href: "/subjects/science/lessons/71" },
      { day: 5, kind: "practice", title: null, href: "/subjects/science/papers" }],
  };
  let saved = false;
  await page.route("**/api/readiness", route => route.fulfill({ json: [2] }));
  await page.route("**/api/readiness/2", route => {
    if (route.request().method() === "POST") {
      expect(route.request().postDataJSON()).toEqual({ version: 1, answers: [0, 0, 0, 0, 0, 0] });
      saved = true;
      return route.fulfill({ json: result });
    }
    return route.fulfill({ json: { language: "si", version: 1, result: saved ? result : null,
      items: Array.from({ length: 6 }, (_, i) => ({ stem: `පරමාණු ප්‍රශ්නය ${i + 1}`,
        choices: ["ප්‍රෝටෝන", "නියුට්‍රෝන", "ඉලෙක්ට්‍රෝන", "අයන"] })) } });
  });
  await page.route("**/api/study-plan", route => route.fulfill({ json: null }));
  await page.goto("/");
  await page.getByRole("button", { name: "Account" }).click();
  await page.getByRole("button", { name: "O/L Readiness Check" }).click();
  await page.getByRole("button", { name: "Science", exact: true }).click();
  await page.getByRole("button", { name: "Start check" }).click();
  await expect(page.getByRole("button", { name: "Next question" })).toBeDisabled();
  for (let index = 1; index <= 6; index++) {
    await expect(page.getByRole("status")).toHaveText(`Question ${index} of 6`);
    await page.getByRole("radio", { name: "ප්‍රෝටෝන", exact: true }).check();
    await page.getByRole("button", { name: index === 6 ? "See my results" : "Next question" }).click();
  }
  await expect(page.getByText("4 / 6", { exact: true })).toBeVisible();
  await expect(page.getByRole("link", { name: "පදාර්ථයේ ව්‍යුහය" }))
    .toHaveAttribute("href", "/subjects/science/lessons/71");
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(360);
  await page.reload();
  await page.getByRole("button", { name: "Science", exact: true }).click();
  await expect(page.getByText("4 / 6", { exact: true })).toBeVisible();
  await page.getByRole("link", { name: "Open My Study Plan" }).click();
  await expect(page).toHaveURL(/\/study-plan$/);
  await expect(page.getByRole("link", { name: "Take the O/L Readiness Check" })).toBeVisible();
});

test("study workspaces fill the same gutters on desktop and mobile", async ({ page }) => {
  await fixtureApi(page);
  const book = { id: 71, document_id: 11, grade: 10, chapter: "1", position: 1,
    title: "වැසි ජලය රැස් කිරීම", description: "ජලය හා වගාව", language: "si" };
  const content = {
    sections: [], references: [], notes: {}, examples: [], key_theory: [],
    reader: [{ page: 1, title: book.title, needs_review: false,
      items: [{ kind: "paragraph", text: "වැසි ජලය ටැංකියකට යොමු කරන්න." }] }],
  };
  const routes: Record<string, object | null> = {
    "/api/lessons": [book],
    "/api/lessons/71": { ...book, mcqs: 0, written: 0, content },
    "/api/lessons/71/studio": { saved: [], cards: {}, slide: 0, audio: 0, memo: "" },
    "/api/lessons/71/progress": { reading: "in_progress", checks: [] },
    "/api/lessons/saved": [],
    "/api/lessons/insights": [{ id: book.id, title: book.title, completed: false, saved: [], checks: 0 }],
    "/api/library": [{ id: 11, subject_id: 2, kind: "textbook", year: null, title: book.title, language: "si" }],
    "/api/progress/2": {},
    "/api/study-plan": null,
  };
  await page.route("**/api/**", route => {
    const path = new URL(route.request().url()).pathname;
    return Object.hasOwn(routes, path) ? route.fulfill({ json: routes[path] }) : route.fallback();
  });
  for (const width of [1920, 360]) {
    await page.setViewportSize({ width, height: 880 });
    for (const [path, section, visible] of [
      ["/subjects/science/lessons", ".learning-page", ".chapter-shelves"],
      ["/subjects/science/lessons/71", ".learning-page.open-book", ".lesson-spread"],
      ["/subjects/science/library", ".library", ".library-grid"],
      ["/subjects/science/progress", ".progress-desk", ".progress-lesson-card"],
      ["/study-plan", ".planner-desk", ".planner-hero"],
    ]) {
      await page.goto(path);
      const content = page.locator(section);
      await expect(content.locator(visible)).toBeVisible();
      expect(await content.evaluate(element => {
        const main = element.closest("main")!;
        const bounds = main.getBoundingClientRect();
        const panel = element.getBoundingClientRect();
        const inset = parseFloat(getComputedStyle(main).paddingInlineStart);
        return Math.max(
          Math.abs(panel.left - bounds.left - inset),
          Math.abs(bounds.right - panel.right - inset),
          document.documentElement.scrollWidth - document.documentElement.clientWidth,
        );
      }), path).toBeLessThanOrEqual(1);
    }
  }
});

test("all core subjects fit on desktop and mobile and Mathematics opens a written full paper", async ({ page }) => {
  await fixtureApi(page);
  const subjects = [
    [1, "buddhism-education", "Buddhism", "බුද්ධ ධර්මය"],
    [2, "english", "English Language", "ඉංග්‍රීසි භාෂාව"],
    [3, "history", "History", "ඉතිහාසය"],
    [4, "mathematics", "Mathematics", "ගණිතය"],
    [5, "science", "Science", "විද්‍යාව"],
    [6, "sinhala", "Sinhala Language and Literature", "සිංහල භාෂාව හා සාහිත්‍යය"],
  ].map(([id, slug, name_en, name_si]) => ({ id, slug, name_en, name_si }));
  await page.route("**/api/subjects", route => route.fulfill({ json: subjects }));
  await page.route("**/api/exam/papers", route => route.fulfill({ json: [{
    id: 201, subject_id: 4, document_id: 203, type: "essay", year: 2025,
    available_questions: 25, duration_minutes: 300, booklet: true, whole_booklet: true,
  }] }));
  await page.goto("/");
  const cards = page.locator(".subjects-grid .choice");
  await expect(cards).toHaveCount(6);
  const header = page.getByRole("banner");
  const content = page.getByRole("main");
  const headerBackground = await header.evaluate(node => getComputedStyle(node).backgroundColor);
  await expect(content).toHaveCSS("background-color", headerBackground);
  await expect(content).toHaveCSS("background-image", "none");
  await expect(page.locator(".subjects-sketches")).toHaveCSS("background-image", "none");
  for (const viewport of [
    { width: 1920, height: 940 }, { width: 1366, height: 700 }, { width: 390, height: 740 },
  ]) {
    await page.setViewportSize(viewport);
    await expect.poll(async () => (await cards.last().boundingBox())?.y ?? Infinity)
      .toBeLessThan(viewport.height);
    const last = await cards.last().boundingBox();
    expect(last!.y + last!.height).toBeLessThanOrEqual(viewport.height);
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(viewport.width);
  }
  await page.getByRole("button", { name: "සිංහල", exact: true }).click();
  await expect(cards.last()).toHaveText("සිංහල භාෂාව හා සාහිත්‍යය");
  await expect.poll(async () => {
    const bounds = await cards.last().boundingBox();
    return bounds ? bounds.y + bounds.height : Infinity;
  }).toBeLessThanOrEqual(740);
  await page.getByRole("button", { name: "English", exact: true }).click();
  await page.emulateMedia({ reducedMotion: "reduce" });
  await expect(page.locator(".subjects-sketch").first()).toHaveCSS("animation-name", "none");
  await preview(page, 25);
  await page.getByRole("button", { name: "Mathematics", exact: true }).click();
  await page.getByRole("button", { name: "Paper Practice" }).click();
  await expect(page.getByRole("button", { name: "MCQ Paper", exact: true })).toHaveCount(0);
  await page.getByRole("button", { name: "Full Paper", exact: true }).click();
  await page.getByRole("button", { name: /2025/ }).click();
  await expect(page.getByRole("dialog")).toContainText("300 min");
  await expect(page.getByRole("button", { name: "Start exam" })).toBeEnabled();
});
