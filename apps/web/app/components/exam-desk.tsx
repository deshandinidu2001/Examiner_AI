"use client";

import { useCallback, useEffect, useImperativeHandle, useRef, useState, type Ref } from "react";
import { Flag, LockKeyhole } from "lucide-react";
import dynamic from "next/dynamic";
import { api, type Language, type Subject } from "../lib/api";
import { examRequest, timerLabel, type ExamResult, type ExamView, type McqReview, type Paper, type QuizItem, type TextbookReference } from "../lib/exam";
import { examCopy, type ExamCopy } from "./exam-copy";
import type { ModelSelection } from "./model-picker";
import { PaperBrowser } from "./paper-browser";
import { TopicBrowser } from "./topic-browser";
import { bookletCopy } from "./booklet-copy";
import { MarkRecovery } from "./mark-recovery";

const AnswerBooklet = dynamic(() => import("./answer-booklet").then((m) => m.AnswerBooklet), { ssr: false });
const BookletResult = dynamic(() => import("./answer-booklet").then((m) => m.BookletResult), { ssr: false });

const PdfPane = dynamic(() => import("./pdf-pane").then(({ PdfPane }) => PdfPane), { ssr: false });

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

function ReviewAnswer({ path, copy: t, onSource }: {
  path: string;
  copy: ExamCopy;
  onSource: (source: TextbookReference) => void;
}) {
  const [review, setReview] = useState<McqReview>();
  const [lookup, setLookup] = useState<"loading" | "done" | "error">();
  const [open, setOpen] = useState(false);
  async function load() {
    if (lookup === "loading" || lookup === "done") return;
    setLookup("loading");
    try {
      if (!review) setReview(await examRequest<McqReview>(`${path}&include_textbook=false`));
      const full = await examRequest<McqReview>(path);
      setReview(full);
      setLookup(full.lookup_failed ? "error" : "done");
    } catch {
      setLookup("error");
    }
  }
  return <div className="exam-review">
    <button className="secondary" type="button" aria-expanded={open} onClick={() => {
      setOpen(!open);
      if (!open) void load();
    }}>{t.reviewAnswer}</button>
    {open && review && <div className="exam-review-content">
      <p><strong>{t.correctChoices}</strong></p>
      <ul>{review.correct_options.map((option) =>
        <li key={option.id}>{option.position ?? option.label}{option.text && ` · ${option.text}`}</li>,
      )}</ul>
      {review.topic && <p><strong>{t.coveredTopic}</strong> · {review.topic}</p>}
      {review.paper && <button className="secondary" type="button" onClick={() => {
        if (review.paper) onSource({ ...review.paper, book: t.originalPaper, kind: "paper" });
      }}>{t.originalPaper} · {t.page} {review.paper.pdf_page}</button>}
      {review.location && <>
        {review.location.match === "topic" && <p className="muted">{t.relatedSection}</p>}
        <TextbookLink source={review.location} copy={t} onSource={onSource} />
      </>}
    </div>}
    {open && lookup === "loading" && <p role="status" className="muted">{t.searchingTextbook}</p>}
    {open && lookup === "done" && !review?.location && <p className="muted">{t.noTextbookMatch}</p>}
    {open && lookup === "error" && <div>
      <p role="alert" className="error">{review ? t.lookupUnavailable : t.reviewError}</p>
      <button className="secondary" type="button" onClick={() => void load()}>{t.retryReview}</button>
    </div>}
  </div>;
}

function TextbookLink({ source, copy: t, onSource }: {
  source: TextbookReference;
  copy: ExamCopy;
  onSource: (source: TextbookReference) => void;
}) {
  return <div className="exam-textbook-link">
    {(source.chapter || source.section) && <dl className="exam-source-details">
      {source.chapter && <div><dt>{t.chapter}</dt><dd>{source.chapter}</dd></div>}
      {source.section && <div><dt>{t.section}</dt><dd>{source.section}</dd></div>}
    </dl>}
    {source.quote && <blockquote>{source.quote}</blockquote>}
    <button className="secondary" type="button" onClick={() => onSource(source)}>
      {t.textbookMatch} · {source.book} ({t.page} {source.printed_page || source.pdf_page})
    </button>
  </div>;
}

function Results({ start, go, result, copy: t, busy, failed, grade, reset, onSource, language, selection, onReview, retest }: {
  retest: (session: number, question: number) => Promise<void>;
  start:(setup:object)=>Promise<void>;go:(path:string)=>void;
  result: ExamResult;
  copy: ExamCopy;
  busy: boolean;
  failed: boolean;
  grade: () => void;
  reset: () => void;
  onSource: (source: TextbookReference) => void;
  language: Language;
  selection: ModelSelection;
  onReview: (result: ExamResult) => void;
}) {
  const model = selection.value;
  const b = bookletCopy[language];
  const reviewParams = new URLSearchParams({ language });
  if (model?.startsWith("gemini-")) reviewParams.set("model", model);
  const missed = result.questions.filter((question) =>
    question.question_id && (question.correct_option_id || question.correct_option_ids?.length)
    && Number(question.awarded) < Number(question.possible),
  );
  const si=language==="si";
  const [filter,setFilter]=useState(0);
  const [retestError, setRetestError] = useState("");
  const labels=si?["සියල්ල","නිවැරදි","වැරදි","මඟ හැරුණු","සලකුණු කළ"]:["All","Correct","Incorrect","Skipped","Flagged"];
  function group(q:ExamResult["questions"][number]){
    if(!q.correct_option_id && !q.correct_option_ids?.length) return 0;
    return !q.selected_option_id?3:Number(q.awarded)===Number(q.possible)?1:2;
  }
  const shown=result.questions.filter(q=>!filter||(filter===4?q.flagged:group(q)===filter));
  const rate=Math.round(100*Number(result.earned_marks)/Number(result.possible_marks));
  const paper=result.paper_id;
  const subject=si?result.subject_si:result.subject_en;
  const lessonPath = result.lesson_id && result.slug && "/subjects/" + result.slug + "/lessons/" + result.lesson_id;
  const revisionPath = result.activity === "daily" || result.activity === "weekly" ? "/study-plan/" + result.activity : undefined;
  const learningTotal = result.questions.filter(q => q.accepted?.length).reduce((sum, q) => sum + Number(q.possible), 0);
  const possible = result.activity ? learningTotal : Number(result.possible_marks);
  const mode=result.mode && (si?{mcq:"බහුවරණ",essay:"රචනා",full:"සම්පූර්ණ පත්‍රය"}:{mcq:"MCQ",essay:"Essay",full:"Full paper"})[result.mode];
  return (
    <section className="results-page">
      <div className="result-header">
        <h2>{t.result}</h2>
        <button className="secondary" type="button" disabled={busy} onClick={lessonPath || revisionPath ? () => go(lessonPath || revisionPath || "/") : reset}>{revisionPath ?
          (si ? "සැලැස්මට ආපසු" : "Back to revision") : lessonPath ?
          (si ? "පාඩමට ආපසු" : "Back to lesson") : t.again}</button>
      </div>
      <section className="score-band">
        {!!possible && !result.pending && !result.activity && <strong className="score-dial" style={{background:"conic-gradient(var(--accent) "+rate+"%,white 0)"}}><span>{rate}%</span></strong>}
        <div>
        <p>{[subject,result.year,mode,result.elapsed!=null?timerLabel(result.elapsed):null].filter(Boolean).join(" · ")}</p>
        {result.booklet?.review && <small>{si?"AI ඇස්තමේන්තුව":"AI estimate"}</small>}
      {possible > 0 ? <div className="exam-score">
        {result.booklet && !result.booklet.review && b.partOne + " · "}
        {Number(result.earned_marks)} / {possible} {t.points}
      </div> : <p>{b.submitted}</p>}
        </div>
        {paper && <button className="secondary" disabled={busy} onClick={()=>start({mode:result.mode,source:"paper",paper_id:paper,booklet:!!result.booklet})}>{si?"නැවත කරන්න":"Try again"}</button>}
      </section>
      {result.booklet && result.session_id && <BookletResult info={result.booklet} language={language}
        session={result.session_id} selection={selection} onSource={onSource} onReview={onReview} />}
      {result.pending && <p className="muted">{t.pending}</p>}
      {!!result.questions.length && <>
        <div className="segments">{labels.map((label,i)=><button key={label} aria-pressed={filter===i} onClick={()=>setFilter(i)}>
          {label} · {result.questions.filter(q=>!i||(i===4?q.flagged:group(q)===i)).length}
        </button>)}</div>
        {!shown.length && <p>{si?"ප්‍රතිඵල නැත":"No questions in this filter."}</p>}
        {shown.map(q=><article key={q.position} className="answer-card">
          <div className="answer-line">
            <strong>{q.year && q.year+" · "}{t.goto} {q.number??q.position} {q.flagged && <Flag size={15}/>}</strong>
            {!!group(q) && <span data-group={group(q)}>{labels[group(q)]}</span>}
            <span>{q.awarded===null?"—":Number(q.awarded)} / {Number(q.possible)}</span>
            <small>{timerLabel(q.time_spent)}</small>
          </div>
          {!!q.accepted?.length && <p>{si?"ඔබේ පිළිතුර":"Your answer"}  {q.chosen??"—"} · {t.correctChoices} {q.accepted.join(", ")}</p>}
          {q.previous_awarded != null && q.awarded != null && <p>
            {si ? "පෙර ලකුණු" : "Previous marks"} {Number(q.previous_awarded)} ·
            {Number(q.awarded) > Number(q.previous_awarded) ? (si ? " වැඩි වී ඇත" : " Improved") :
              Number(q.awarded) < Number(q.previous_awarded) ? (si ? " අඩු වී ඇත" : " Needs practice") :
              (si ? " වෙනසක් නැත" : " Same score")}
          </p>}
          {q.explanation && <p>{q.explanation}</p>}
          {!!q.self_review?.length && <section className="exam-feedback">
            <h4>{si ? "ස්වයං සමාලෝචනය" : "Self-review marking points"}</h4>
            <ul>{q.self_review.map((point, i) => <li key={i}>{point}</li>)}</ul>
          </section>}
          {q.reference && <TextbookLink source={q.reference} copy={t} onSource={onSource}/>}
          {missed.includes(q) && !q.reference && <ReviewAnswer path={"/sessions/"+result.session_id+"/review/"+q.question_id+"?"+reviewParams}
            copy={t} onSource={onSource}/>}
          {!result.activity && !!group(q) && result.subject_id && <button disabled={busy} className="retry-item" onClick={()=>start({mode:"mcq",source:"mixed",subject_id:result.subject_id,retry_id:q.question_id})}>
            {si?"නැවත උත්සාහ කරන්න":"Retry question"}</button>}
          {result.session_id && q.question_id && q.awarded !== null && Number(q.awarded) < Number(q.possible) &&
            <button type="button" className="secondary" disabled={busy} onClick={() => {
              setRetestError("");
              void retest(result.session_id!, q.question_id!).catch(reason => setRetestError(si
                ? "මෙම කුසලතාව සඳහා වෙනත් ප්‍රශ්නයක් ලබාගත නොහැක."
                : reason instanceof Error ? reason.message : "Retest unavailable."));
            }}>{si ? "මෙම කුසලතාවට නව ප්‍රශ්නයක්" : "Try a new question for this skill"}</button>}
        </article>)}
        {result.slug && <button className="secondary" onClick={()=>go("/subjects/"+result.slug+"/mcqs")}>{si?"පාඩම් පුහුණුව":"Practise by topic"}</button>}
      </>}
      {result.questions.map((question) => {
        const essay = question.feedback?.essay;
        return essay && <section key={question.position} className="exam-feedback">
          <h3>{t.goto} {question.position}</h3>
          <ul>{essay.points.map((point) => (
            <li key={point.position}>
              <strong>{Number(point.awarded)} / {Number(point.possible)}</strong> {point.text}
              {point.evidence && <blockquote>{point.evidence}</blockquote>}
              {point.location && <TextbookLink source={point.location} copy={t} onSource={onSource} />}
              {!point.location && Number(point.awarded) < Number(point.possible) &&
                <p className="muted">{t.noTextbookMatch}</p>}
            </li>
          ))}</ul>
          <h4>{t.reference}</h4><p className="model-answer">{essay.model_answer}</p>
          {!!result.session_id && !!question.question_id && question.awarded !== null &&
            Number(question.awarded) < Number(question.possible) && <MarkRecovery
              key={`${result.session_id}/${question.question_id}`} session={result.session_id}
              question={question.question_id} language={language} model={model} />}
        </section>;
      })}
      {failed && <p role="alert" className="error">{t.failedGrade}</p>}
      {retestError && <p role="alert" className="error">{retestError}</p>}
      <div className="quiz-actions">
        {result.pending && <button className="primary" type="button" disabled={busy} onClick={grade}>{busy ? t.grading : t.grade}</button>}
      </div>
    </section>
  );
}

export function ExamDesk({
  pathname, go, accountId, active, language, setupSubject, topicPractice, openPractice, modelSelection, onSource, ref,
}: {
  pathname:string; go:(path:string)=>void;
  setupSubject?: Subject;
  topicPractice: boolean;
  openPractice: () => void;
  ref: Ref<{ resume: (id: number) => Promise<void> }>;
  accountId: number;
  active: boolean;
  language: Language;

  modelSelection: ModelSelection;
  onSource: (source: TextbookReference) => void;
}) {
  const t = examCopy[language];
  const storageKey = `examiner.session.${accountId}`;
  const [papers, setPapers] = useState<Paper[]>();
  const [snapshot, setSnapshot] = useState<Snapshot>();
  const [result, setResult] = useState<ExamResult>();
  const [now, setNow] = useState(0);
  const [texts, setTexts] = useState<Record<number, string>>({});
  const [choice, setChoice] = useState<{ questionId: number; optionId: number }>();
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState<"saving" | "saved" | "error">();
  const [error, setError] = useState(false);
  const [noMatches, setNoMatches] = useState(false);
  const [reading, setReading] = useState(false);
  const [ocrError, setOcrError] = useState(false);
  const [originalRequest, setOriginalRequest] = useState(0);
  const confirmSubmit = useRef<HTMLDialogElement>(null);
  const originalPaper = useRef<HTMLElement>(null);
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
    if (!active || topicPractice || !setupSubject) return;
    let current = true;
    examRequest<Paper[]>("/exam/papers")
      .then((items) => { if (current) setPapers(items); })
      .catch(() => { if (current) setError(true); });
    return () => { current = false; };
  }, [active, accountId, setupSubject, topicPractice]);

  useEffect(() => {
    if (pathname!=="/practice" || exam) return;
    let active = true;
    const savedId = localStorage.getItem(storageKey);
    if (savedId) {
      examRequest<ExamView>(`/sessions/${savedId}`)
        .then(async (record) => { if (active && localStorage.getItem(storageKey) === savedId) await adopt(record); })
        .catch(() => { if (active) setError(true); });
    }
    return () => { active = false; };
  }, [adopt, storageKey, pathname, exam]);

  useImperativeHandle(ref, () => ({
    async resume(id: number) {
      if (mutating.current) throw new Error("Save in progress");
      mutating.current = true;
      try {
        const record = await examRequest<ExamView>(`/sessions/${id}`);
        if (exam?.id !== id) {
          setTexts({});
          setChoice(undefined);
          setStatus(undefined);
          pending.current = {};
        }
        if (record.status === "active") setResult(undefined);
        setError(false);
        localStorage.setItem(storageKey, String(record.id));
        await adopt(record);
      } finally {
        mutating.current = false;
      }
    },
  }), [adopt, exam?.id, storageKey]);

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
    if (result || !exam || exam.status !== "active" || !current || current.type === "mcq") return;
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
  }, [current, exam, result, saveDraft]);

  useEffect(() => {
    if (result || !snapshot || snapshot.exam.status !== "active") return;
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
  }, [adopt, current, snapshot, result, saveDraft]);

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
      setNoMatches(false);
      try {
        const record = await examRequest<ExamView>("/sessions", "POST", setup);
        reset(false);
        localStorage.setItem(storageKey, String(record.id));
        setStatus(undefined);
        await adopt(record);
        if (setupSubject) openPractice();
      } catch (failure) {
        if (!(failure instanceof Error) ||
          failure.message !== "The selected source has too few eligible questions.") throw failure;
        setNoMatches(true);
      }
    });
  }

  function reset(exit=true) {
    if (exit && !setupSubject) go("/");
    localStorage.removeItem(storageKey);
    setResult(undefined);
    setNoMatches(false);
    setSnapshot(undefined);
    setTexts({});
    setError(false);
    pending.current = {};
  }

  if (!active) return null;
  if (setupSubject && !topicPractice) {
    const [, , , , mode, year] = pathname.split("/");
    return <><PaperBrowser subject={setupSubject} language={language} papers={papers}
      mode={mode as ExamView["mode"]} year={year ? Number(year) : undefined} go={go}
      disabled={busy} onStart={start} error={error || noMatches} />
      {(error || noMatches) && <p className="error" role="alert">{t.loadError}</p>}</>;
  }
  if (setupSubject) return <TopicBrowser key={setupSubject.id} subject={setupSubject}
    language={language} pathname={pathname} go={go} selection={modelSelection} start={start} busy={busy} error={error||noMatches} />;
  if (!exam && !result) return active ? <section className="choice-page">
    {error && <p role="alert">{t.loadError}</p>}
    <button className="primary" onClick={()=>go("/")}>{language==="si"?"විෂයක් තෝරන්න":"Choose a subject"}</button>
  </section> : null;
  if (result) return <Results start={start} go={go} result={result} copy={t} busy={busy} failed={error} reset={()=>reset()} onSource={onSource}
    retest={async (session, question) => {
      if (mutating.current) return;
      mutating.current = true;
      setBusy(true);
      try {
        const record = await examRequest<ExamView>(`/study-plan/retest/${session}/${question}`, "POST");
        reset(false);
        localStorage.setItem(storageKey, String(record.id));
        await adopt(record);
      } finally { mutating.current = false; setBusy(false); }
    }}
    language={language} selection={modelSelection}
    onReview={(next) => setResult((current) => current?.session_id === next.session_id ? next : current)}
    grade={() => { if (exam) void run(async () => {
      setResult(await examRequest<ExamResult>(`/sessions/${exam.id}/grade`, "POST"));
    }); }} />;
  if (exam?.booklet && exam.paper && !current) {
    const seconds = remaining(exam.deadline_at, now) ?? 0;
    return <>
      <div>
        <AnswerBooklet key={exam.id} session={exam.id} documentId={exam.paper.document_id} info={exam.booklet}
          language={language} year={exam.paper.year} busy={busy} seconds={seconds}
          leave={reset} submit={submit} onSource={onSource}
          header={<><p className="exam-paper-title">{t.paper} · {exam.paper.year}</p>
            <TimerBox title={t.totalLeft} seconds={seconds} /></>}
          back={exam.questions.length ? () => move(exam.questions.length) : undefined} />
      </div>
      {error && <p role="alert" className="error">{t.saveError}</p>}
    </>;
  }

  if (!exam || !current) return <p className="error" role="alert">{t.loadError}</p>;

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
  const sourceDocument = current.source === "past_paper" ? current.source_document_id : null;
  const paperSource = sourceDocument ? {
    document_id: sourceDocument, pdf_page: current.source_pdf_page ?? 1, book: t.paper,
  } : undefined;
  const splitPractice = Boolean(paperSource || current.type !== "mcq");
  const paperMcq = Boolean(paperSource && current.type === "mcq");
  const transcription = paperMcq ? current.transcription_html : null;
  const paletteTitle = paperMcq ? t.questionList : t.count;

  function readOriginal() {
    if (transcription && paperSource && current) {
      onSource({
        ...paperSource,
        book: `${t.originalPaper} · ${t.goto} ${current.number}`,
        kind: "paper",
        question: { number: current.number, regions: current.source_regions },
      });
      return;
    }
    setOriginalRequest((request) => request + 1);
    originalPaper.current?.focus({ preventScroll: true });
    originalPaper.current?.scrollIntoView({ block: "nearest" });
  }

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
    if (!exam) return;
    void run(async () => {
      if (current) await saveDraft(exam.id, current);
      await adopt(await examRequest<ExamView>(`/sessions/${exam.id}/advance`, "POST", { position }));
    });
  }

  function submit() {
    if (!exam) return;
    void run(async () => {
      if (current) await saveDraft(exam.id, current);
      const initial = await examRequest<ExamResult>(`/sessions/${exam.id}/submit`, "POST");
      setResult(initial);
      if (initial.pending) setResult(await examRequest<ExamResult>(`/sessions/${exam.id}/grade`, "POST"));
    });
  }

  function addPhoto(file: File) {
    if (!current || mutating.current) return;
    const questionId = current.id;
    setOcrError(false);
    void run(async () => {
      setReading(true);
      try {
        if (file.size > 8 * 1024 * 1024) throw new Error();
        const form = new FormData();
        form.set("image", file);
        const response = await api(`${path}/answers/${questionId}/handwriting`, { body: form, method: "POST" });
        if (!response.ok) throw new Error();
        const result = await response.json() as { text: string };
        pending.current[questionId] = result.text;
        setTexts((values) => ({ ...values, [questionId]: result.text }));
        setStatus(undefined);
      } catch {
        setOcrError(true);
      } finally {
        setReading(false);
      }
    });
  }

  const unanswered = exam.questions.filter(q=>!q.selected_option_id && !q.answer_text?.trim() && !texts[q.id]?.trim()).length;
  const palette = <div className="quiz-numbers">{exam.questions.map((item) => (
    <button key={item.id} type="button" aria-label={`${t.goto} ${item.position}`}
      title={item.source_year ? `${t.originalQuestion} ${item.number} · ${item.source_year}` : undefined}
      aria-current={item.position === current.position ? "step" : undefined}
      data-answered={Boolean(item.selected_option_id || item.answer_text)}
      data-flagged={item.flagged}
      disabled={closed || unavailable || item.locked || (forwardOnly && item.position !== current.position)}
      onClick={() => move(item.position)}>{item.locked ? <LockKeyhole size={14}/> : item.position}{item.flagged && <Flag size={11}/>}</button>
  ))}</div>;

  return (
    <div className={splitPractice ? "quiz-layout quiz-with-paper" : "quiz-layout"}>
      <header className="exam-strip">
        <button className="secondary" type="button" disabled={unavailable} onClick={()=>{
          if(current.type==="mcq") reset();
          else void run(async()=>{await saveDraft(exam.id,current); reset();});
        }}>{t.leave}</button>
        {(exam.paper || current.source_year) &&
          <strong>{t.paper} · {current.source_year ?? exam.paper?.year}</strong>}
        {exam.mode==="full" && <strong>{current.type==="mcq"?bookletCopy[language].partOne:bookletCopy[language].part}</strong>}
        {current.source==="generated" && <strong>{language==="si"?"ආදර්ශ ප්‍රශ්න":"Model MCQs"}</strong>}
        <TimerBox title={t.totalLeft} seconds={total} />
        {per !== null && <TimerBox title={t.questionLeft} seconds={per} />}
        {!exam.booklet && <button className="primary" disabled={unavailable} onClick={()=>confirmSubmit.current?.showModal()}>{t.submit}</button>}
      </header>
      <dialog className="confirm" ref={confirmSubmit}>
        <h3>{t.submit}?</h3><p>{language==="si"?"පිළිතුරු නොදුන් ප්‍රශ්න":"Unanswered"} · {unanswered}</p>
        <button className="secondary" onClick={()=>confirmSubmit.current?.close()}>{language==="si"?"ආපසු":"Go back"}</button>
        <button className="primary" disabled={unavailable} onClick={()=>{confirmSubmit.current?.close();submit()}}>{language==="si"?"තහවුරු කරන්න":"Confirm submission"}</button>
      </dialog>
      {transcription && <section className="quiz-paper word-question" aria-label={t.questionPrompt} lang="si">
        {/* The API renders only allowlisted markup, escaped Word text and embedded PNGs. */}
        <div dangerouslySetInnerHTML={{ __html: transcription }} />
      </section>}
      {paperSource && !transcription && <section className="quiz-paper" aria-label={t.originalPaper}
        ref={originalPaper} tabIndex={paperMcq ? -1 : undefined}>
        <PdfPane key={paperSource.document_id} citation={paperSource} language={language} anchor={current.id}
          question={paperMcq ? { number: current.number, regions: current.source_regions } : undefined}
          originalRequest={originalRequest} />
        {paperMcq && current.text && <div className="sr-only">
          <p>{current.text}</p>
          <ol>{current.options.filter((item) => item.text).map((item) => <li key={item.id}>{item.text}</li>)}</ol>
        </div>}
      </section>}
      {splitPractice && !paperSource && <section className="panel quiz-prompt" aria-label={t.questionPrompt}>
        <h2>{current.source === "generated" ? t.generated : t.questionPrompt}</h2>
        <p className="exam-question">{current.text}</p>
      </section>}
      <section className="panel quiz-main">
        {isWarn && <p role="status" className="exam-warning">{t.elapsed}</p>}
        <div className={paperMcq ? "quiz-heading quiz-original-heading" : "quiz-heading"}>
          <h2>{paperMcq ? `${t.originalQuestion} ${current.number}`
          : `${t.goto} ${current.position} / ${exam.questions.length}`}</h2>
          {!paperMcq && <span>{Number(current.marks)} {t.points}</span>}
        </div>
        {!paperMcq && current.topic_name && <p className="exam-origin muted">{t.coveredTopic} · {current.topic_name}</p>}
        {!paperMcq && current.text && (!splitPractice || paperSource) && <p className="exam-question">{current.text}</p>}
        {paperMcq && <p className="quiz-paper-help" id="original-question-help">
          {t.paperHelp}{" "}<button type="button" onClick={readOriginal}>{t.readOriginal}</button>
        </p>}
        {current.type === "mcq" ? (
          <fieldset className="quiz-options" aria-describedby={paperMcq ? "original-question-help" : undefined}
            disabled={closed || current.locked || unavailable}>
            <legend className="sr-only">{t.mcq}</legend>
            {current.options.map((item, index) => <label key={item.id} className="quiz-option">
              <input type="radio" name={`quiz-option-${current.id}`}
                checked={(choice?.questionId === current.id ? choice.optionId : current.selected_option_id) === item.id}
                onChange={() => update({ option_id: item.id }, item.id)} />
              {paperMcq ? <span>{t.answerChoice} {item.position ?? index + 1}</span>
                : item.text ? <><strong>{item.label}</strong><span>{item.text}</span></>
                  : <span>{t.option} {item.label}</span>}
            </label>)}
          </fieldset>
        ) : (
          <div className="stack">
            <label>{t.answer}
              <textarea rows={9} maxLength={24000} disabled={closed || current.locked || unavailable} value={answer}
                onChange={(event) => {
                  const text = event.target.value.normalize("NFC");
                  pending.current[current.id] = text;
                  setTexts((values) => ({ ...values, [current.id]: text }));
                  setStatus(undefined);
                }} />
            </label>
            <p className="muted">{words} {t.words} · {t.suggested} {timerLabel(suggestion)}</p>
            <label>{t.handwritten}<input type="file" accept="image/png,image/jpeg"
              disabled={closed || current.locked || unavailable} onChange={(event) => {
                const file = event.target.files?.[0];
                if (file) addPhoto(file);
                event.target.value = "";
              }} /></label>
            {reading && <p role="status" className="muted">{t.reading}</p>}
            {ocrError && <p role="alert" className="error">{t.ocrError}</p>}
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
          {exam.booklet ? <button className="primary" type="button" disabled={unavailable}
            onClick={() => move(exam.questions.length + 1)}>{bookletCopy[language].part} · {bookletCopy[language].title}</button>
            : null}
        </div>
        {splitPractice && <section className="quiz-palette quiz-palette-inline" aria-label={paletteTitle}>
          <h2>{paletteTitle} · {exam.questions.length-unanswered}/{exam.questions.length}</h2>
          {palette}
        </section>}
      </section>
      {!splitPractice && <aside className="panel quiz-palette">
        <h2>{t.count}</h2>
        {palette}
      </aside>}
    </div>
  );
}
