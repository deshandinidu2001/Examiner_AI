"use client";

import dynamic from "next/dynamic";
import { useEffect, useState, type FormEvent } from "react";
import {
  api, events, restoreSession, storeSession, type Account,
  type AccountSession, type Citation, type Language, type Subject,
} from "../lib/api";
import { ExamDesk } from "./exam-desk";
import { ProgressDesk } from "./progress-desk";
import { VoiceButton } from "./voice-button";
import type { TextbookReference, Topic } from "../lib/exam";

const PdfPane = dynamic(() => import("./pdf-pane").then(({ PdfPane }) => PdfPane), { ssr: false });
const demo = process.env.NEXT_PUBLIC_EXAMINER_DEMO === "true";
type Section = "study" | "practice" | "progress";
type Turn = { question: string; answer: string };

function restoredSection(id: number): Section {
  const saved = localStorage.getItem(`examiner.section.${id}`);
  return saved === "practice" || saved === "progress" ? saved : "study";
}

const copy = {
  en: {
    tagline: "Exam practice in Sinhala and English",
    intro: "Find answers in your textbooks and open the cited page.",
    login: "Sign in", register: "Create account", email: "Email address", password: "Password",
    passwordHint: "Use at least 10 characters.", accessError: "Check your email and password and try again.",
    duplicate: "An account already uses that email address.", signOut: "Sign out", study: "Study desk",
    practice: "Timed practice",
    demo: "Synthetic demo · original material and deterministic grading",
    progress: "Progress", newChat: "New conversation", history: "Earlier questions",
    tutor: "Tutor mode",
    subject: "Subject", all: "All subjects", topic: "Topic", allTopics: "All topics", question: "Your question",
    ask: "Ask a question", searching: "Searching textbooks…", sources: "Textbook sources",
    empty: "Sources appear here when an answer has supporting evidence.", page: "Page",
    close: "Close textbook", quota: "You’ve used today’s study requests.",
    unavailable: "The service is unavailable. Try again shortly.", answer: "Answer",
  },
  si: {
    tagline: "සිංහල සහ ඉංග්‍රීසි භාෂාවෙන් විභාග පුහුණුව",
    intro: "පෙළපොත්වලින් පිළිතුරු සොයා මූලාශ්‍ර පිටුව විවෘත කරන්න.",
    login: "පිවිසෙන්න", register: "ගිණුමක් සාදන්න", email: "විද්‍යුත් තැපැල් ලිපිනය",
    password: "මුරපදය", passwordHint: "අවම වශයෙන් අක්ෂර 10ක් භාවිත කරන්න.",
    accessError: "විද්‍යුත් තැපැල් ලිපිනය සහ මුරපදය පරීක්ෂා කර නැවත උත්සාහ කරන්න.",
    duplicate: "මෙම ලිපිනයට දැනටමත් ගිණුමක් ඇත.", signOut: "ඉවත් වන්න", study: "අධ්‍යයන කවුළුව",
    practice: "කාල සීමා සහිත පුහුණුව",
    demo: "ආදර්ශ අනුවාදය · ආදර්ශ අන්තර්ගතය සහ රීති මත ලකුණු දීම",
    progress: "ප්‍රගතිය", newChat: "නව සංවාදයක්", history: "පෙර ප්‍රශ්න",
    tutor: "උපකාරක ගුරු ප්‍රකාරය",
    subject: "විෂය", all: "සියලු විෂයයන්", topic: "මාතෘකාව", allTopics: "සියලු මාතෘකා",
    question: "ඔබේ ප්‍රශ්නය", ask: "ප්‍රශ්නයක් අසන්න",
    searching: "පෙළපොත් සොයමින්…", sources: "පෙළපොත් මූලාශ්‍ර",
    empty: "පිළිතුරට මූලාශ්‍ර තිබේ නම් ඒවා මෙහි පෙන්වයි.", page: "පිටුව",
    close: "පෙළපොත වසන්න", quota: "අද අධ්‍යයන ඉල්ලීම් සීමාව අවසන්.",
    unavailable: "සේවාව දැන් ලබාගත නොහැක. මඳකින් නැවත උත්සාහ කරන්න.", answer: "පිළිතුර",
  },
};

export function Workspace() {
  const [language, setLanguage] = useState<Language>("en");
  const [section, setSection] = useState<Section>("study");
  const [account, setAccount] = useState<Account | null>(null);
  const [subjects, setSubjects] = useState<Subject[]>([]);
  const [subject, setSubject] = useState("");
  const [topic, setTopic] = useState<number>();
  const [topics, setTopics] = useState<Topic[]>([]);
  const [turns, setTurns] = useState<Turn[]>([]);
  const [tutor, setTutor] = useState(false);
  const [question, setQuestion] = useState("");
  const [answer, setAnswer] = useState("");
  const [citations, setCitations] = useState<Citation[]>([]);
  const [source, setSource] = useState<TextbookReference>();
  const [create, setCreate] = useState(false);
  const [busy, setBusy] = useState(false);
  const [voiceActive, setVoiceActive] = useState(false);
  const [error, setError] = useState("");
  const t = copy[language];
  const earlierTurns = turns.at(-1)?.answer === answer ? turns.slice(0, -1) : turns;

  useEffect(() => {
    let active = true;
    restoreSession().then((session) => {
      if (active && session) {
        setAccount(session.account);
        setLanguage(session.account.preferred_language);
        setSection(restoredSection(session.account.id));
      }
    }).catch(() => undefined);
    return () => { active = false; };
  }, []);

  useEffect(() => {
    if (!account) return;
    const controller = new AbortController();
    api("/subjects", { signal: controller.signal })
      .then(async (response) => { if (response.ok) setSubjects(await response.json() as Subject[]); })
      .catch(() => undefined);
    return () => controller.abort();
  }, [account]);

  useEffect(() => {
    if (!account) return;
    const identifier = sessionStorage.getItem(`examiner.chat.${account.id}`);
    if (!identifier) return;
    const controller = new AbortController();
    api(`/study/history/${identifier}`, { signal: controller.signal })
      .then(async (response) => {
        if (!response.ok) return;
        const state = await response.json() as { turns: Turn[] };
        if (!controller.signal.aborted) setTurns(state.turns);
      })
      .catch(() => undefined);
    return () => controller.abort();
  }, [account]);

  useEffect(() => {
    const selected = subjects.find((item) => item.slug === subject);
    if (!selected) return;
    const controller = new AbortController();
    api(`/exam/topics?subject_id=${selected.id}`, { signal: controller.signal })
      .then(async (response) => {
        if (response.ok && !controller.signal.aborted) setTopics(await response.json() as Topic[]);
      })
      .catch(() => undefined);
    return () => controller.abort();
  }, [subject, subjects]);

  async function signIn(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    const data = new FormData(event.currentTarget);
    try {
      const credentials = { email: data.get("email"), password: data.get("password") };
      const response = await fetch(create ? "/api/auth/register" : "/api/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(create ? { ...credentials, preferred_language: language } : credentials),
      });
      if (response.ok) {
        const session = await response.json() as AccountSession;
        storeSession(session);
        setAccount(session.account);
        setLanguage(session.account.preferred_language);
        setSection(restoredSection(session.account.id));
      } else {
        setError(response.status === 409 ? t.duplicate : response.status >= 500 ? t.unavailable : t.accessError);
      }
    } catch {
      setError(t.unavailable);
    } finally {
      setBusy(false);
    }
  }

  async function signOut() {
    try {
      const response = await fetch("/api/auth/logout", { method: "POST" });
      if (!response.ok) {
        setError(t.unavailable);
        return;
      }
      storeSession(null);
      setAccount(null);
      setQuestion("");
      setAnswer("");
      setCitations([]);
      setTurns([]);
      setSource(undefined);
    } catch {
      setError(t.unavailable);
    }
  }

  async function ask(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!account) return;
    setBusy(true);
    setError("");
    setAnswer("");
    setCitations([]);
    setSource(undefined);
    try {
      const key = `examiner.chat.${account.id}`;
      const identifier = sessionStorage.getItem(key) || crypto.randomUUID();
      sessionStorage.setItem(key, identifier);
      const response = await api(tutor ? "/agent/chat" : "/ask", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question, subject: subject || null, language,
          topic_id: topic ?? null, conversation_id: identifier,
          ...(tutor ? { subject_id: subjects.find((item) => item.slug === subject)?.id } : {}) }),
      });
      if (response.status === 429) {
        setError(t.quota);
        return;
      }
      for await (const frame of events(response)) {
        if (frame.name === "error") setError(t.unavailable);
        if (frame.name === "citations") setCitations((frame.data as { items: Citation[] }).items);
        if (frame.name === "delta") {
          const text = (frame.data as { text: string }).text;
          setAnswer((existing) => existing + text);
        }
        if (!tutor && frame.name === "done" && !(frame.data as { refused: boolean }).refused) {
          const history = await api(`/study/history/${identifier}`);
          if (history.ok) {
            const state = await history.json() as { turns: Turn[] };
            setTurns(state.turns);
          }
        }
      }
    } catch {
      setError(t.unavailable);
    } finally {
      setBusy(false);
    }
  }

  function openSection(view: Section) {
    if (!account) return;
    localStorage.setItem(`examiner.section.${account.id}`, view);
    setSection(view);
    setSource(undefined);
  }

  function newChat() {
    if (!account) return;
    sessionStorage.removeItem(`examiner.chat.${account.id}`);
    setQuestion("");
    setAnswer("");
    setCitations([]);
    setSource(undefined);
    setTurns([]);
  }

  return (
    <main className="workspace" lang={language}>
      <header className="workspace-bar">
        <h1>Examiner AI</h1>
        <div className="bar-actions">
          <div className="language-picker">
            <button type="button" lang="en" aria-pressed={language === "en"} onClick={() => setLanguage("en")}>English</button>
            <button type="button" lang="si" aria-pressed={language === "si"} onClick={() => setLanguage("si")}>සිංහල</button>
          </div>
          {account && <button type="button" className="secondary" onClick={signOut}>{t.signOut}</button>}
        </div>
      </header>
      {demo && <p className="muted">{t.demo}</p>}
      {account && <nav className="workspace-nav">
        <button type="button" aria-current={section === "study" ? "page" : undefined} onClick={() => openSection("study")}>{t.study}</button>
        <button type="button" aria-current={section === "practice" ? "page" : undefined} onClick={() => openSection("practice")}>{t.practice}</button>
        <button type="button" aria-current={section === "progress" ? "page" : undefined} onClick={() => openSection("progress")}>{t.progress}</button>
      </nav>}
      {!account ? (
        <div className="auth-layout">
          <section className="study-cover">
            <h2>{t.tagline}</h2>
            <p lang="si">ශ්‍රී ලංකාවේ සිසුන් සඳහා විභාග පුහුණුව</p>
            <p>{t.intro}</p>
          </section>
          <section className="panel">
            <h2>{create ? t.register : t.login}</h2>
            <form className="stack" onSubmit={signIn}>
              <label>{t.email}<input name="email" type="email" autoComplete="email" required /></label>
              <label>
                {t.password}
                <input name="password" type="password" minLength={create ? 10 : 1} maxLength={128}
                  autoComplete={create ? "new-password" : "current-password"} required />
              </label>
              {create && <p className="muted">{t.passwordHint}</p>}
              {error && <p role="alert" className="error">{error}</p>}
              <button type="submit" className="primary" disabled={busy}>{create ? t.register : t.login}</button>
              <button type="button" className="secondary" onClick={() => { setError(""); setCreate(!create); }}>
                {create ? t.login : t.register}
              </button>
            </form>
          </section>
        </div>
      ) : (
        <>
        <div hidden={section !== "study"}>
        <div className="study-layout">
          <section className="panel">
            <div className="viewer-title"><h2>{t.study}</h2><button className="secondary" type="button" disabled={busy} onClick={newChat}>{t.newChat}</button></div>
            <form onSubmit={ask} className="stack">
              <label>
                {t.subject}
                <select value={subject} onChange={(event) => {
                  setSubject(event.target.value); setTopic(undefined); setTopics([]);
                }}>
                  <option value="">{t.all}</option>
                  {subjects.map((item) => <option key={item.id} value={item.slug}>
                    {language === "si" ? item.name_si : item.name_en}
                  </option>)}
                </select>
              </label>
              {topics.length > 0 && <label>{t.topic}
                <select value={topic ?? ""} onChange={(event) => setTopic(Number(event.target.value) || undefined)}>
                  <option value="">{t.allTopics}</option>
                  {topics.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
                </select>
              </label>}
              <label>
                {t.question}
                <textarea value={question} onChange={(event) => setQuestion(event.target.value)}
                  rows={4} minLength={3} maxLength={900} required />
              </label>
              <label className="inline-check"><input type="checkbox" checked={tutor}
                onChange={(event) => setTutor(event.target.checked)} /> {t.tutor}</label>
              <button type="submit" disabled={busy || voiceActive} className="primary">{busy ? t.searching : t.ask}</button>
            </form>
            {!demo && section === "study" && <VoiceButton key={`${language}/${subject}/${topic ?? ""}`}
              language={language} subject={subject} topic={topic} disabled={busy}
              onActive={setVoiceActive}
              onSpeech={() => { setAnswer(""); setCitations([]); }}
              onTranscript={setQuestion}
              onDelta={(text) => setAnswer((current) => current + text)}
              onCitations={setCitations} />}
            {error && <p role="alert" className="error">{error}</p>}
            {answer && <section className="answer"><h3>{t.answer}</h3><p aria-live="polite">{answer}</p></section>}
            {earlierTurns.length > 0 && <details className="study-history">
              <summary>{t.history}</summary>
              {earlierTurns.map((turn, index) => <div key={index}><strong>{turn.question}</strong><p>{turn.answer}</p></div>)}
            </details>}
          </section>
          <aside className="panel source-list">
            <h2>{t.sources}</h2>
            {citations.length ? citations.map((citation) => (
              <button key={citation.chunk_id} type="button" className="citation" onClick={() => setSource(citation)}>
                <strong>{citation.book}</strong>
                <span>{t.page} {citation.printed_page || citation.pdf_page}</span>
                <span>{citation.quote}</span>
              </button>
            )) : <p className="muted">{t.empty}</p>}
          </aside>
        </div>
        </div>
        <div hidden={section !== "practice"}>
          <ExamDesk accountId={account.id} language={language} subjects={subjects} onSource={setSource} />
        </div>
        {section === "progress" && <ProgressDesk language={language} />}
        </>
      )}
      {source && (
        <section className="viewer panel" aria-label={t.sources}>
          <div className="viewer-title">
            <h2>{source.book}</h2>
            <button type="button" className="secondary" onClick={() => setSource(undefined)}>{t.close}</button>
          </div>
          <div className="pdf-scroll">
            <PdfPane key={`${source.document_id}/${source.pdf_page}`} citation={source} language={language} />
          </div>
        </section>
      )}
    </main>
  );
}
