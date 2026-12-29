import { BookOpen, FileText, ListTree, ScanLine } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import type { Language } from "../lib/api";
import { readingText, studyText } from "../lib/lesson-text";
import type { Concept } from "../lib/studio-content";
import { LessonFigure } from "./lesson-figure";

type Text = { kind: "heading" | "paragraph" | "list_item"; text: string };
type Asset = {
  kind: "figure" | "table";
  region: { left: number; top: number; right: number; bottom: number };
  caption?: string | null;
  rows?: string[][] | null;
};
export type ReaderPage = {
  page: number;
  title?: string | null;
  printed_page?: string | null;
  ocr?: boolean;
  needs_review: boolean;
  items: (Text | Asset)[];
};

const copy = {
  en: {
    contents: "In this chapter", page: "Page", original: "Open textbook page", figure: "Textbook figure",
    table: "Textbook table", review: "Check unclear text against the original page.",
    empty: "Open the original page to read this material.", unavailable: "The image is unavailable. Open the textbook page.",
    overview: "Chapter study notes", unreadable: "Read this page in the original textbook.",
    modes: "Reading view", layout: "Original layout", text: "Selectable text",
    scan: "Some text was transcribed from scans. Use the page links to check formulas or unclear text.",
  },
  si: {
    contents: "මෙම පරිච්ඡේදයේ", page: "පිටුව", original: "පෙළපොත් පිටුව අරින්න", figure: "පෙළපොත් රූපය",
    table: "පෙළපොත් වගුව", review: "අපැහැදිලි පෙළ මුල් පිටුව සමඟ සසඳන්න.",
    empty: "මෙම කොටස කියවීමට මුල් පිටුව අරින්න.", unavailable: "රූපය ලබාගත නොහැක. පෙළපොත් පිටුව අරින්න.",
    overview: "පාඩමේ අධ්‍යයන සටහන්", unreadable: "මෙම පිටුව මුල් පෙළපොතෙන් කියවන්න.",
    modes: "කියවීමේ දසුන", layout: "මුල් පිටු", text: "තෝරාගත හැකි පෙළ",
    scan: "පෙළෙහි කොටසක් ස්කෑන් පිටුවලින් ලබාගෙන ඇත. සූත්‍ර හෝ අපැහැදිලි පෙළ මුල් පිටුවෙන් පරීක්ෂා කරන්න.",
  },
};

function pageFromHash(): number | undefined {
  const match = window.location.hash.match(/^#(?:page|section)-(\d+)(?:-\d+)?$/);
  return match ? Number(match[1]) : undefined;
}

export function ChapterNotes({ id, pages: sourcePages, language, contentLanguage, overview, unreadablePages, open }: {
  id: number;
  pages: ReaderPage[];
  language: Language;
  contentLanguage: "si" | "en" | "mixed";
  overview?: Concept[];
  unreadablePages?: number[];
  open: (page: ReaderPage) => void;
}) {
  const t = copy[language];
  const pages = useMemo(() => sourcePages.map(page => {
    if (!page.ocr) return page;
    if (unreadablePages?.includes(page.page)) return { ...page, title: undefined, items: [] };
    const clean = (text: string) => readingText(text, true);
    const heading = (text: string) => contentLanguage === "mixed" ? clean(text) : studyText(text, contentLanguage, true);
    return { ...page, title: page.title ? heading(page.title) : undefined, items: page.items.map(item =>
      "text" in item ? { ...item, text: item.kind === "heading" ? heading(item.text) ?? "" : clean(item.text) }
        : { ...item, caption: item.caption ? clean(item.caption) || null : null }) };
  }), [contentLanguage, sourcePages, unreadablePages]);
  const root = useRef<HTMLDivElement>(null);
  const toolbar = useRef<HTMLDivElement>(null);
  const pendingPage = useRef<number>(undefined);
  const [mode, setMode] = useState<"source" | "text">(() =>
    typeof window !== "undefined" && window.location.hash.startsWith("#section-") ? "text"
      : sourcePages.some(page => page.ocr || page.needs_review) ? "source" : "text");
  const sourceMode = mode === "source";
  const [mobileOpen, setMobileOpen] = useState(false);
  const [active, setActive] = useState(pages[0].page);
  const pageLabel = (page: ReaderPage) => `${t.page} ${page.page}`;

  useEffect(() => {
    const sections = Array.from(root.current?.querySelectorAll<HTMLElement>("[data-reader-page]") ?? []);
    if (!sections.length) return;
    function scrollToAnchor() {
      const number = pageFromHash();
      if (number === undefined) return;
      const section = sections.find(item => Number(item.dataset.readerPage) === number);
      const heading = document.getElementById(window.location.hash.slice(1));
      (heading ?? section)?.scrollIntoView();
      if (section) setActive(number);
    }
    function jumpFromStudio(event: Event) {
      const page = (event as CustomEvent<number>).detail;
      if (sections.some(section => Number(section.dataset.readerPage) === page)) {
        window.location.hash = `page-${page}`;
        scrollToAnchor();
      }
    }
    let pending = 0;
    function readScroll() {
      cancelAnimationFrame(pending);
      pending = requestAnimationFrame(() => {
        const edge = Math.max(125, (toolbar.current?.getBoundingClientRect().bottom ?? 0) + 12);
        const visible = sections.find(section => section.getBoundingClientRect().bottom > edge) ?? sections[sections.length - 1];
        setActive(Number(visible.dataset.readerPage));
      });
    }
    if (window.location.hash) {
      scrollToAnchor();
    } else {
      const lastPage = Number(sessionStorage.getItem(`chapter-${id}`));
      if (lastPage !== Number(sections[0].dataset.readerPage)) {
        sections.find(section => Number(section.dataset.readerPage) === lastPage)?.scrollIntoView();
      }
    }
    readScroll();
    window.addEventListener("hashchange", scrollToAnchor);
    window.addEventListener("scroll", readScroll, { passive: true });
    window.addEventListener("resize", readScroll);
    window.addEventListener("lesson-jump", jumpFromStudio);
    return () => {
      cancelAnimationFrame(pending);
      window.removeEventListener("hashchange", scrollToAnchor);
      window.removeEventListener("scroll", readScroll);
      window.removeEventListener("resize", readScroll);
      window.removeEventListener("lesson-jump", jumpFromStudio);
    };
  }, [id]);

  useEffect(() => {
    if (pendingPage.current === undefined) return;
    const destination = document.getElementById(`page-${pendingPage.current}`);
    pendingPage.current = undefined;
    destination?.scrollIntoView();
  }, [mode]);

  function chooseMode(next: "source" | "text") {
    if (next === mode) return;
    const page = document.getElementById(`page-${active}`);
    if (page && page.getBoundingClientRect().top < (toolbar.current?.getBoundingClientRect().bottom ?? 0) + 16) {
      pendingPage.current = active;
    }
    if (next === "source" && window.location.hash.startsWith("#section-")) {
      window.history.replaceState(window.history.state, "", `#page-${active}`);
    }
    setMode(next);
  }

  useEffect(() => {
    sessionStorage.setItem(`chapter-${id}`, String(active));
    const outline = root.current?.querySelector("nav");
    const link = outline?.querySelector('[aria-current="location"]');
    if (!outline || !link || !outline.clientHeight) return;
    const viewport = outline.getBoundingClientRect();
    const position = link.getBoundingClientRect();
    if (position.top < viewport.top) outline.scrollTop += position.top - viewport.top - 8;
    if (position.bottom > viewport.bottom) outline.scrollTop += position.bottom - viewport.bottom + 8;
  }, [active, id, mobileOpen]);

  function focusLink(destination: string) {
    setMobileOpen(false);
    requestAnimationFrame(() => document.getElementById(destination)?.focus({ preventScroll: true }));
  }

  return <div className="chapter-notes" ref={root} id="reader">
    <aside className="notes-outline" data-open={mobileOpen}>
      <button className="secondary notes-outline-toggle" type="button" aria-expanded={mobileOpen}
        aria-controls={`outline-${id}`} onClick={() => setMobileOpen(value => !value)}>
        <ListTree size={18} aria-hidden="true" /> {t.contents}
      </button>
      <nav id={`outline-${id}`} aria-label={t.contents}>
        <h2>{t.contents}</h2>
        <ol>{pages.map(page => <li key={page.page}>
          <a href={`#page-${page.page}`} aria-current={active === page.page ? "location" : undefined}
            onClick={() => focusLink(`page-${page.page}`)}>
            {page.title ? <><span className="notes-page-number">{page.page}</span><span>{page.title}</span></>
              : <span>{pageLabel(page)}</span>}
          </a>
          {!sourceMode && page.page === active && page.items.some((item, index) => item.kind === "heading" && item.text && (index !== 0 || item.text !== page.title)) &&
            <ol className="notes-subsections">{page.items.map((item, index) =>
              item.kind === "heading" && item.text && (index !== 0 || item.text !== page.title) && <li key={index}>
                <a href={`#section-${page.page}-${index}`} onClick={() => focusLink(`section-${page.page}-${index}`)}>{item.text}</a>
              </li>)}</ol>}
        </li>)}</ol>
      </nav>
    </aside>
    <div className="notes-pages">
      <div className="reader-toolbar" ref={toolbar}>
        <div className="reader-view-options" role="group" aria-label={t.modes}>
          <button type="button" aria-pressed={sourceMode} onClick={() => chooseMode("source")}>
            <ScanLine size={16} aria-hidden="true" />{t.layout}
          </button>
          <button type="button" aria-pressed={!sourceMode} onClick={() => chooseMode("text")}>
            <FileText size={16} aria-hidden="true" />{t.text}
          </button>
        </div>
        <span className="reader-position">{t.page} {active}</span>
      </div>
      {!!overview?.length && <details className="notes-sheet lesson-editorial" open lang={contentLanguage}>
        <summary>{t.overview}</summary>
        <ul>{overview.map(concept => <li key={concept.title}>
          <strong>{concept.title}</strong><span>{concept.points[0]}</span>
          {concept.page && <a href={`#page-${concept.page}`}>{t.page} {concept.page}</a>}
        </li>)}</ul>
      </details>}
      {!sourceMode && pages.some(page => page.ocr) && <p className="notes-scan-hint">{t.scan}</p>}
      {pages.map(page => <section className="notes-sheet" id={`page-${page.page}`} tabIndex={-1}
        aria-labelledby={`notes-heading-${id}-${page.page}`} data-reader-page={page.page} key={page.page}>
        <header className="notes-sheet-header">
          <h2 id={`notes-heading-${id}-${page.page}`} lang={contentLanguage === "mixed" ? undefined : contentLanguage}>
            {page.title ?? pageLabel(page)}
          </h2>
          <button className="secondary notes-source" type="button" onClick={() => open(page)}
            aria-label={`${t.original} ${page.page}`}>
            <BookOpen size={16} aria-hidden="true" />{pageLabel(page)}
          </button>
        </header>
        {sourceMode ? <figure className="notes-source-page">
          <LessonFigure lazy ratio={0.707} path={`/lessons/${id}/figure/page/${page.page}`}
            label={`${t.layout} · ${pageLabel(page)}`} unavailable={t.unavailable} />
        </figure> : <>
        {!page.items.length ? <p className="notes-source-hint">{t.unreadable}</p> :
          page.needs_review && <p className="notes-source-hint">{t.review}</p>}
        <div className="notes-text" lang={contentLanguage === "mixed" ? undefined : contentLanguage}>
          {page.items.map((item, index) => {
            if ("text" in item && !item.text) return null;
            if (item.kind === "heading") return index === 0 && item.text === page.title ? null : <h3 tabIndex={-1}
              id={`section-${page.page}-${index}`} key={index}>{item.text}</h3>;
            if ("text" in item) {
              const lines = item.text.split("\n");
              const text = lines.map((line, lineIndex) => {
                const preserve = /^[\s\d.,+÷×=<>−\-/()²³]+$/u.test(line);
                return <span key={lineIndex} className={preserve ? "notes-formula-line" : undefined}>
                  {line}{lineIndex + 1 < lines.length ? " " : ""}
                </span>;
              });
              return <p className={item.kind === "list_item" ? "notes-list-item" : undefined} key={index}>{text}</p>;
            }
            const label = item.caption ?? `${item.kind === "table" ? t.table : t.figure} · ${pageLabel(page)}`;
            return <figure className="notes-asset" key={index}>
              {item.kind === "table" && item.rows?.length ? <div className="notes-table-scroll" tabIndex={0}
                role="region" aria-label={label}>
                <table aria-label={label}><tbody>{item.rows.map((row, rowIndex) => <tr key={rowIndex}>
                  {row.map((cell, column) => <td key={column}>{cell}</td>)}
                </tr>)}</tbody></table>
              </div> : <LessonFigure lazy
                ratio={(item.region.right - item.region.left) / Math.max(1, item.region.bottom - item.region.top) * 0.72}
                path={`/lessons/${id}/figure/notes/${page.page}/${index}`} label={label} unavailable={t.unavailable} />}
              {item.caption && <figcaption>{item.caption}</figcaption>}
            </figure>;
          })}
        </div></>}
      </section>)}
    </div>
  </div>;
}
