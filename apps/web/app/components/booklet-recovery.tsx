"use client";

import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { api, type Language } from "../lib/api";
import { examRequest, type EssayFeedback } from "../lib/exam";

type Score = { answer: string; feedback: EssayFeedback & { awarded: string; possible: string } };
type Comparison = {
  prompt: string; scheme_page: number; scanned_pages: number; rubric: { text: string; marks: string }[];
  original: Score | null; rewrite: Score | null;
};

const copy = {
  en: { title: "Recover marks", original: "Confirmed original answer", rewrite: "Your rewrite",
    guidance: "Enter exactly what you submitted for this question. Review any scan transcription before comparing.",
    extract: "Read scan", compare: "Compare answers", working: "Working…", scan: "Submitted scan",
    noRubric: "A complete marking rubric is required for a comparison. Use the scheme above for teacher review.",
    retry: "Try again", failed: "This operation couldn’t finish. Check the text and try again.",
    practice: "Practice comparison", from: "Original", to: "Rewrite", points: "Marking points", print: "Print for teacher review",
    confirm: "I checked that the transcription matches my original answer.", page: "Marking scheme page",
    scanFailed: "The scan preview couldn’t load. You can type the original answer instead." },
  si: { title: "ලකුණු නැවත ලබාගන්න", original: "තහවුරු කළ මුල් පිළිතුර", rewrite: "නැවත ලියූ පිළිතුර",
    guidance: "මෙම ප්‍රශ්නයට භාර දුන් පිළිතුර එලෙසම ඇතුළත් කරන්න. ස්කෑන් පිටුවෙන් ලබාගත් පෙළ පළමුව පරීක්ෂා කරන්න.",
    extract: "ස්කෑන් පිටුව කියවන්න", compare: "පිළිතුරු සසඳන්න", working: "සකසමින්…", scan: "භාර දුන් ස්කෑන් පිටුව",
    noRubric: "සැසඳීමට සම්පූර්ණ ලකුණු නිර්ණායක අවශ්‍යයි. ගුරු ඇගයීම සඳහා ඉහත ලකුණු පටිපාටිය බලන්න.",
    retry: "නැවත උත්සාහ කරන්න", failed: "මෙය සම්පූර්ණ කළ නොහැකි විය. පෙළ පරීක්ෂා කර නැවත උත්සාහ කරන්න.",
    practice: "පුහුණු සැසඳීම", from: "මුල් පිළිතුර", to: "නව පිළිතුර", points: "ලකුණු නිර්ණායක", print: "ගුරු ඇගයීම සඳහා මුද්‍රණය කරන්න",
    confirm: "පිටපත් කළ පෙළ මුල් පිළිතුරට ගැළපෙන බව මම තහවුරු කරමි.", page: "ලකුණු පටිපාටියේ පිටුව",
    scanFailed: "ස්කෑන් පිටුව පෙන්විය නොහැකි විය. ඔබට මුල් පිළිතුර ටයිප් කළ හැකිය." },
};

export function BookletRecovery({ session, number, language, model }: {
  session: number; number: number; language: Language; model?: string;
}) {
  const path = `/sessions/${session}/booklet/recovery/${number}`;
  const t = copy[language];
  const [data, setData] = useState<Comparison>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [page, setPage] = useState(1);
  const [photo, setPhoto] = useState("");
  const [photoFailed, setPhotoFailed] = useState(false);
  const [transcript, setTranscript] = useState("");
  const [answer, setAnswer] = useState("");
  const [confirmed, setConfirmed] = useState(false);
  const [open, setOpen] = useState(false);
  const printout = useRef<HTMLElement>(null);

  useEffect(() => {
    if (!open || !data?.scanned_pages) return;
    const controller = new AbortController();
    let url = "";
    void api(`${path}/scan/${page}`, { signal: controller.signal }).then(async response => {
      if (!response.ok) throw new Error();
      const image = await response.blob();
      if (controller.signal.aborted) return;
      url = URL.createObjectURL(image);
      setPhoto(url);
    }).catch(() => { if (!controller.signal.aborted) setPhotoFailed(true); });
    return () => { controller.abort(); if (url) URL.revokeObjectURL(url); };
  }, [data?.scanned_pages, open, page, path]);

  async function run(mode: "load" | "scan" | "compare") {
    if (busy || (mode === "compare" && !confirmed)) return;
    setBusy(true);
    setError("");
    try {
      if (mode === "load") {
        const response = await api(path);
        if (response.status === 409) { setError(t.noRubric); return; }
        if (!response.ok) throw new Error();
        const value: Comparison = await response.json();
        setData(value);
        setTranscript(value.original?.answer ?? "");
        setConfirmed(Boolean(value.original));
        setAnswer(value.rewrite?.answer ?? "");
      } else if (mode === "scan") {
        const { text } = await examRequest<{ text: string }>(`${path}/scan/${page}`, "POST");
        setTranscript(text);
        setConfirmed(false);
      } else {
        setData(await examRequest<Comparison>(path, "POST", { transcript, answer, model }));
      }
    } catch { setError(t.failed); }
    finally { setBusy(false); }
  }

  const original = data?.original;
  const rewrite = data?.rewrite;
  const score = original && rewrite && <>
    <h4>{t.practice} · {t.from} {Number(original.feedback.awarded)} → {t.to} {Number(rewrite.feedback.awarded)} / {Number(rewrite.feedback.possible)}</h4>
    <ul>{rewrite.feedback.points.map((point, index) => <li key={point.position} dir="auto">
      <p>{point.text}</p><small>{Number(original.feedback.points[index]?.awarded ?? 0)} → {Number(point.awarded)} / {Number(point.possible)}</small>
      {point.evidence && <blockquote>{point.evidence}</blockquote>}
    </li>)}</ul>
  </>;

  function print() {
    const sheet = printout.current;
    if (!sheet) return;
    sheet.setAttribute("data-active", "");
    try { window.print(); }
    finally { sheet.removeAttribute("data-active"); }
  }

  return <details className="recovery-panel" onToggle={event => {
    const expanded = event.currentTarget.open;
    setOpen(expanded);
    if (!expanded) { setPhoto(""); setPhotoFailed(false); }
    if (expanded && !data) void run("load");
  }}>
    <summary>{t.title}</summary>
    {busy && <p role="status">{t.working}</p>}
    {error && <p role="alert" className="error">{error}</p>}
    {!data && error === t.failed && <button type="button" className="secondary" onClick={() => void run("load")}>{t.retry}</button>}
    {data && <>
      <p dir="auto">{data.prompt}</p><p className="muted">{t.guidance}</p>
      {!!data.scanned_pages && <div className="recovery-scan-area">
        <div className="recovery-scan-tools">
          <label>{t.scan} <select value={page} disabled={busy} onChange={event => {
            setPhoto(""); setPhotoFailed(false); setPage(Number(event.target.value));
          }}>
            {Array.from({ length: data.scanned_pages }, (_, i) => <option key={i} value={i + 1}>{i + 1}</option>)}
          </select></label>
          <button type="button" className="secondary" disabled={busy} onClick={() => void run("scan")}>{t.extract}</button>
        </div>
        {photoFailed && <p role="status">{t.scanFailed}</p>}
        {/* The scan comes from an authenticated Blob URL. */}
        {/* eslint-disable-next-line @next/next/no-img-element */}
        {photo && <img src={photo} alt={t.scan} className="recovery-scan" />}
      </div>}
      <form className="recovery-form" onSubmit={event => { event.preventDefault(); void run("compare"); }}>
        <div className="recovery-answer-fields">
          <label>{t.original}<textarea dir="auto" rows={5} required disabled={busy} maxLength={8000} value={transcript} onChange={event => {
            setTranscript(event.target.value); setConfirmed(false);
          }} /></label>
          <label>{t.rewrite}<textarea dir="auto" rows={5} required disabled={busy} maxLength={8000} value={answer} onChange={event => setAnswer(event.target.value)} /></label>
        </div>
        <label className="recovery-confirm"><input type="checkbox" checked={confirmed} disabled={busy} onChange={event => setConfirmed(event.target.checked)} /> {t.confirm}</label>
        <button className="primary" disabled={busy || !confirmed || !transcript.trim() || !answer.trim()}>{t.compare}</button>
      </form>
      {original && rewrite && <section className="recovery-criteria" aria-live="polite">
        {score}
        <button type="button" className="secondary" onClick={print}>{t.print}</button>
        {createPortal(<section className="recovery-print" ref={printout} lang={language}>
          <h2>{t.title} · {number}</h2><p dir="auto">{data.prompt}</p><p>{t.page} {data.scheme_page}</p>
          <h3>{t.original}</h3><p dir="auto">{original.answer}</p>
          <h3>{t.rewrite}</h3><p dir="auto">{rewrite.answer}</p>
          {score}
        </section>, document.body)}
      </section>}
      {!data.rewrite && <details className="recovery-criteria"><summary>{t.points}</summary><ul>
        {data.rubric.map((point, index) => <li key={index} dir="auto">{point.text} · {point.marks}</li>)}
      </ul></details>}
    </>}
  </details>;
}
