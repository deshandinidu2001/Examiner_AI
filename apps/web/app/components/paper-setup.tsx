"use client";

import { useEffect, useState, type FormEvent } from "react";
import type { Language, Subject } from "../lib/api";
import { examRequest, timerLabel, type ExamMode, type Paper, type TimerRule, type Topic } from "../lib/exam";
import type { ExamCopy } from "./exam-copy";

export function PaperSetup({ language, subjects, papers, copy: t, disabled, onStart }: {
  language: Language;
  subjects: Subject[];
  papers: Paper[];
  copy: ExamCopy;
  disabled: boolean;
  onStart: (setup: object) => Promise<void>;
}) {
  const [mode, setMode] = useState<ExamMode>("mcq");
  const [source, setSource] = useState<"paper" | "mixed" | "topic">("paper");
  const [subject, setSubject] = useState<number>();
  const [paper, setPaper] = useState<number>();
  const [topic, setTopic] = useState<number>();
  const [topics, setTopics] = useState<Topic[]>([]);
  const [timer, setTimer] = useState<"total_only" | "per_question">("total_only");
  const [rule, setRule] = useState<TimerRule>();
  const [count, setCount] = useState("");
  const [total, setTotal] = useState("");
  const [per, setPer] = useState("");
  const subjectId = subject || subjects[0]?.id;
  const pairedEssay = (item: Paper) => papers.find((candidate) => candidate.document_id === item.document_id && candidate.type === "essay");
  const matches = papers.filter((item) => item.subject_id === subjectId
    && item.type === (mode === "essay" ? "essay" : "mcq")
    && (mode !== "full" || pairedEssay(item)));
  const selected = matches.find((item) => item.id === paper) || matches[0];
  const chosenTopic = topics.find((item) => item.id === topic);
  const linked = mode === "full" && selected ? pairedEssay(selected) : undefined;
  const availableCount = source === "paper" && selected ? selected.available_questions + (linked?.available_questions ?? 0) : 10;
  const numberOfQuestions = Number(count) || availableCount;
  const totalSeconds = Number(total) || (source === "paper" && selected ? (selected.duration_minutes + (linked?.duration_minutes ?? 0)) * 60 : numberOfQuestions * (mode === "mcq" ? 60 : 180));
  const expiry = rule || (mode === "mcq" ? "lock_and_advance" : "warn_only");
  const minimum = mode === "mcq" ? 15 : 120;
  const perQuestion = Number(per) || Math.floor(totalSeconds / numberOfQuestions);
  const invalidTimer = timer === "per_question"
    && (perQuestion < minimum || perQuestion * numberOfQuestions > totalSeconds);

  useEffect(() => {
    if (!subjectId || source !== "topic") return;
    let active = true;
    examRequest<Topic[]>(`/exam/topics?subject_id=${subjectId}`)
      .then((rows) => { if (active) setTopics(rows); })
      .catch(() => { if (active) setTopics([]); });
    return () => { active = false; };
  }, [source, subjectId]);

  function start(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void onStart({
      mode,
      source,
      paper_id: source === "paper" ? selected?.id : null,
      subject_id: subjectId,
      topic_id: source === "topic" ? chosenTopic?.id : null,
      question_count: count ? Number(count) : source === "paper" ? null : numberOfQuestions,
      timer_mode: timer,
      total_seconds: total ? Number(total) : null,
      per_question_seconds: timer === "per_question" && per ? Number(per) : null,
      on_expiry: timer === "per_question" ? expiry : null,
    });
  }

  return (
    <section className="panel exam-setup">
      <h2>{t.title}</h2>
      <form className="stack" onSubmit={start}>
        <div className="exam-fields">
          <label>{t.mode}
            <select value={mode} onChange={(event) => {
              setMode(event.target.value as ExamMode);
              setRule(undefined);
              setCount("");
            }}>
              <option value="mcq">{t.mcq}</option><option value="essay">{t.essay}</option><option value="full">{t.full}</option>
            </select>
          </label>
          <label>{t.subject}
            <select value={subjectId ?? ""} onChange={(event) => {
              setSubject(Number(event.target.value)); setTopic(undefined); setTopics([]); setCount("");
            }}>
              {subjects.map((item) => <option key={item.id} value={item.id}>{language === "si" ? item.name_si : item.name_en}</option>)}
            </select>
          </label>
          <label>{t.source}
            <select value={source} onChange={(event) => {
              setSource(event.target.value as typeof source); setCount("");
            }}>
              <option value="paper">{t.paper}</option><option value="mixed">{t.mixed}</option><option value="topic">{t.topic}</option>
            </select>
          </label>
          {source === "paper" && <label>{t.year}
            <select value={selected?.id ?? ""} onChange={(event) => { setPaper(Number(event.target.value)); setCount(""); }}>
              {!matches.length && <option value="">{t.noPapers}</option>}
              {matches.map((item) => <option key={item.id} value={item.id}>
                {item.year}{item.status === "partial" ? ` (${t.partial})` : ""}
              </option>)}
            </select>
          </label>}
          {source === "topic" && <label>{t.chooseTopic}
            <select value={topic ?? ""} onChange={(event) => setTopic(Number(event.target.value))} required>
              <option value="">{t.chooseTopic}</option>
              {topics.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
            </select>
          </label>}
          <label>{t.count}
            <input type="number" min={mode === "full" ? 2 : 1} max={source === "paper" ? availableCount : 100}
              value={count} onChange={(event) => setCount(event.target.value)} placeholder={String(availableCount)} />
          </label>
          <label>{t.total}
            <input type="number" min={mode === "mcq" ? 15 : 120} max={86400} value={total}
              onChange={(event) => setTotal(event.target.value)} placeholder={String(totalSeconds)} />
          </label>
        </div>
        <fieldset className="timer-choice">
          <legend>{t.timerMode}</legend>
          <label><input type="radio" name="exam-timer" value="total_only" checked={timer === "total_only"} onChange={() => setTimer("total_only")} /> {t.totalOnly}</label>
          <label><input type="radio" name="exam-timer" value="per_question" checked={timer === "per_question"} onChange={() => setTimer("per_question")} /> {t.both}</label>
        </fieldset>
        {timer === "per_question" && <div className="exam-fields">
          <label>{t.perSeconds}
            <input type="number" min={mode === "mcq" ? 15 : 120} max={86400}
              value={per} onChange={(event) => setPer(event.target.value)} placeholder={t.auto} />
          </label>
          <label>{t.expireRule}
            <select value={expiry} onChange={(event) => setRule(event.target.value as TimerRule)}>
              <option value="lock_and_advance">{t.lock}</option><option value="warn_only">{t.warn}</option>
            </select>
          </label>
        </div>}
        <p className="exam-summary">{numberOfQuestions} {t.count.toLocaleLowerCase()} · {timerLabel(totalSeconds)} · {timer === "total_only" ? t.totalOnly : t.both}</p>
        {invalidTimer && <p className="error" role="status">{t.invalidTimer}</p>}
        <button className="primary" disabled={disabled || invalidTimer || !subjectId || (source === "paper" && !selected) || (source === "topic" && !chosenTopic)} type="submit">
          {t.start}
        </button>
      </form>
    </section>
  );
}
