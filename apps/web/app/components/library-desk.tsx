"use client";
import {LessonInsights} from "./lesson-insights";

import { Sketch } from "./choice";
import { useEffect, useState } from "react";
import { api, type Language, type Subject } from "../lib/api";
import type { TextbookReference } from "../lib/exam";

type Kind = "textbook" | "paper" | "scheme";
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
  const si=language==="si";
  const [year,setYear]=useState("");
  const [medium,setMedium]=useState("");
  const [schemes,setSchemes]=useState<{session:number;year:number;start:number}[]>([]);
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
    if(subject)api("/exam/schemes?subject_id="+subject,{signal:controller.signal})
      .then(async res=>{if(!res.ok)throw new Error();const list=await res.json();if(!controller.signal.aborted)setSchemes(list)})
      .catch(()=>{if(!controller.signal.aborted)setFailed(true)});
    api("/library", { signal: controller.signal })
      .then(async (response) => {
        if (!response.ok) throw new Error();
        const entries = await response.json() as Publication[];
        if (!controller.signal.aborted) setDocuments(entries);
      })
      .catch(() => { if (!controller.signal.aborted) setFailed(true); });
    return () => controller.abort();
  }, [request,subject]);

  const filtered = documents?.filter((item) =>
    (!medium||item.language===medium) && (kind!=="paper"||!year||item.year===+year) && item.kind === kind && (!subject || item.subject_id === Number(subject)));

  return <section className="library">
    <h2 className="page-title">{t.title}</h2>
    <LessonInsights si={si} key={subject} library subject={subjects.find(s=>s.id===Number(subject))}/>
    <div className="library-filters">
      <div className="segments" role="group" aria-label={t.filters}>
        <button type="button" aria-pressed={kind === "textbook"} onClick={() => setKind("textbook")}>{t.textbook}</button>
        <button type="button" aria-pressed={kind === "paper"} onClick={() => setKind("paper")}>{t.paper}</button>
        <button aria-pressed={kind==="scheme"} onClick={()=>setKind("scheme")}>{si?"ලකුණු යෝජනා":"Marking schemes"}</button>
      </div>
      <div className="library-selects">
        {kind==="paper" && <select className="secondary" aria-label={si?"වර්ෂය":"Year"} value={year} onChange={e=>setYear(e.target.value)}>
          <option value="">{si?"සියලු වර්ෂ":"All years"}</option>
          {[...new Set(documents?.filter(d=>d.kind==="paper"&&(!subject||d.subject_id===Number(subject))).map(d=>d.year))].filter((y): y is number => y !== null).sort((a,b)=>b-a).map(y=><option key={y}>{y}</option>)}
        </select>}
        {kind!=="scheme" && <select className="secondary" value={medium} onChange={e=>setMedium(e.target.value)} aria-label={si?"භාෂාව":"Language"}>
          <option value="">{si?"සියලු භාෂා":"All languages"}</option>
          <option value="si">{t.si}</option><option value="en">{t.en}</option><option value="mixed">{t.mixed}</option>
        </select>}
        <label className="compact-select">{t.subject}
          <select value={subject} onChange={(event) => setSubject(event.target.value)}>
            {!initialSubject && <option value="">{t.all}</option>}
            {subjects.map((item) => <option key={item.id} value={item.id}>{names.get(item.id)}</option>)}
          </select>
        </label>
      </div>
    </div>
    {failed && <div className="library-status">
      <p role="alert">{t.failed}</p>
      <button className="secondary" type="button" onClick={() => {
        setFailed(false); setRequest((current) => current + 1);
      }}>{t.retry}</button>
    </div>}
    {!documents && !failed && <p className="library-status" role="status">{t.loading}</p>}
    {kind==="scheme" && <div className="library-grid">
      {!schemes.length && <p>{si?"රචනා පත්‍රය භාර දුන් පසු ලකුණු යෝජනා බලන්න.":"Schemes unlock after you submit a matching booklet and finish active attempts."}</p>}
      {schemes.map(s=><button className="library-document" key={s.session} onClick={()=>onOpen({bookletSession:s.session,document_id:0,pdf_page:s.start,book:String(s.year),kind:"paper"})}>
        <Sketch art={11}/><strong>{s.year} · {si?"ලකුණු යෝජනාව":"Marking scheme"}</strong></button>)}
    </div>}
    {kind!=="scheme" && filtered?.length === 0 && <p className="library-status">{t.empty}</p>}
    {!!filtered?.length && <ul className="library-grid">
      {filtered.map((item) => {
        const name = names.get(item.subject_id);
        const title = item.kind === "paper" && name && item.year ? `${name} ${item.year}` : item.title;
        return <li key={item.id}>
          <button type="button" className="library-document" onClick={() =>
            onOpen({ document_id: item.id, book: title, pdf_page: 1, kind: item.kind==="paper"?"paper":"textbook" })}>
            <Sketch art={item.kind==="paper"?7:item.title.includes("11")?13:12}/>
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
