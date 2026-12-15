import { api } from "./api";
import type { JSONContent } from "@tiptap/core";

async function openPdf(data: ArrayBuffer) {
  const { pdfjs } = await import("react-pdf");
  pdfjs.GlobalWorkerOptions.workerSrc = new URL("pdfjs-dist/build/pdf.worker.min.mjs", import.meta.url).toString();
  return pdfjs.getDocument({
    data, wasmUrl: "/pdf-assets/wasm/", cMapUrl: "/pdf-assets/cmaps/",
    iccUrl: "/pdf-assets/iccs/", standardFontDataUrl: "/pdf-assets/standard_fonts/",
  }).promise;
}

async function pageCanvas(pdf: Awaited<ReturnType<typeof openPdf>>, number: number) {
  const page = await pdf.getPage(number);
  const { width, height } = page.getViewport({ scale: 1 });
  const viewport = page.getViewport({ scale: 1750 / Math.max(width, height) });
  const canvas = document.createElement("canvas");
  canvas.width = viewport.width;
  canvas.height = viewport.height;
  await page.render({ canvas, viewport }).promise;
  page.cleanup();
  return canvas;
}

export async function mapCanvas(documentId: number, page: number) {
  const response = await api(`/documents/${documentId}/pdf`);
  if (!response.ok) throw new Error();
  const pdf = await openPdf(await response.arrayBuffer());
  try {
    return await pageCanvas(pdf, page);
  } finally {
    await pdf.loadingTask.destroy();
  }
}

export function imageNode(canvas: HTMLCanvasElement, alt: string, budget = 1_900_000): JSONContent {
  let src = canvas.toDataURL("image/jpeg", 0.83);
  for (const quality of [0.72, 0.6, 0.48]) {
    if (src.length <= budget) break;
    src = canvas.toDataURL("image/jpeg", quality);
  }
  if (src.length > budget) {
    const smaller = document.createElement("canvas");
    const ratio = Math.sqrt(budget / src.length) * 0.9;
    smaller.width = Math.floor(canvas.width * ratio);
    smaller.height = Math.floor(canvas.height * ratio);
    smaller.getContext("2d")!.drawImage(canvas, 0, 0, smaller.width, smaller.height);
    src = smaller.toDataURL("image/jpeg", 0.54);
  }
  return { type: "image", attrs: { src, alt } };
}

export async function handwrittenPages(files: File[], label: string) {
  if (files.reduce((size, file) => size + file.size, 0) > 40_000_000) throw new Error();
  const pages: JSONContent[] = [];
  for (const file of files) {
    if (file.type === "application/pdf") {
      const pdf = await openPdf(await file.arrayBuffer());
      try {
        if (pdf.numPages + pages.length > 24) throw new Error();
        for (let i = 1; i <= pdf.numPages; i++) {
          pages.push(imageNode(await pageCanvas(pdf, i), label, 292000));
        }
      } finally {
        await pdf.loadingTask.destroy();
      }
    } else {
      if (!["image/png", "image/jpeg"].includes(file.type) || pages.length >= 24) throw new Error();
      const bitmap = await createImageBitmap(file);
      const ratio = Math.min(1, 1750 / Math.max(bitmap.width, bitmap.height));
      const canvas = document.createElement("canvas");
      canvas.width = Math.max(1, Math.round(bitmap.width * ratio));
      canvas.height = Math.max(1, Math.round(bitmap.height * ratio));
      const ctx = canvas.getContext("2d")!;
      ctx.fillStyle = "white";
      ctx.fillRect(0, 0, canvas.width, canvas.height);
      ctx.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
      bitmap.close();
      pages.push(imageNode(canvas, label, 292000));
    }
  }
  return pages;
}
