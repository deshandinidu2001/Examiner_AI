"use client";

import { useEffect, useState } from "react";
import { Document, Page, pdfjs } from "react-pdf";
import { api } from "../lib/api";
import type { TextbookReference } from "../lib/exam";

pdfjs.GlobalWorkerOptions.workerSrc = new URL(
  "pdfjs-dist/build/pdf.worker.min.mjs",
  import.meta.url,
).toString();

export function PdfPane({ citation, language }: { citation: TextbookReference; language: "en" | "si" }) {
  const [file, setFile] = useState<string>();
  const [failed, setFailed] = useState(false);
  const [width, setWidth] = useState(400);
  useEffect(() => {
    const controller = new AbortController();
    let url: string | undefined;
    api(`/documents/${citation.document_id}/pdf`, { signal: controller.signal })
      .then(async (response) => {
        if (!response.ok) throw new Error("PDF unavailable");
        const blob = await response.blob();
        if (!controller.signal.aborted) {
          url = URL.createObjectURL(blob);
          setFile(url);
        }
      })
      .catch(() => { if (!controller.signal.aborted) setFailed(true); });
    const adapt = () => setWidth(Math.min(720, Math.max(220, window.innerWidth - 65)));
    adapt();
    window.addEventListener("resize", adapt);
    return () => {
      controller.abort();
      window.removeEventListener("resize", adapt);
      if (url) URL.revokeObjectURL(url);
    };
  }, [citation.document_id]);
  const unavailable = language === "si" ? "පොතේ පිටුව ලබාගත නොහැක." : "The textbook page is unavailable.";
  const loading = language === "si" ? "පිටුව විවෘත කරමින්…" : "Opening textbook page…";
  if (failed) return <p role="alert">{unavailable}</p>;
  if (!file) return <p role="status">{loading}</p>;
  return (
    <Document file={file} loading={loading} error={unavailable}>
      <Page pageNumber={citation.pdf_page} width={width}
        renderAnnotationLayer={false} renderTextLayer={false} error={unavailable} />
    </Document>
  );
}
