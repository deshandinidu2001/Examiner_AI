import { preview } from "./preview";
import { expect, test, type Locator } from "@playwright/test";
import { sourcePdf } from "./fixtures/source-pdf";

async function canvasFits(stage: Locator, pageNumber: number) {
  return stage.evaluate((element, number) => {
    const image = element.querySelector(`[data-pdf-page="${number}"] canvas`)?.getBoundingClientRect();
    const view = element.getBoundingClientRect();
    return Boolean(image && image.width > 0 && image.height > 0 && image.top >= view.top - 1
      && image.left >= view.left - 1 && image.bottom <= view.bottom + 1 && image.right <= view.right + 1);
  }, pageNumber);
}

test("the library fits portrait and landscape PDF pages in the available viewport", async ({ page, request }) => {
  const decoder = await request.get("/pdf-assets/wasm/jbig2.wasm");
  expect(decoder.ok()).toBe(true);
  expect((await decoder.body()).subarray(0, 4)).toEqual(Buffer.from([0, 97, 115, 109]));
  await page.setViewportSize({ width: 1280, height: 780 });
  await page.route("**/api/**", async (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path === "/api/auth/refresh") return route.fulfill({ json: {
      account: { id: 14, email: "pdf@example.org", role: "student", preferred_language: "en" },
      access_token: "original-pdf-fixture", expires_in: 600,
    } });
    if (path === "/api/subjects") return route.fulfill({ json: [
      { id: 2, slug: "science", name_en: "Science", name_si: "විද්‍යාව" },
    ] });
    if (path === "/api/library") return route.fulfill({ json: [{
      id: 36, subject_id: 2, kind: "textbook", title: "Viewport sample", year: null, language: "en",
    }] });
    if (path === "/api/documents/36/pdf") {
      return route.fulfill({ contentType: "application/pdf", body: sourcePdf() });
    }
    return route.fulfill({ json: [] });
  });

  await page.goto("/subjects/science");
  await page.getByRole("button", { name: "Library", exact: true }).click();
  await expect(page.getByText("Viewport sample")).toBeVisible();
  await preview(page,14);
  await page.getByRole("button", { name: /Viewport sample/ }).click();
  const dialog = page.getByRole("dialog");
  const stage = dialog.locator(".document-stage");
  const canvas = (number: number) => stage.locator(`[data-pdf-page="${number}"] canvas`);
  await expect(canvas(1)).toBeVisible({ timeout: 15000 });
  await expect.poll(() => canvasFits(stage, 1)).toBe(true);
  const closeButton = dialog.getByRole("button", { name: "Close textbook" });
  const toolbarTop = (await closeButton.boundingBox())!.y;
  await stage.hover();
  await page.mouse.wheel(0, 1000);
  await expect(dialog.getByRole("status")).toHaveText("Page 2 / 2");
  await expect(canvas(2)).toBeInViewport();
  expect((await closeButton.boundingBox())!.y).toBe(toolbarTop);
  expect(await page.evaluate(() => window.scrollY)).toBe(0);
  await page.mouse.wheel(0, -1000);
  await expect(dialog.getByRole("status")).toHaveText("Page 1 / 2");
  await dialog.getByRole("button", { name: "Fit width" }).click();
  await expect.poll(() => canvas(1).evaluate(element => element.clientHeight > (element.closest(".document-stage")?.clientHeight ?? Infinity))).toBe(true);
  await dialog.getByRole("button", { name: "Fit width" }).click();
  await dialog.getByRole("button", { name: "Next page" }).click();
  await expect(dialog.getByRole("status")).toHaveText("Page 2 / 2");
  await expect.poll(() => canvas(2).evaluate((element) => element.clientWidth > element.clientHeight)).toBe(true);
  await dialog.getByLabel("Go to page").fill("1");
  await dialog.getByLabel("Go to page").press("Enter");
  await expect(dialog.getByRole("status")).toHaveText("Page 1 / 2");
  await dialog.getByRole("button",{name:"Search PDF"}).click();
  await dialog.getByPlaceholder("Search embedded text").fill("transparent");
  await dialog.getByRole("button",{name:"Find next"}).click();
  await expect(dialog.getByRole("status")).toHaveText("Page 2 / 2");
  await dialog.getByRole("button",{name:"Search PDF"}).click();
  await page.setViewportSize({ width: 360, height: 700 });
  await expect.poll(() => canvasFits(stage, 2)).toBe(true);
  await expect(dialog.getByRole("status")).toHaveText("Page 2 / 2");
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(360);
  await page.keyboard.press("Escape");
  await expect(dialog).toBeHidden();
});
