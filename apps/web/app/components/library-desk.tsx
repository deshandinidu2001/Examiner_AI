"use client";

import { useEffect, useState } from "react";
import { api, type Language, type Subject } from "../lib/api";
import type { TextbookReference } from "../lib/exam";

type Kind = "textbook" | "paper";
type Publication = {
  id: number;
  subject_id: number;
  kind: Kind;
  title: string;
  year: number | null;
  language: "en" | "si" | "mixed" | null;
};

export type ViewerSource = TextbookReference;

const copy = {
  en: {
    title: "Library", intro: "Open textbooks and past papers by subject.",
    textbook: "Textbooks", paper: "Past papers", subject: "Subject", all: "All subjects",
    filters: "Document type", loading: "Loading library…", failed: "The library is unavailable.",
    retry: "Try again", empty: "No PDFs match this selection. Try a different subject or type.",
    en: "English", si: "Sinhala", mixed: "Mixed",
  },
  si: {
    title: "පුස්තකාලය", intro: "විෂය අනුව පෙළපොත් සහ පසුගිය ප්‍රශ්න පත්‍ර විවෘත කරන්න.",
    textbook: "පෙළපොත්", paper: "පසුගිය ප්‍රශ්න පත්‍ර", subject: "විෂය", all: "සියලු විෂයයන්",
    filters: "ලේඛන වර්ගය", loading: "පුස්තකාලය ලබාගනිමින්…", failed: "පුස්තකාලය ලබාගත නොහැක.",
    retry: "නැවත උත්සාහ කරන්න",
    empty: "ගැළපෙන ලේඛන නැත. වෙනත් විෂයක් හෝ ලේඛන වර්ගයක් තෝරන්න.",
    en: "ඉංග්‍රීසි", si: "සිංහල", mixed: "මිශ්‍ර",
  },
};

export function LibraryDesk({ language, subjects, initialSubject, onOpen }: {
  initialSubject: string;
  language: Language;
  subjects: Subject[];
  onOpen: (source: ViewerSource) => void;
}) {
  const [kind, setKind] = useState<Kind>("textbook");
  const [subject, setSubject] = useState(initialSubject);
  const [documents, setDocuments] = useState<Publication[]>();
  const [failed, setFailed] = useState(false);
  const [request, setRequest] = useState(0);
  const t = copy[language];
  const names = new Map(subjects.map((item) => [
    item.id, language === "si" ? item.name_si : item.name_en,
  ]));

  useEffect(() => {
    const controller = new AbortController();
    api("/library", { signal: controller.signal })
      .then(async (response) => {
        if (!response.ok) throw new Error();
        const entries = await response.json() as Publication[];
        if (!controller.signal.aborted) setDocuments(entries);
      })
      .catch(() => { if (!controller.signal.aborted) setFailed(true); });
    return () => controller.abort();
  }, [request]);

  const filtered = documents?.filter((item) =>
    item.kind === kind && (!subject || item.subject_id === Number(subject)));

  return <section className="library">
    <header className="section-heading"><h2>{t.title}</h2><p className="muted">{t.intro}</p></header>
    <div className="library-filters">
      <div className="library-types" role="group" aria-label={t.filters}>
        <button type="button" aria-pressed={kind === "textbook"} onClick={() => setKind("textbook")}>{t.textbook}</button>
        <button type="button" aria-pressed={kind === "paper"} onClick={() => setKind("paper")}>{t.paper}</button>
      </div>
      <label className="compact-select">{t.subject}
        <select value={subject} onChange={(event) => setSubject(event.target.value)}>
          {!initialSubject && <option value="">{t.all}</option>}
          {subjects.map((item) => <option key={item.id} value={item.id}>{names.get(item.id)}</option>)}
        </select>
      </label>
    </div>
    {failed && <div className="library-status">
      <p role="alert">{t.failed}</p>
      <button className="secondary" type="button" onClick={() => {
        setFailed(false); setRequest((current) => current + 1);
      }}>{t.retry}</button>
    </div>}
    {!documents && !failed && <p className="library-status" role="status">{t.loading}</p>}
    {filtered?.length === 0 && <p className="library-status">{t.empty}</p>}
    {!!filtered?.length && <ul className="library-grid">
      {filtered.map((item) => {
        const name = names.get(item.subject_id);
        const title = item.kind === "paper" && name && item.year ? `${name} ${item.year}` : item.title;
        return <li key={item.id}>
          <button type="button" className="library-document" onClick={() =>
            onOpen({ document_id: item.id, book: title, pdf_page: 1, kind: item.kind })}>
            <span className={`publication-icon publication-${item.kind}`} aria-hidden="true">PDF</span>
            <span className="publication-label">
              <strong>{title}</strong>
              <small>{[name, item.language && t[item.language]].filter(Boolean).join(" · ")}</small>
            </span>
            <span className="publication-arrow" aria-hidden="true">↗</span>
          </button>
        </li>;
      })}
    </ul>}
  </section>;
}
