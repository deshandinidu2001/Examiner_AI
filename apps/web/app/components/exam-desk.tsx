"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import type { Language, Subject } from "../lib/api";
import { examRequest, timerLabel, type ExamResult, type ExamView, type Paper, type QuizItem } from "../lib/exam";
import { examCopy, type ExamCopy } from "./exam-copy";
import { PaperSetup } from "./paper-setup";

type Snapshot = { exam: ExamView; received: number };

function timeAt(snapshot: Snapshot): number {
  return Date.parse(snapshot.exam.server_now) + performance.now() - snapshot.received;
}

function remaining(deadline: string | null, now: number): number | null {
  return deadline ? Math.max(0, Math.ceil((Date.parse(deadline) - now) / 1000)) : null;
}

function TimerBox({ title, seconds }: { title: string; seconds: number }) {
  return (
    <div className={`exam-clock${seconds <= 10 ? " exam-clock-urgent" : ""}`} aria-label={title}>
      <span>{title}</span><strong>{timerLabel(seconds)}</strong>
    </div>
  );
}

function Results({ result, copy: t, reset }: { result: ExamResult; copy: ExamCopy; reset: () => void }) {
  return (
    <section className="panel">
      <h2>{t.result}</h2>
      <div className="exam-score">{Number(result.earned_marks)} / {Number(result.possible_marks)} {t.points}</div>
      {result.pending && <p className="muted">{t.pending}</p>}
      <div className="exam-table-wrap">
        <table className="exam-table">
          <thead><tr><th>{t.goto}</th><th>{t.earned}</th><th>{t.duration}</th></tr></thead>
          <tbody>{result.questions.map((question) => (
            <tr key={question.position}>
              <th scope="row">{question.position}</th>
              <td>{question.awarded === null ? "—" : Number(question.awarded)} / {Number(question.possible)}</td>
              <td>{timerLabel(question.time_spent)}</td>
            </tr>
          ))}</tbody>
        </table>
      </div>
      {!!result.topics.length && <section className="exam-topics">
        <h3>{t.confidence}</h3>
        <ul>{result.topics.map((topic) => <li key={topic.topic_id}>
          {topic.topic_id} · {Number(topic.awarded)} / {Number(topic.possible)}
        </li>)}</ul>
      </section>}
      <button className="primary" type="button" onClick={reset}>{t.again}</button>
    </section>
  );
}

export function ExamDesk({ accountId, language, subjects }: {
  accountId: number;
  language: Language;
  subjects: Subject[];
}) {
  const t = examCopy[language];
  const storageKey = `examiner.session.${accountId}`;
  const [papers, setPapers] = useState<Paper[]>([]);
  const [snapshot, setSnapshot] = useState<Snapshot>();
  const [result, setResult] = useState<ExamResult>();
  const [now, setNow] = useState(0);
  const [texts, setTexts] = useState<Record<number, string>>({});
  const [choice, setChoice] = useState<{ questionId: number; optionId: number }>();
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState<"saving" | "saved" | "error">();
  const [error, setError] = useState(false);
  const pending = useRef<Record<number, string>>({});
  const mutating = useRef(false);
  const lastPoll = useRef(0);
  const exam = snapshot?.exam;
  const current = exam?.questions.find((question) => question.position === exam.current_position);

  const adopt = useCallback(async (record: ExamView) => {
    const received = performance.now();
    setSnapshot({ exam: record, received });
    setNow(Date.parse(record.server_now));
    if (record.status !== "active") {
      setResult(await examRequest<ExamResult>(`/sessions/${record.id}/result`));
    }
  }, []);

  useEffect(() => {
    let active = true;
    examRequest<Paper[]>("/exam/papers")
      .then((items) => { if (active) setPapers(items); })
      .catch(() => { if (active) setError(true); });
    const savedId = localStorage.getItem(storageKey);
    if (savedId) {
      examRequest<ExamView>(`/sessions/${savedId}`)
        .then(async (record) => { if (active) await adopt(record); })
        .catch(() => { if (active) setError(true); });
    }
    return () => { active = false; };
  }, [adopt, storageKey]);

  const saveDraft = useCallback(async (examId: number, question: QuizItem) => {
    const draft = pending.current[question.id];
    if (draft === undefined) return;
    if (draft === question.answer_text) {
      delete pending.current[question.id];
      return;
    }
    const view = await examRequest<ExamView>(
      `/sessions/${examId}/answers/${question.id}`, "PUT", { answer_text: draft },
    );
    if (pending.current[question.id] === draft) delete pending.current[question.id];
    await adopt(view);
  }, [adopt]);

  useEffect(() => {
    if (!exam || exam.status !== "active" || !current || current.type === "mcq") return;
    const timer = window.setInterval(() => {
      if (mutating.current || pending.current[current.id] === undefined) return;
      mutating.current = true;
      setStatus("saving");
      saveDraft(exam.id, current)
        .then(() => setStatus("saved"))
        .catch(() => setStatus("error"))
        .finally(() => { mutating.current = false; });
    }, 12000);
    return () => clearInterval(timer);
  }, [current, exam, saveDraft]);

  useEffect(() => {
    if (!snapshot || snapshot.exam.status !== "active") return;
    const timer = window.setInterval(() => {
      const currentTime = timeAt(snapshot);
      setNow(currentTime);
      const totalDeadline = Date.parse(snapshot.exam.deadline_at) + 5000;
      const questionDeadline = current?.question_deadline_at && snapshot.exam.on_expiry === "lock_and_advance"
        ? Date.parse(current.question_deadline_at) + 2000 : Infinity;
      const expiry = Math.min(totalDeadline, questionDeadline);
      if (mutating.current || performance.now() - lastPoll.current <= 1500) return;
      if (current && current.type !== "mcq" && pending.current[current.id] !== undefined
          && expiry - currentTime <= 6500 && currentTime < expiry - 300) {
        lastPoll.current = performance.now();
        mutating.current = true;
        setStatus("saving");
        saveDraft(snapshot.exam.id, current)
          .then(() => setStatus("saved"))
          .catch(() => setStatus("error"))
          .finally(() => { mutating.current = false; });
      } else if (currentTime >= expiry) {
        lastPoll.current = performance.now();
        mutating.current = true;
        examRequest<ExamView>(`/sessions/${snapshot.exam.id}`)
          .then(adopt)
          .catch(() => setError(true))
          .finally(() => { mutating.current = false; });
      }
    }, 300);
    return () => clearInterval(timer);
  }, [adopt, current, snapshot, saveDraft]);

  async function run(action: () => Promise<void>) {
    if (mutating.current) return;
    mutating.current = true;
    setBusy(true);
    setError(false);
    try {
      await action();
    } catch {
      setError(true);
    } finally {
      mutating.current = false;
      setBusy(false);
    }
  }

  async function start(setup: object) {
    await run(async () => {
      const record = await examRequest<ExamView>("/sessions", "POST", setup);
      localStorage.setItem(storageKey, String(record.id));
      setStatus(undefined);
      await adopt(record);
    });
  }

  function reset() {
    localStorage.removeItem(storageKey);
    setResult(undefined);
    setSnapshot(undefined);
    setTexts({});
    pending.current = {};
  }

  if (result) return <Results result={result} copy={t} reset={reset} />;
  if (!exam || !current) return (
    <>
      <PaperSetup language={language} subjects={subjects} papers={papers} copy={t} disabled={busy} onStart={start} />
      {error && <p className="error" role="alert">{t.loadError}</p>}
    </>
  );

  const path = `/sessions/${exam.id}`;
  const forwardOnly = exam.on_expiry === "lock_and_advance";
  const total = remaining(exam.deadline_at, now) ?? 0;
  const per = remaining(current.question_deadline_at, now);
  const isWarn = exam.question_warning || (exam.on_expiry === "warn_only" && per === 0);
  const answer = texts[current.id] ?? current.answer_text ?? "";
  const words = answer.match(/[\p{L}\p{M}\p{N}\u200D]+/gu)?.length ?? 0;
  const allMarks = exam.questions.reduce((sum, item) => sum + Number(item.marks), 0);
  const allowedSeconds = (Date.parse(exam.deadline_at) - Date.parse(exam.started_at)) / 1000;
  const suggestion = Math.round(allowedSeconds * Number(current.marks) / allMarks);
  const closed = exam.status !== "active";
  const unavailable = busy || status === "saving";

  function update(fields: object, optionId?: number) {
    if (mutating.current || !exam || !current) return;
    if (optionId !== undefined) setChoice({ questionId: current.id, optionId });
    void run(async () => {
      try {
        await adopt(await examRequest<ExamView>(`${path}/answers/${current.id}`, "PUT", fields));
        setStatus("saved");
      } finally {
        setChoice(undefined);
      }
    });
  }

  function move(position: number) {
    if (!exam || !current) return;
    void run(async () => {
      await saveDraft(exam.id, current);
      await adopt(await examRequest<ExamView>(`${path}/advance`, "POST", { position }));
    });
  }

  function submit() {
    if (!exam || !current) return;
    void run(async () => {
      await saveDraft(exam.id, current);
      setResult(await examRequest<ExamResult>(`${path}/submit`, "POST"));
    });
  }

  return (
    <div className="quiz-layout">
      <section className="panel quiz-main">
        <div className="exam-timers">
          <TimerBox title={t.totalLeft} seconds={total} />
          {per !== null && <TimerBox title={t.questionLeft} seconds={per} />}
        </div>
        {isWarn && <p role="status" className="exam-warning">{t.elapsed}</p>}
        <div className="quiz-heading"><h2>{t.goto} {current.position} / {exam.questions.length}</h2>
          <span>{Number(current.marks)} {t.points}</span>
        </div>
        <p className="exam-question">{current.text}</p>
        {current.type === "mcq" ? (
          <fieldset className="quiz-options" disabled={closed || current.locked || unavailable}>
            <legend className="sr-only">{t.mcq}</legend>
            {current.options.map((item) => <label key={item.id} className="quiz-option">
              <input type="radio" name={`quiz-option-${current.id}`}
                checked={(choice?.questionId === current.id ? choice.optionId : current.selected_option_id) === item.id}
                onChange={() => update({ option_id: item.id }, item.id)} />
              <strong>{item.label}</strong><span>{item.text}</span>
            </label>)}
          </fieldset>
        ) : (
          <div className="stack">
            <label>{t.answer}
              <textarea rows={9} maxLength={24000} disabled={closed || current.locked} value={answer}
                onChange={(event) => {
                  const text = event.target.value.normalize("NFC");
                  pending.current[current.id] = text;
                  setTexts((values) => ({ ...values, [current.id]: text }));
                  setStatus(undefined);
                }} />
            </label>
            <p className="muted">{words} {t.words} · {t.suggested} {timerLabel(suggestion)}</p>
          </div>
        )}
        {status && <p className={status === "error" ? "error" : "muted"} role="status">
          {status === "saved" ? t.saved : status === "saving" ? t.saving : t.saveError}
        </p>}
        {error && <p role="alert" className="error">{t.saveError}</p>}
        <div className="quiz-actions">
          <button className="secondary" type="button" disabled={closed || unavailable || current.locked}
            onClick={() => update({ flagged: !current.flagged })}>{current.flagged ? t.unflag : t.flag}</button>
          {!forwardOnly && <button className="secondary" type="button" disabled={closed || unavailable || current.position === 1}
            onClick={() => move(current.position - 1)}>{t.previous}</button>}
          {current.position < exam.questions.length && <button className="secondary" type="button" disabled={closed || unavailable}
            onClick={() => move(current.position + 1)}>{t.next}</button>}
          <button className="primary" type="button" disabled={unavailable} onClick={submit}>{t.submit}</button>
        </div>
      </section>
      <aside className="panel quiz-palette">
        <h2>{t.count}</h2>
        <div className="quiz-numbers">{exam.questions.map((item) => (
          <button key={item.id} type="button" aria-label={`${t.goto} ${item.position}`}
            aria-current={item.position === current.position ? "step" : undefined}
            data-answered={Boolean(item.selected_option_id || item.answer_text)}
            data-flagged={item.flagged}
            disabled={closed || unavailable || (forwardOnly && item.position !== current.position)}
            onClick={() => move(item.position)}>{item.position}</button>
        ))}</div>
      </aside>
    </div>
  );
}
