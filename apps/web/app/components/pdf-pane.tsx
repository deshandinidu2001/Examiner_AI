"use client";

import { useEffect, useRef, useState } from "react";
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
  const [manualPage, setManualPage] = useState<{ from: number; page: number }>();
  const [pages, setPages] = useState(0);
  const viewport = useRef<HTMLDivElement>(null);
  const page = Math.min(Math.max(
    manualPage?.from === citation.pdf_page ? manualPage.page : citation.pdf_page, 1,
  ), pages || citation.pdf_page);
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
    return () => {
      controller.abort();
      if (url) URL.revokeObjectURL(url);
    };
  }, [citation.document_id]);
  useEffect(() => {
    const element = viewport.current;
    if (!element) return;
    const observer = new ResizeObserver(([entry]) => {
      setWidth(Math.min(760, Math.floor(entry.contentRect.width)));
    });
    observer.observe(element);
    return () => observer.disconnect();
  }, [file]);
  const unavailable = language === "si" ? "ලේඛනය ලබාගත නොහැක." : "The document is unavailable.";
  const loading = language === "si" ? "පිටුව විවෘත කරමින්…" : "Opening document…";
  if (failed) return <p role="alert">{unavailable}</p>;
  if (!file) return <p role="status">{loading}</p>;
  return <div ref={viewport} className="document-viewport">
    {pages > 0 && <div className="document-pagination">
      <button className="secondary" type="button" disabled={page <= 1}
        onClick={() => setManualPage({ from: citation.pdf_page, page: page - 1 })}>
        {language === "si" ? "පෙර පිටුව" : "Previous page"}
      </button>
      <span role="status">{language === "si" ? "පිටුව" : "Page"} {page} / {pages}</span>
      <button className="secondary" type="button" disabled={page >= pages}
        onClick={() => setManualPage({ from: citation.pdf_page, page: page + 1 })}>
        {language === "si" ? "ඊළඟ පිටුව" : "Next page"}
      </button>
    </div>}
    <Document file={file} loading={loading} error={unavailable}
      onLoadSuccess={({ numPages }) => setPages(numPages)}>
      {pages > 0 && width > 0 && <Page pageNumber={page} width={width}
        renderAnnotationLayer={false} renderTextLayer={false} error={unavailable} />}
    </Document>
  </div>;
}
