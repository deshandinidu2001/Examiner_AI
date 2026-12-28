import { preview } from "./preview";
import { expect, test } from "@playwright/test";

test("an admin adds a subject, uploads a paper and key, and sees import results on mobile", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  const subject = { id: 33, slug: "civic-education", name_en: "Civic Education", name_si: "පුරවැසි අධ්‍යාපනය" };
  const job = "d7462890-2d3a-4b46-a41c-62075a8f0c70";
  const uploads: { id: number; subject_id: number; kind: string; title: string; year: number | null; status: string }[] = [];
  const imported = new Set<number>();
  let latestDocument = 0;
  let created = false;
  await page.route("**/api/**", async (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    if (path === "/api/auth/refresh") return route.fulfill({ json: {
      account: { id: 5, email: "admin@example.org", role: "admin", preferred_language: "en" },
      access_token: "original-admin-fixture", expires_in: 600,
    } });
    if (path === "/api/subjects") return route.fulfill({ json: created ? [subject] : [] });
    if (path === "/api/admin/subjects") {
      created = true;
      expect(request.postDataJSON()).toEqual({
        slug: subject.slug, name_en: subject.name_en, name_si: subject.name_si,
      });
      return route.fulfill({ status: 201, json: subject });
    }
    if (path === "/api/admin/uploads" && request.method() === "POST") {
      const data = request.postData() ?? "";
      const kind = /name="kind"\r\n\r\n(\w+)/.exec(data)?.[1] ?? "";
      expect(data).toContain('name="subject_id"\r\n\r\n33');
      expect(data).toContain("application/pdf");
      if (kind !== "textbook") expect(data).toContain('name="year"\r\n\r\n2025');
      const upload = {
        id: 10 + uploads.length, subject_id: 33, kind, title: kind + " fixture",
        year: kind === "textbook" ? null : 2025, status: "pending",
      };
      uploads.unshift(upload);
      return route.fulfill({ status: 201, json: upload });
    }
    if (path === "/api/admin/uploads") return route.fulfill({ json: uploads });
    if (path.endsWith("/process")) {
      latestDocument = Number(path.split("/")[4]);
      const current = uploads.find(({ id }) => id === latestDocument);
      expect(request.postDataJSON()).toEqual({ gemini: current?.kind === "scheme" });
      return route.fulfill({ status: 202, json: { id: job } });
    }
    if (path === `/api/admin/uploads/jobs/${job}`) {
      const current = uploads.find(({ id }) => id === latestDocument);
      if (!current) return route.abort();
      current.status = "extracted";
      imported.add(latestDocument);
      const result = current.kind === "textbook" ? { stage: "indexed" }
        : imported.has(11) ? { stage: "parsed", mcq: 40, expected: 40, essays: 8 }
          : { stage: "waiting_for_pair" };
      return route.fulfill({ json: { pages: 4, ...result } });
    }
    return route.fulfill({ json: [] });
  });

  await page.goto("/");
  await page.getByRole("button", { name: "Account", exact: true }).click();
  await page.getByRole("button", { name: "Admin", exact: true }).click();
  await expect(page.getByRole("button", { name: "Account" })).toHaveAttribute("aria-expanded", "false");
  await page.getByLabel("English name").fill(subject.name_en);
  await page.getByLabel("Sinhala name").fill(subject.name_si);
  await page.getByLabel("Subject slug").fill(subject.slug);
  await page.getByRole("button", { name: "Create subject" }).click();
  await expect(page.getByRole("combobox", { name: "Subject", exact: true })).toHaveValue("33");

  const process = (title: string) => page.getByRole("listitem").filter({ hasText: title }).getByRole("button", { name: "Process PDF" });
  await preview(page,141);
  const year = page.getByRole("spinbutton", { name: "Paper year" });
  const file = page.getByLabel("PDF file");
  const upload = page.getByRole("button", { name: "Upload PDF", exact: true });
  for (const kind of ["paper", "scheme", "textbook"]) {
    await page.getByRole("button",{name:kind==="paper"?"Past papers":kind==="scheme"?"Marking schemes":"Textbooks",exact:true}).click();
    if(kind==="textbook") await page.getByLabel("Grade").selectOption("11");
    if (kind !== "textbook") await year.fill("2025");
    else await expect(year).toHaveCount(0);
    await file.setInputFiles({ name: `${kind}.pdf`, mimeType: "application/pdf", buffer: Buffer.from("%PDF-fixture") });
    await upload.click();
    if (kind === "scheme") await page.getByRole("checkbox", { name: "Use Gemini for unresolved MCQ text" }).check();
    await process(`${kind} fixture`).click();
    if (kind === "paper") await expect(page.getByText("Import needs exactly one", { exact: false })).toBeVisible();
    if (kind === "scheme") await expect(page.getByText("MCQs imported · 40 / 40")).toBeVisible();
    if (kind === "textbook") await expect(page.getByText("Textbook indexed and ready in the library.")).toBeVisible();
  }
  await page.getByRole("banner").getByRole("button", { name: "Subjects", exact: true }).click();
  await expect(page.getByRole("button", { name: subject.name_en })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
});
