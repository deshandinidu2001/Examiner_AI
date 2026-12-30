"use client";

import { RotateCcw } from "lucide-react";
import { useState } from "react";
import type { Language } from "../lib/api";
import { examRequest, type EssayFeedback } from "../lib/exam";

type Score = { answer: string; feedback: EssayFeedback & { awarded: string; possible: string } };
type Recovery = { question: string; original: Score; rewrite: Score | null };

const copy = {
  en: {
    title: "Mark Recovery", original: "Original answer", rewrite: "Saved rewrite",
    write: "Your rewrite", blank: "No answer was submitted.", grade: "Check rewrite",
    grading: "Checking your rewrite…", loading: "Loading marking points…", retry: "Try again",
    unavailable: "Couldn’t load the marking points.", failed: "Couldn’t mark your rewrite. Try again.",
    missed: "Marking points to work on", hint: "Include the missing ideas and explain how they answer the question.",
    recovered: "Recovered marks", point: "Marking point", change: "Change in marks",
    before: "Before", after: "After", evidence: "Evidence",
  },
  si: {
    title: "ලකුණු නැවත ලබාගන්න", original: "මුල් පිළිතුර", rewrite: "සුරැකි නව පිළිතුර",
    write: "නව පිළිතුර ලියන්න", blank: "පිළිතුරක් භාර දී නැත.", grade: "නව පිළිතුර පරීක්ෂා කරන්න",
    grading: "නව පිළිතුර පරීක්ෂා කරමින්…", loading: "ලකුණු නිර්ණායක ලබාගනිමින්…",
    retry: "නැවත උත්සාහ කරන්න", unavailable: "ලකුණු නිර්ණායක ලබාගත නොහැකි විය.",
    failed: "නව පිළිතුර ඇගයීමට නොහැකි විය. නැවත උත්සාහ කරන්න.",
    missed: "තව දියුණු කළ යුතු කරුණු", hint: "මඟ හැරුණු කරුණු ඇතුළත් කර ඒවා ප්‍රශ්නයට අදාළ වන අයුරු පැහැදිලි කරන්න.",
    recovered: "නැවත ලැබූ ලකුණු", point: "ලකුණු නිර්ණායකය", change: "ලකුණු වෙනස",
    before: "කලින්", after: "පසුව", evidence: "පිළිතුරෙන් උපුටා ගැනීම",
  },
};

export function MarkRecovery({ session, question, language, model }: {
  session: number; question: number; language: Language; model?: string;
}) {
  const [data, setData] = useState<Recovery>();
  const [loading, setLoading] = useState(false);
  const [checking, setChecking] = useState(false);
  const [failed, setFailed] = useState(false);
  const [answer, setAnswer] = useState("");
  const t = copy[language];
  const path = `/sessions/${session}/recovery/${question}`;

  async function load() {
    if (data || loading) return;
    setLoading(true);
    setFailed(false);
    try {
      const item = await examRequest<Recovery>(path);
      setData(item);
      setAnswer(item.rewrite?.answer ?? "");
    } catch {
      setFailed(true);
    } finally {
      setLoading(false);
    }
  }

  async function check() {
    if (checking || !answer.trim()) return;
    setChecking(true);
    setFailed(false);
    try {
      setData(await examRequest<Recovery>(path, "POST", { answer, model }));
    } catch {
      setFailed(true);
    } finally {
      setChecking(false);
    }
  }

  const before = data?.original;
  const after = data?.rewrite;
  const difference = before && after
    ? Math.round((Number(after.feedback.awarded) - Number(before.feedback.awarded)) * 100) / 100 : 0;
  const scoreLabel = (score: Score) => `${Number(score.feedback.awarded)} / ${Number(score.feedback.possible)}`;

  return <details className="recovery-panel" onToggle={event => {
    if (event.currentTarget.open) void load();
  }}>
    <summary><RotateCcw size={17} aria-hidden="true" />{t.title}</summary>
    {loading && <p role="status">{t.loading}</p>}
    {failed && !data && <div role="alert"><p>{t.unavailable}</p>
      <button type="button" className="secondary" onClick={() => void load()}>{t.retry}</button>
    </div>}
    {data && before && <>
      <p className="recovery-question" dir="auto">{data.question}</p>
      <div className="recovery-comparison">
        <section><h4>{t.original} <strong>{scoreLabel(before)}</strong></h4>
          <p dir="auto">{before.answer || t.blank}</p>
        </section>
        {after && <section><h4>{t.rewrite} <strong>{scoreLabel(after)}</strong></h4>
          <p dir="auto">{after.answer}</p>
        </section>}
      </div>
      {after && <p role="status" className="recovery-delta">
        {difference > 0 ? t.recovered : t.change} {difference > 0 ? "+" : ""}{difference}
      </p>}
      <div className="recovery-criteria">
        <h4>{after ? t.point : t.missed}</h4>
        <ul>{before.feedback.points.filter(point => after || Number(point.awarded) < Number(point.possible)).map(point => {
          const revision = after?.feedback.points.find(item => item.position === point.position);
          return <li key={point.position}>
            <p dir="auto">{point.text}</p>
            {revision && <small>{t.before} {Number(point.awarded)} / {Number(point.possible)}
              {" · "}{t.after} {Number(revision.awarded)} / {Number(revision.possible)}</small>}
            {revision?.evidence && <blockquote dir="auto"><span>{t.evidence}</span> {revision.evidence}</blockquote>}
          </li>;
        })}</ul>
        <p>{t.hint}</p>
      </div>
      <form className="recovery-form" onSubmit={event => { event.preventDefault(); void check(); }}>
        <label>{t.write}<textarea dir="auto" rows={5} maxLength={8000} required value={answer}
          onChange={event => setAnswer(event.target.value)} disabled={checking}/></label>
        <button className="primary" disabled={checking || !answer.trim()}>{checking ? t.grading : t.grade}</button>
        {failed && <p className="error" role="alert">{t.failed}</p>}
      </form>
    </>}
  </details>;
}
