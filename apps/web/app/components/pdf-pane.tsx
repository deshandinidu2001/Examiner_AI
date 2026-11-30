"use client";

import { useEffect, useRef, useState } from "react";
import type { PDFDocumentProxy } from "pdfjs-dist";
import { Document, Page, pdfjs } from "react-pdf";
import { api } from "../lib/api";
import type { TextbookReference } from "../lib/exam";

pdfjs.GlobalWorkerOptions.workerSrc = new URL(
  "pdfjs-dist/build/pdf.worker.min.mjs",
  import.meta.url,
).toString();

const pdfOptions = {
  wasmUrl: "/pdf-assets/wasm/",
  cMapUrl: "/pdf-assets/cmaps/",
  iccUrl: "/pdf-assets/iccs/",
  standardFontDataUrl: "/pdf-assets/standard_fonts/",
};

const copy = {
  en: {
    unavailable: "The document is unavailable.", loading: "Opening document…",
    previous: "Previous page", next: "Next page", page: "Page", fitWidth: "Fit width",
  },
  si: {
    unavailable: "ලේඛනය ලබාගත නොහැක.", loading: "පිටුව විවෘත කරමින්…",
    previous: "පෙර පිටුව", next: "ඊළඟ පිටුව", page: "පිටුව", fitWidth: "පළලට ගළපන්න",
  },
};

export function PdfPane({ citation, language, anchor }: {
  citation: TextbookReference;
  language: "en" | "si";
  anchor?: number;
}) {
  const [file, setFile] = useState<ArrayBuffer>();
  const [failed, setFailed] = useState(false);
  const [pdf, setPdf] = useState<PDFDocumentProxy>();
  const [box, setBox] = useState({ width: 0, height: 0 });
  const [pageSize, setPageSize] = useState<{ page: number; ratio: number }>();
  const [pageError, setPageError] = useState<number>();
  const [fitWidth, setFitWidth] = useState(false);
  const [selection, setSelection] = useState({ anchor, source: citation.pdf_page, page: citation.pdf_page });
  const stage = useRef<HTMLDivElement>(null);
  const t = copy[language];
  const changedSource = selection.anchor !== anchor || selection.source !== citation.pdf_page;
  if (changedSource) setSelection({ anchor, source: citation.pdf_page, page: citation.pdf_page });
  const pages = pdf?.numPages ?? 0;
  const page = Math.min(Math.max(changedSource ? citation.pdf_page : selection.page, 1), pages || 1);
  const pageWidth = pageSize?.page === page
    ? Math.floor(fitWidth ? box.width : Math.min(box.width, box.height * pageSize.ratio))
    : 0;

  useEffect(() => {
    const controller = new AbortController();
    api(`/documents/${citation.document_id}/pdf`, { signal: controller.signal })
      .then(async (response) => {
        if (!response.ok) throw new Error("PDF unavailable");
        const data = await response.arrayBuffer();
        if (!controller.signal.aborted) setFile(data);
      })
      .catch(() => { if (!controller.signal.aborted) setFailed(true); });
    return () => controller.abort();
  }, [citation.document_id]);
  useEffect(() => {
    const element = stage.current;
    if (!element) return;
    const observer = new ResizeObserver(([entry]) => {
      const { width, height } = entry.contentRect;
      setBox({ width, height });
    });
    observer.observe(element);
    return () => observer.disconnect();
  }, []);

  useEffect(() => {
    if (!pdf) return;
    let active = true;
    pdf.getPage(page).then((item) => {
      if (!active) return;
      const { width, height } = item.getViewport({ scale: 1 });
      setPageSize({ page, ratio: width / height });
      setPageError(undefined);
    }).catch(() => { if (active) setPageError(page); });
    return () => { active = false; };
  }, [pdf, page]);

  useEffect(() => {
    if (stage.current) stage.current.scrollTop = 0;
  }, [page, anchor]);

  function move(by: number) {
    setSelection({ anchor, source: citation.pdf_page, page: page + by });
  }

  return <div className="document-viewport">
    {pages > 0 && <div className="document-pagination">
      <div className="page-navigation">
        <button className="secondary page-step" type="button" disabled={page <= 1}
          aria-label={t.previous} title={t.previous} onClick={() => move(-1)}>
          <span aria-hidden="true">‹</span>
        </button>
        <span role="status">{t.page} {page} / {pages}</span>
        <button className="secondary page-step" type="button" disabled={page >= pages}
          aria-label={t.next} title={t.next} onClick={() => move(1)}>
          <span aria-hidden="true">›</span>
        </button>
      </div>
      <button className="secondary fit-width" type="button" aria-pressed={fitWidth}
        onClick={() => setFitWidth(!fitWidth)}>{t.fitWidth}</button>
    </div>}
    <div ref={stage} className="document-stage" data-fit-width={fitWidth}>
      {failed && <p role="alert">{t.unavailable}</p>}
      {!failed && !file && <p role="status">{t.loading}</p>}
      {file && <Document file={file} options={pdfOptions} suspense={false}
        loading={t.loading} error={t.unavailable} onLoadSuccess={setPdf}>
        {pageError === page && <p role="alert">{t.unavailable}</p>}
        {pageWidth > 0 && <Page pageNumber={page} width={pageWidth} suspense={false}
          onRenderError={() => setPageError(page)} renderAnnotationLayer={false}
          renderTextLayer={false} loading={t.loading} error={t.unavailable} />}
      </Document>}
    </div>
  </div>;
}
