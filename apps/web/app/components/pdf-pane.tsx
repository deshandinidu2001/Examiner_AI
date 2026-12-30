"use client";

import { Search, Maximize, ChevronLeft, ChevronRight, ZoomIn, ZoomOut } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import type { PDFDocumentProxy } from "pdfjs-dist";
import { Document, Page, pdfjs } from "react-pdf";
import { api } from "../lib/api";
import type { PaperRegion, TextbookReference } from "../lib/exam";
import { PdfScroll } from "./pdf-scroll";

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
    fullPage: "Full page", focus: "Focus question", question: "Question", scroll: "PDF pages",
  },
  si: {
    unavailable: "ලේඛනය ලබාගත නොහැක.", loading: "පිටුව විවෘත කරමින්…",
    previous: "පෙර පිටුව", next: "ඊළඟ පිටුව", page: "පිටුව", fitWidth: "පළලට ගළපන්න",
    fullPage: "සම්පූර්ණ පිටුව", focus: "ප්‍රශ්නය පමණක්", question: "ප්‍රශ්නය", scroll: "PDF පිටු",
  },
};

export function PdfPane({ citation, language, anchor, question, originalRequest = 0, continuous = false }: {
  citation: TextbookReference;
  language: "en" | "si";
  anchor?: number;
  question?: { number: number; regions?: PaperRegion[] | null };
  originalRequest?: number;
  continuous?: boolean;
}) {
  const [finding,find]=useState(false);
  const [searching,search]=useState(false);
  const [missing,miss]=useState(false);
  const searchSeq=useRef(0);
  const [zoom, magnify] = useState(1);
  const [file, setFile] = useState<ArrayBuffer>();
  const [failed, setFailed] = useState(false);
  const [pdf, setPdf] = useState<PDFDocumentProxy>();
  const [box, setBox] = useState({ width: 0, height: 0 });
  const [pageSize, setPageSize] = useState<{ page: number; ratio: number }>();
  const [pageError, setPageError] = useState<number>();
  const [fitWidth, setFitWidth] = useState(false);
  const [visiblePage, setVisiblePage] = useState(citation.pdf_page);
  const [selection, setSelection] = useState({
    anchor, source: citation.pdf_page, page: citation.pdf_page, full: false, originalRequest,
  });
  const viewportRef=useRef<HTMLDivElement>(null);
  const stage = useRef<HTMLDivElement>(null);
  const originalPage = useRef<HTMLDivElement>(null);
  const t = copy[language];
  const changedSource = selection.anchor !== anchor || selection.source !== citation.pdf_page;
  const openOriginal = selection.originalRequest !== originalRequest;
  const full = !changedSource && (openOriginal || selection.full);
  if (changedSource || openOriginal) {
    setSelection({ anchor, source: citation.pdf_page, page: citation.pdf_page, full, originalRequest });
  }
  const pages = pdf?.numPages ?? 0;
  const page = Math.min(Math.max(continuous ? visiblePage
    : changedSource || openOriginal ? citation.pdf_page : selection.page, 1), pages || 1);
  const sourceRegions = page === citation.pdf_page ? question?.regions ?? [] : [];
  const regions = full ? [] : sourceRegions;
  const focus = regions.length > 0;
  const highlightTop = full && sourceRegions.length ? Math.min(...sourceRegions.map((item) => item.top)) : undefined;
  const widthFraction = focus ? Math.max(...regions.map((item) => item.right - item.left)) / 1000 : 1;
  const heightFraction = focus ? regions.reduce((sum, item) => sum + item.bottom - item.top, 0) / 1000 : 1;
  const availableHeight = Math.max(0, box.height - Math.max(0, regions.length - 1) * 10);
  const pageWidth = pageSize?.page === page
    ? Math.floor(zoom * Math.min(box.width / widthFraction,
      fitWidth ? Infinity : availableHeight * pageSize.ratio / heightFraction))
    : 0;
  const pageHeight = pageWidth / (pageSize?.ratio ?? 1);

  useEffect(() => {
    const controller = new AbortController();
    const url = citation.bookletSession ? `/sessions/${citation.bookletSession}/booklet/scheme`
      : `/documents/${citation.document_id}/pdf`;
    api(url, { signal: controller.signal })
      .then(async (response) => {
        if (!response.ok) throw new Error("PDF unavailable");
        const data = await response.arrayBuffer();
        if (!controller.signal.aborted) setFile(data);
      })
      .catch(() => { if (!controller.signal.aborted) setFailed(true); });
    return () => controller.abort();
  }, [citation.document_id, citation.bookletSession]);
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
    if (!pdf || continuous) return;
    let active = true;
    pdf.getPage(page).then((item) => {
      if (!active) return;
      const { width, height } = item.getViewport({ scale: 1 });
      setPageSize({ page, ratio: width / height });
      setPageError(undefined);
    }).catch(() => { if (active) setPageError(page); });
    return () => { active = false; };
  }, [continuous, pdf, page]);

  useEffect(() => {
    if (!continuous && stage.current) stage.current.scrollTop = 0;
  }, [continuous, page, anchor, focus, originalRequest]);

  useEffect(() => {
    const viewport = stage.current;
    const frame = originalPage.current;
    if (!viewport || !frame || highlightTop === undefined) return;
    const pageTop = frame.getBoundingClientRect().top - viewport.getBoundingClientRect().top + viewport.scrollTop;
    viewport.scrollTop = pageTop + pageHeight * highlightTop / 1000 - 16;
  }, [page, anchor, focus, pageHeight, highlightTop, originalRequest]);

  async function locate(term:string){
    if(!pdf||!term.trim())return;
    search(true);miss(false);
    const token=++searchSeq.current;
    try{
      for(let offset=1;offset<=pages;offset++){
        const target=(page+offset-1)%pages+1;
        const content=await (await pdf.getPage(target)).getTextContent();
        if(token!==searchSeq.current)return;
        const value=content.items.map(i=>"str" in i?i.str:"").join(" ").normalize("NFC");
        if(value.toLowerCase().includes(term.trim().normalize("NFC").toLowerCase())){
          move(target-page);
          return;
        }
      }
      miss(true);
    }catch{if(token===searchSeq.current)miss(true)}
    finally{if(token===searchSeq.current)search(false)}
  }

  function move(by: number) {
    setSelection({ anchor, source: citation.pdf_page, page: page + by, full: true, originalRequest });
  }

  const pageContent = <Page pageNumber={page} width={pageWidth} suspense={false}
    onRenderError={() => setPageError(page)} renderAnnotationLayer={false}
    renderTextLayer={false} loading={t.loading} error={t.unavailable} />;

  return <div className="document-viewport" ref={viewportRef}>
    {pages > 0 && <div className="document-pagination">
      <div className="page-navigation">
        {!focus && <button className="secondary page-step" type="button" disabled={page <= 1}
          aria-label={t.previous} title={t.previous} onClick={() => move(-1)}>
          <ChevronLeft size={16}/>
        </button>}
        {question && <strong className="document-question">{t.question} {question.number}</strong>}
        {!focus && <input key={page} aria-label={language==="si"?"පිටුවට යන්න":"Go to page"} type="number" min={1} max={pages} defaultValue={page}
          onKeyDown={e=>{if(e.key==="Enter") e.currentTarget.blur()}}
          onBlur={e=>{const n=e.currentTarget.valueAsNumber;if(Number.isInteger(n)&&n>=1&&n<=pages)move(n-page);else e.target.value=String(page)}}/>}
        <span role="status">{t.page} {page} / {pages}</span>
        {!focus && <button className="secondary page-step" type="button" disabled={page >= pages}
          aria-label={t.next} title={t.next} onClick={() => move(1)}>
          <ChevronRight size={16}/>
        </button>}
      </div>
      <div className="page-navigation">
        {!!question?.regions?.length && <button className="secondary" type="button" onClick={() =>
          setSelection({ anchor, source: citation.pdf_page, page: citation.pdf_page, full: focus, originalRequest })}>
          {focus ? t.fullPage : t.focus}
        </button>}
        {!question && <button className="secondary" aria-label={language==="si"?"සොයන්න":"Search PDF"} aria-pressed={finding}
          onClick={()=>{searchSeq.current++;find(!finding);search(false);miss(false)}}><Search size={16}/></button>}
        {!question && <button className="secondary" aria-label={language==="si"?"පූර්ණ තිරය":"Fullscreen"} onClick={()=>{
          if(document.fullscreenElement)void document.exitFullscreen();
          else void viewportRef.current?.requestFullscreen?.().catch(()=>undefined);
        }}><Maximize size={16}/></button>}
        <button className="secondary" disabled={zoom<=.75} onClick={()=>magnify(zoom-.25)} aria-label={language==="si"?"කුඩා කරන්න":"Zoom out"}><ZoomOut size={16}/></button>
        <button className="secondary" disabled={zoom>=2} onClick={()=>magnify(zoom+.25)} aria-label={language==="si"?"විශාල කරන්න":"Zoom in"}><ZoomIn size={16}/></button>
        <button className="secondary fit-width" type="button" aria-pressed={fitWidth}
          onClick={() => { magnify(1);setFitWidth(!fitWidth); }}>{t.fitWidth}</button>
      </div>
    </div>}
    {finding && <form className="pdf-find" onSubmit={event=>{event.preventDefault();void locate(String(new FormData(event.currentTarget).get("query")))}}>
      <input required type="search" name="query" placeholder={language==="si"?"පෙළ සොයන්න":"Search embedded text"} />
      <button className="secondary" disabled={searching}>{searching?"…":language==="si"?"ඊළඟ":"Find next"}</button>
      {missing&&<small>{language==="si"?"පෙළ හමු නොවීය":"No searchable match"}</small>}
    </form>}
    <div ref={stage} className="document-stage" data-fit-width={fitWidth} data-question-focus={focus}
      data-continuous={continuous} role={continuous ? "region" : undefined}
      aria-label={continuous ? t.scroll : undefined} tabIndex={continuous ? 0 : undefined}>
      {failed && <p role="alert">{t.unavailable}</p>}
      {!failed && !file && <p role="status">{t.loading}</p>}
      {file && <Document file={file} options={pdfOptions} suspense={false}
        loading={t.loading} error={t.unavailable} onLoadSuccess={setPdf}>
        {pageError === page && <p role="alert">{t.unavailable}</p>}
        {continuous && pages > 0 && box.width > 0 && box.height > 0 &&
          <PdfScroll stage={stage} total={pages} jump={selection} width={box.width} height={box.height}
            zoom={zoom} fitWidth={fitWidth} onPage={setVisiblePage} loading={t.loading} unavailable={t.unavailable} />}
        {!continuous && pageWidth > 0 && (focus ? <div className="document-regions">
          {regions.map(({ left, top, right, bottom }) => <div className="document-region" key={`${left}-${top}`} style={{
            width: pageWidth * (right - left) / 1000, height: pageHeight * (bottom - top) / 1000,
          }}>
            <div className="document-region-page" style={{ left: -pageWidth * left / 1000, top: -pageHeight * top / 1000 }}>
              {pageContent}
            </div>
          </div>)}
        </div> : highlightTop !== undefined ? <div className="document-source-page" ref={originalPage}
          style={{ width: pageWidth, height: pageHeight }}>
          {pageContent}
          {sourceRegions.map(({ left, top, right, bottom }) => <div aria-hidden="true" className="document-question-outline"
            key={`${left}-${top}-${right}-${bottom}`} style={{
              left: pageWidth * left / 1000, top: pageHeight * top / 1000,
              width: pageWidth * (right - left) / 1000, height: pageHeight * (bottom - top) / 1000,
            }} />)}
        </div> : pageContent)}
      </Document>}
    </div>
  </div>;
}
