import { expect, test } from "@playwright/test";

test("a narrow Sinhala composer keeps the send button visible with a topic selected", async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 740 });
  const topic = "පාසල් වත්තේ වැසි ජලය එකතු කර ආරක්ෂා කරන ක්‍රම";
  const text = "wesi jalaya gabada karanne kohomada?";
  await page.route("**/api/**", async (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path === "/api/auth/refresh") {
      return route.fulfill({ json: {
        access_token: "original-study-fixture-token", expires_in: 600,
        account: { id: 2, email: "study@example.org", preferred_language: "si", role: "student" },
      } });
    }
    if (path === "/api/subjects") {
      return route.fulfill({ json: [{ id: 2, slug: "science", name_en: "Science", name_si: "විද්‍යාව" }] });
    }
    if (path === "/api/study/models") {
      return route.fulfill({ json: {
        default: "local",
        models: [
          { id: "local", name: "Local (Ollama)", available: true },
          { id: "gemini-3.8-flash", name: "Gemini 3.8 Flash", available: true },
        ],
      } });
    }
    if (path === "/api/exam/topics") {
      return route.fulfill({ json: [{ id: 8, name: topic }] });
    }
    if (path === "/api/ask") {
      return route.fulfill({
        contentType: "text/event-stream",
        body: "event: delta\ndata: {\"text\":\"ජලය ටැංකියක ගබඩා කරයි.\"}\n\n"
          + "event: done\ndata: {\"language\":\"si\",\"refused\":false}\n\n",
      });
    }
    return route.fulfill({ json: [] });
  });
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "විෂයක් තෝරන්න" })).toBeVisible();
  await expect(page.getByRole("button", { name: "විද්‍යාව", exact: true })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(320);
  await page.getByRole("button", { name: "විද්‍යාව", exact: true }).click();
  await page.getByRole("button", { name: "අධ්‍යයන කවුළුව" }).click();
  await expect(page.getByRole("combobox", { name: "විෂය", exact: true })).toHaveCount(0);
  await page.getByRole("button",{name:topic}).click();
  await expect(page.locator("#chat-question")).toHaveValue(new RegExp(topic));
  await page.getByRole("combobox", { name: "මාතෘකාව", exact: true }).selectOption("8");
  await page.getByRole("combobox", { name: "AI ආකෘතිය" }).selectOption("gemini-3.8-flash");
  await page.getByRole("textbox", { name: "ඔබේ ප්‍රශ්නය" }).fill(text);

  const send = page.getByRole("button", { name: "ප්‍රශ්නය යවන්න", exact: true });
  const bounds = await send.boundingBox();
  expect(bounds).not.toBeNull();
  expect(bounds!.x + bounds!.width).toBeLessThanOrEqual(320);
  const request = page.waitForRequest("**/api/ask");
  await send.click();
  const payload = (await request).postDataJSON();
  expect(payload).toMatchObject({
    question: text, subject: "science", topic_id: 8, model: "gemini-3.8-flash",
  });
  expect(payload.language).toBeUndefined();
  await expect(page.getByText(text, { exact: true })).toBeVisible();
  await expect(page.getByText("ජලය ටැංකියක ගබඩා කරයි.")).toBeVisible();
});
