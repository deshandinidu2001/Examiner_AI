"use client";

import { useEffect, useState, type FormEvent } from "react";
import type { Language, Subject } from "../lib/api";
import { examRequest, timerLabel, type ExamMode, type GeneratedQuestion, type Paper, type TextbookReference, type TimerRule, type Topic } from "../lib/exam";
import type { ExamCopy } from "./exam-copy";
import { ModelPicker, type ModelSelection } from "./model-picker";

export function PaperSetup({ language, subjects, papers, topicPractice, modelSelection, copy: t, disabled, onStart, onSource }: {
  language: Language;
  subjects: Subject[];
  papers: Paper[];
  topicPractice: boolean;
  modelSelection: ModelSelection;
  copy: ExamCopy;
  disabled: boolean;
  onStart: (setup: object) => Promise<void>;
  onSource: (source: TextbookReference) => void;
}) {
  const [mode, setMode] = useState<ExamMode>("mcq");
  const [source, setSource] = useState<"paper" | "mixed" | "topic" | "lecture">(topicPractice ? "lecture" : "paper");
  const [subject, setSubject] = useState<number>();
  const [paper, setPaper] = useState<number>();
  const [topic, setTopic] = useState<number>();
  const [topics, setTopics] = useState<Topic[]>([]);
  const [loadedTopics, setLoadedTopics] = useState("");
  const [topicLoadFailed, setTopicLoadFailed] = useState(false);
  const [years, setYears] = useState<number[]>([]);
  const [timer, setTimer] = useState<"total_only" | "per_question">("total_only");
  const [rule, setRule] = useState<TimerRule>();
  const [count, setCount] = useState("");
  const [total, setTotal] = useState("");
  const [per, setPer] = useState("");
  const [lecture, setLecture] = useState("");
  const [year, setYear] = useState("");
  const [origin, setOrigin] = useState<"" | "generated" | "past_paper">("");
  const [generated, setGenerated] = useState<GeneratedQuestion>();
  const [generating, setGenerating] = useState(false);
  const [generationError, setGenerationError] = useState(false);
  const subjectId = subject || subjects[0]?.id;
  const pairedEssay = (item: Paper) => papers.find((candidate) => candidate.document_id === item.document_id && candidate.type === "essay");
  const matches = papers.filter((item) => item.subject_id === subjectId
    && item.type === (mode === "essay" ? "essay" : "mcq")
    && (mode !== "full" || pairedEssay(item)));
  const selected = matches.find((item) => item.id === paper) || matches[0];
  const lectureMcq = mode === "mcq" && source === "lecture";
  const usesTopic = source === "topic" || lectureMcq;
  const query = new URLSearchParams({ subject_id: String(subjectId ?? ""), mode });
  const filteredYear = origin !== "generated" ? year : "";
  if (filteredYear && Number(filteredYear) >= 1900 && Number(filteredYear) <= 2100) query.set("year", filteredYear);
  if (origin) query.set("origin", origin);
  const topicQuery = !subjectId ? "" : lectureMcq ? `/exam/lecture-topics?subject_id=${subjectId}`
    : source === "topic" ? `/exam/topics?${query}` : "";
  const visibleTopics = loadedTopics === topicQuery ? topics : [];
  const chosenTopic = visibleTopics.find((item) => item.id === topic);
  const paperYears = chosenTopic?.paper_years ?? [];
  const selectedYears = paperYears.filter((item) => years.includes(item.year));
  const lectureCount = selectedYears.reduce((sum, item) => sum + item.available_questions, 0);
  const linked = mode === "full" && selected ? pairedEssay(selected) : undefined;
  const booklet = source === "paper" && Boolean((linked ?? selected)?.booklet);
  const timing = booklet ? "total_only" : timer;
  const availableCount = source === "paper" && selected
    ? selected.available_questions + (linked?.available_questions ?? 0)
    : source === "topic" ? Math.min(chosenTopic?.available_questions ?? 0, 100)
      : source === "lecture" ? 1 : 10;
  const numberOfQuestions = lectureMcq ? lectureCount
    : Number(count) || (source === "topic" ? Math.min(availableCount, 10) : availableCount);
  const totalSeconds = Number(total) || (source === "paper" && selected ? (selected.duration_minutes + (linked?.duration_minutes ?? 0)) * 60 : numberOfQuestions * (mode === "mcq" ? 60 : 180));
  const expiry = rule || (mode === "mcq" ? "lock_and_advance" : "warn_only");
  const minimum = mode === "mcq" ? 15 : 120;
  const perQuestion = Number(per) || Math.floor(totalSeconds / Math.max(numberOfQuestions, 1));
  const invalidTimer = timing === "per_question"
    && (perQuestion < minimum || perQuestion * numberOfQuestions > totalSeconds);

  useEffect(() => {
    if (!topicQuery) return;
    let active = true;
    examRequest<Topic[]>(topicQuery)
      .then((rows) => { if (active) { setTopics(rows); setLoadedTopics(topicQuery); setTopicLoadFailed(false); } })
      .catch(() => { if (active) { setTopics([]); setLoadedTopics(topicQuery); setTopicLoadFailed(true); } });
    return () => { active = false; };
  }, [topicQuery]);

  function start(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void onStart({
      mode,
      booklet,
      source,
      paper_id: source === "paper" ? selected?.id : null,
      subject_id: subjectId,
      topic_id: usesTopic ? chosenTopic?.id : null,
      lecture_topic: source === "lecture" && !lectureMcq ? lecture.trim() : null,
      year: source !== "paper" && !lectureMcq && filteredYear ? Number(filteredYear) : null,
      years: lectureMcq ? selectedYears.map((item) => item.year) : undefined,
      question_source: source !== "paper" && !lectureMcq ? origin || null : null,
      generated_question_id: source !== "paper" && !lectureMcq && origin === "generated" ? generated?.question_id : undefined,
      question_count: lectureMcq || booklet ? undefined : count ? Number(count) : source === "paper" ? null : numberOfQuestions,
      timer_mode: timing,
      total_seconds: total ? Number(total) : null,
      per_question_seconds: timing === "per_question" && per ? Number(per) : null,
      on_expiry: timing === "per_question" ? expiry : null,
    });
  }

  async function generate() {
    if (!subjectId || generating) return;
    setGenerating(true);
    setGenerationError(false);
    try {
      const question = await examRequest<GeneratedQuestion>("/practice/generate", "POST", {
        subject_id: subjectId,
        model: modelSelection.value,
        topic_id: source === "topic" ? chosenTopic?.id : undefined,
        lecture_topic: source === "lecture" ? lecture.trim() : undefined,
      });
      setGenerated(question);
      setMode("essay");
      setCount("1");
      setOrigin("generated");
      setSource("mixed");
      setYear("");
      setRule(undefined);
    } catch {
      setGenerationError(true);
    } finally {
      setGenerating(false);
    }
  }

  return (
    <section className="panel exam-setup">
      <h2>{t.title}</h2>
      <form onSubmit={start}>
      <fieldset className="stack" disabled={disabled || generating}>
        <div className="exam-fields">
          <label>{t.mode}
            <select value={mode} onChange={(event) => {
              setMode(event.target.value as ExamMode);
              setTopic(undefined);
              setYears([]);
              setRule(undefined);
              setCount("");
              setGenerated(undefined);
            }}>
              <option value="mcq">{t.mcq}</option><option value="essay">{t.essay}</option><option value="full">{t.full}</option>
            </select>
          </label>
          <label>{t.subject}
            <select value={subjectId ?? ""} onChange={(event) => {
              setSubject(Number(event.target.value)); setTopic(undefined); setYears([]); setCount(""); setGenerated(undefined);
            }}>
              {subjects.map((item) => <option key={item.id} value={item.id}>{language === "si" ? item.name_si : item.name_en}</option>)}
            </select>
          </label>
          <label>{t.source}
            <select value={source} onChange={(event) => {
              setSource(event.target.value as typeof source); setTopic(undefined); setYears([]); setCount(""); setGenerated(undefined);
            }}>
              <option value="paper">{t.paper}</option><option value="mixed">{t.mixed}</option><option value="topic">{t.topic}</option><option value="lecture">{t.lecture}</option>
            </select>
          </label>
          {source === "paper" && <label>{t.year}
            <select value={selected?.id ?? ""} onChange={(event) => { setPaper(Number(event.target.value)); setCount(""); }}>
              {!matches.length && <option value="">{t.noPapers}</option>}
              {matches.map((item) => <option key={item.id} value={item.id}>
                {item.year}{item.status === "partial" && !item.booklet ? ` (${t.partial})` : ""}
              </option>)}
            </select>
          </label>}
          {usesTopic && <label>{lectureMcq ? t.chooseLecture : t.chooseTopic}
            <select value={chosenTopic?.id ?? ""} onChange={(event) => {
              const nextTopic = visibleTopics.find((item) => item.id === Number(event.target.value));
              setTopic(nextTopic?.id);
              setYears(nextTopic?.paper_years?.map((item) => item.year) ?? []);
              setCount("");
            }} required>
              <option value="">{loadedTopics !== topicQuery ? t.loadingTopics : topicLoadFailed ? t.loadError
                : !visibleTopics.length ? t.noTopics : lectureMcq ? t.chooseLecture : t.chooseTopic}</option>
              {visibleTopics.map((item) => <option key={item.id} value={item.id}>
                {item.name}{!lectureMcq && ` (${item.available_questions ?? 0})`}
              </option>)}
            </select>
          </label>}
          {lectureMcq && chosenTopic && <fieldset className="timer-choice paper-years">
            <legend>{t.paperYears}</legend>
            {paperYears.map((item) => <label key={item.year}>
              <input type="checkbox" checked={years.includes(item.year)} onChange={(event) => {
                const checked = event.target.checked;
                setYears((previous) => checked ? [...previous, item.year] : previous.filter((year) => year !== item.year));
              }} /> {item.year} <span>({item.available_questions})</span>
            </label>)}
            {!lectureCount && <p role="status">{t.chooseYear}</p>}
          </fieldset>}
          {source === "lecture" && !lectureMcq && <label>{t.lectureHint}
            <input value={lecture} minLength={2} maxLength={120} required onChange={(event) => setLecture(event.target.value)} />
          </label>}
          {source !== "paper" && !lectureMcq && <>
            <label>{t.origin}
              <select value={origin} onChange={(event) => {
                setOrigin(event.target.value as typeof origin); setCount(""); setGenerated(undefined);
              }}>
                <option value="">{t.anyOrigin}</option><option value="past_paper">{t.paper}</option><option value="generated">{t.generated}</option>
              </select>
            </label>
            {origin !== "generated" && <label>{t.yearFilter}
              <input type="number" min={1900} max={2100} value={year} onChange={(event) => {
                setYear(event.target.value); setCount("");
              }} />
            </label>}
          </>}
          {!lectureMcq && !booklet && <label>{t.count}
            <input type="number" min={mode === "full" ? 2 : 1}
              max={source === "paper" || source === "topic" ? availableCount : 100}
              disabled={source === "topic" && !chosenTopic} value={count}
              onChange={(event) => setCount(event.target.value)} placeholder={String(numberOfQuestions)} />
          </label>}
          <label>{t.total}
            <input type="number" min={mode === "mcq" ? 15 : 120} max={86400} value={total}
              onChange={(event) => setTotal(event.target.value)} placeholder={String(totalSeconds)} />
          </label>
        </div>
        {!booklet && <fieldset className="timer-choice">
          <legend>{t.timerMode}</legend>
          <label><input type="radio" name="exam-timer" value="total_only" checked={timer === "total_only"} onChange={() => setTimer("total_only")} /> {t.totalOnly}</label>
          <label><input type="radio" name="exam-timer" value="per_question" checked={timer === "per_question"} onChange={() => setTimer("per_question")} /> {t.both}</label>
        </fieldset>}
        {timing === "per_question" && <div className="exam-fields">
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
        <p className="exam-summary">{t.questionTotal(numberOfQuestions)} · {timerLabel(totalSeconds)} · {timing === "total_only" ? t.totalOnly : t.both}
          {booklet && <span> · {language === "si" ? "II කොටසේ උපදෙස් අනුව ප්‍රශ්න තෝරන්න." : "Choose questions as instructed in Part II."}</span>}
        </p>
        {invalidTimer && <p className="error" role="status">{t.invalidTimer}</p>}
        <button className="primary" disabled={disabled || generating || invalidTimer || !subjectId
          || (source === "paper" && !selected) || (usesTopic && !chosenTopic) || (lectureMcq && !lectureCount)} type="submit">
          {t.start}
        </button>
        {mode !== "mcq" && source !== "paper" && <div className="generation-actions">
          <ModelPicker selection={modelSelection} language={language} />
          <button className="secondary" type="button" disabled={
            disabled || generating || !subjectId || (source === "topic" && !chosenTopic)
            || (source === "lecture" && lecture.trim().length < 2)
          } onClick={() => void generate()}>{generating ? t.generating : t.generate}</button>
        </div>}
        {generationError && <p className="error" role="alert">{t.generationError}</p>}
        {generated && <button className="secondary" type="button" onClick={() => onSource(generated)}>
          {t.generatedSaved} · {generated.book} ({t.page} {generated.pdf_page})
        </button>}
      </fieldset>
      </form>
    </section>
  );
}
