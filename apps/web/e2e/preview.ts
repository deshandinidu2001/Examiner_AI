import type { Page } from "@playwright/test";

export async function preview(page:Page,id:number) {
  if(!process.env.EXAMINER_PREVIEW) return;
  const viewport=page.viewportSize()!;
  for (const width of [1366,390]) {
    await page.setViewportSize({width,height:width===390?844:768});
    await page.waitForTimeout(450);
    await page.screenshot({path:"../../data/nav-"+id+(width===390?"m":"")+".png"});
  }
  await page.setViewportSize(viewport);
}
