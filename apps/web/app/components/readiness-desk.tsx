"use client";

import { ArrowRight, BookOpenCheck, CalendarDays, Compass } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { api, type Language, type Subject } from "../lib/api";
import { examRequest } from "../lib/exam";
import { Sketch } from "./choice";

type ReadinessResult = {
  correct: number;
  total: number;
  topics: { grade: number; chapter: string; title: string; correct: number; total: number }[];
  week: { day: number; kind: "lesson" | "practice"; title: string | null; href: string }[];
};
type Diagnostic = {
  language: Language;
  version: number;
  items: { stem: string; choices: string[] }[];
  result: ReadinessResult | null;
};

const copy = {
  en: {
    title: "O/L Readiness Check", pick: "Choose a subject", intro: "Six questions to help you plan what to study first.",
    loading: "Loading readiness check…", unavailable: "Couldn’t load the readiness check.", retry: "Try again",
    noSubjects: "Readiness checks will appear here when they’re available.", switch: "Choose another subject",
    start: "Start check", retake: "Take the check again", question: "Question", of: "of",
    back: "Previous", next: "Next question", finish: "See my results", saving: "Checking your answers…",
    failed: "Couldn’t save your answers. Try again.", score: "Questions correct",
    sampled: "Based on the topics in this check.", week: "Your first study week", day: "Day", grade: "Grade",
    practice: "Practise a past paper", read: "Read the lesson", plan: "Open My Study Plan",
  },
  si: {
    title: "සාමාන්‍ය පෙළ සූදානම", pick: "විෂයක් තෝරන්න", intro: "මුලින් ඉගෙන ගත යුතු දේ තීරණය කිරීමට ප්‍රශ්න හයක්.",
    loading: "ප්‍රශ්න ලබාගනිමින්…", unavailable: "සූදානම් පරීක්ෂාව ලබාගත නොහැකි විය.", retry: "නැවත උත්සාහ කරන්න",
    noSubjects: "පරීක්ෂා සූදානම් වූ විට මෙහි පෙන්වයි.", switch: "වෙනත් විෂයක් තෝරන්න",
    start: "පරීක්ෂාව අරඹන්න", retake: "නැවත පරීක්ෂාව කරන්න", question: "ප්‍රශ්නය", of: "/",
    back: "පෙර ප්‍රශ්නය", next: "ඊළඟ ප්‍රශ්නය", finish: "ප්‍රතිඵල බලන්න", saving: "පිළිතුරු පරීක්ෂා කරමින්…",
    failed: "පිළිතුරු සුරැකීමට නොහැකි විය. නැවත උත්සාහ කරන්න.", score: "නිවැරදි පිළිතුරු",
    sampled: "මෙම පරීක්ෂාවේ මාතෘකා අනුව ලබා දී ඇත.", week: "ඔබේ පළමු අධ්‍යයන සතිය", day: "දිනය", grade: "ශ්‍රේණිය",
    practice: "පසුගිය ප්‍රශ්න පත්‍රයක් කරන්න", read: "පාඩම කියවන්න", plan: "මගේ අධ්‍යයන සැලැස්ම අරින්න",
  },
};

export function ReadinessDesk({ subjects, language }: { subjects: Subject[]; language: Language }) {
  const [available, setAvailable] = useState<number[]>();
  const [selected, setSelected] = useState<number>();
  const [error, setError] = useState(false);
  const [retry, setRetry] = useState(0);
  const t = copy[language];
  const subject = subjects.find(item => item.id === selected);
  useEffect(() => {
    const controller = new AbortController();
    api("/readiness", { signal: controller.signal }).then(async response => {
      if (!response.ok) throw Error();
      const ids: number[] = await response.json();
      if (!controller.signal.aborted) setAvailable(ids);
    }).catch(() => { if (!controller.signal.aborted) setError(true); });
    return () => controller.abort();
  }, [retry]);
  return <section className="learning-page readiness-desk">
    <header className="readiness-hero">
      <div><h1 className="page-title">{t.title}</h1>{!subject && <p>{t.intro}</p>}</div>
      <Sketch art={9}/>
    </header>
    {subject ? <SubjectCheck key={subject.id} subject={subject} language={language} close={() => setSelected(undefined)}/>
      : error ? <div className="catalogue-message" role="alert"><p>{t.unavailable}</p>
        <button className="secondary" onClick={() => { setError(false); setRetry(value => value + 1); }}>{t.retry}</button>
      </div> : available ? <section aria-labelledby="readiness-subjects">
        <h2 id="readiness-subjects">{t.pick}</h2>
        <div className="readiness-subjects">
          {subjects.filter(item => available.includes(item.id)).map(item =>
            <button type="button" className="secondary" key={item.id} onClick={() => setSelected(item.id)}>
              <Compass size={20} aria-hidden="true" /><span>{language === "si" ? item.name_si : item.name_en}</span>
              <ArrowRight size={18} aria-hidden="true" />
            </button>)}
        </div>
        {!available.length && <p>{t.noSubjects}</p>}
      </section> : <p role="status">{t.loading}</p>}
  </section>;
}

function SubjectCheck({ subject, language, close }: { subject: Subject; language: Language; close: () => void }) {
  const [diagnostic, setDiagnostic] = useState<Diagnostic>();
  const [retry, setRetry] = useState(0);
  const [failed, setFailed] = useState(false);
  const [mode, setMode] = useState<"intro" | "quiz">("intro");
  const [position, setPosition] = useState(0);
  const [answers, setAnswers] = useState<Record<number, number>>({});
  const [saving, setSaving] = useState(false);
  const [submitError, setSubmitError] = useState(false);
  const firstChoice = useRef<HTMLInputElement>(null);
  const t = copy[language];
  const path = "/readiness/" + subject.id;
  useEffect(() => {
    const controller = new AbortController();
    api(path, { signal: controller.signal }).then(async response => {
      if (!response.ok) throw Error();
      const check: Diagnostic = await response.json();
      if (!controller.signal.aborted) setDiagnostic(check);
    }).catch(() => { if (!controller.signal.aborted) setFailed(true); });
    return () => controller.abort();
  }, [path, retry]);

  useEffect(() => {
    if (mode === "quiz") firstChoice.current?.focus({ preventScroll: true });
  }, [mode, position]);

  function start() {
    setAnswers({});
    setPosition(0);
    setSubmitError(false);
    setMode("quiz");
  }
  async function save() {
    if (!diagnostic || saving || diagnostic.items.some((_, index) => answers[index] === undefined)) return;
    setSaving(true);
    setSubmitError(false);
    try {
      const result = await examRequest<ReadinessResult>(path, "POST", {
        version: diagnostic.version, answers: diagnostic.items.map((_, index) => answers[index]),
      });
      setDiagnostic({ ...diagnostic, result });
      setMode("intro");
    } catch {
      setSubmitError(true);
    } finally {
      setSaving(false);
    }
  }

  const item = diagnostic?.items[position];
  const last = position === (diagnostic?.items.length ?? 0) - 1;
  return <>
    <div className="readiness-context">
      <h2>{language === "si" ? subject.name_si : subject.name_en}</h2>
      <button type="button" className="secondary" onClick={close} disabled={saving}>{t.switch}</button>
    </div>
    {failed ? <div className="catalogue-message" role="alert"><p>{t.unavailable}</p>
      <button className="secondary" onClick={() => { setFailed(false); setRetry(value => value + 1); }}>{t.retry}</button>
    </div> : !diagnostic ? <p role="status">{t.loading}</p> : mode === "quiz" && item ? <section className="readiness-quiz">
      <div className="readiness-position">
        <span role="status">{t.question} {position + 1} {t.of} {diagnostic.items.length}</span>
        <progress max={diagnostic.items.length} value={Object.keys(answers).length}
          aria-label={t.question}/>
      </div>
      <fieldset key={position} lang={diagnostic.language} disabled={saving}>
        <legend>{item.stem}</legend>
        {item.choices.map((choice, index) => <label key={choice} className="readiness-choice">
          <input ref={index === 0 ? firstChoice : undefined} type="radio" name="readiness-answer" checked={answers[position] === index}
            onChange={() => setAnswers(old => ({ ...old, [position]: index }))} />{choice}
        </label>)}
      </fieldset>
      <div className="readiness-actions">
        <button className="secondary" type="button" disabled={saving || position === 0}
          onClick={() => setPosition(value => value - 1)}>{t.back}</button>
        <button className="primary" type="button" disabled={saving || answers[position] === undefined}
          onClick={() => last ? void save() : setPosition(value => value + 1)}>
          {saving ? t.saving : last ? t.finish : t.next}<ArrowRight size={16} aria-hidden="true"/>
        </button>
      </div>
      {submitError && <p role="alert" className="error">{t.failed}</p>}
    </section> : diagnostic.result ? <ReadinessReport result={diagnostic.result} language={language}
      contentLanguage={diagnostic.language} start={start}/> : <section className="readiness-quiz">
      <p>{t.intro}</p><button type="button" className="primary" onClick={start}>{t.start}</button>
    </section>}
  </>;
}

function ReadinessReport({ result, language, contentLanguage, start }: {
  result: ReadinessResult; language: Language; contentLanguage: Language; start: () => void;
}) {
  const t = copy[language];
  return <div className="readiness-report">
    <section className="readiness-score">
      <h3>{t.score}</h3>
      <strong>{result.correct} / {result.total}</strong>
      <p>{t.sampled}</p>
      <ul>{result.topics.map(topic => <li key={`${topic.grade}-${topic.chapter}`}>
        <span><span lang={contentLanguage}>{topic.title}</span><small>{t.grade} {topic.grade}</small></span>
        <strong>{topic.correct} / {topic.total}</strong>
      </li>)}</ul>
      <button className="secondary" type="button" onClick={start}>{t.retake}</button>
    </section>
    <section className="readiness-week">
      <h3><CalendarDays size={20} aria-hidden="true"/>{t.week}</h3>
      <ol>{result.week.map(step => <li key={step.day}>
        <span>{t.day} {step.day}</span>
        <Link href={step.href}><span lang={step.title ? contentLanguage : language}>
          {step.title ?? t.practice}</span><ArrowRight size={16} aria-hidden="true" /></Link>
        {step.kind === "lesson" && <small>{t.read}</small>}
      </li>)}</ol>
      <Link className="primary" href="/study-plan"><BookOpenCheck size={17} aria-hidden="true"/>{t.plan}</Link>
    </section>
  </div>;
}
