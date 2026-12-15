"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { api, events, type Citation, type Language, type Subject } from "../lib/api";
import type { TextbookReference, Topic } from "../lib/exam";
import { ModelPicker, type ModelSelection } from "./model-picker";
import { VoiceButton } from "./voice-button";

type StoredTurn = { question: string; answer: string; citations?: Citation[] };
type Turn = {
  id: string;
  question: string;
  answer: string;
  citations: Citation[];
  subject?: string;
  error?: string;
};

const copy = {
  en: {
    title: "Study desk", newChat: "New conversation", prompt: "What are you studying today?",
    intro: "Ask a question from your textbook or choose a subject to narrow the search.",
    question: "Your question", placeholder: "Ask in Sinhala, Singlish, or English…", subject: "Subject", all: "All subjects",
    topic: "Topic", allTopics: "All topics", tutor: "Tutor mode", send: "Send question",
    searching: "Searching textbooks…", sources: "Textbook sources", open: "Browse library",
    empty: "Open the exact textbook page when a reply includes a source.",
    page: "Page", quota: "You’ve used today’s study requests.",
    unavailable: "The study desk couldn’t answer. Try sending your question again.",
    conversation: "Study conversation", you: "You", retry: "Use this question",
  },
  si: {
    title: "අධ්‍යයන කවුළුව", newChat: "නව සංවාදයක්", prompt: "අද ඔබ ඉගෙන ගන්නේ කුමක්ද?",
    intro: "පෙළපොත ගැන ප්‍රශ්නයක් අසන්න. සෙවුම සීමා කිරීමට විෂයක් තෝරන්න.",
    question: "ඔබේ ප්‍රශ්නය", placeholder: "සිංහලෙන්, Singlish හෝ ඉංග්‍රීසියෙන් අසන්න…", subject: "විෂය", all: "සියලු විෂයයන්",
    topic: "මාතෘකාව", allTopics: "සියලු මාතෘකා", tutor: "උපකාරක ගුරු ප්‍රකාරය", send: "ප්‍රශ්නය යවන්න",
    searching: "පෙළපොත් සොයමින්…", sources: "පෙළපොත් මූලාශ්‍ර", open: "පුස්තකාලයට යන්න",
    empty: "පිළිතුරේ මූලාශ්‍රයක් තිබේ නම් අදාළ පෙළපොත් පිටුව විවෘත කරන්න.",
    page: "පිටුව", quota: "අද අධ්‍යයන ඉල්ලීම් සීමාව අවසන්.",
    unavailable: "පිළිතුර ලබාගත නොහැක. ප්‍රශ්නය නැවත යවන්න.",
    conversation: "අධ්‍යයන සංවාදය", you: "ඔබ", retry: "මෙම ප්‍රශ්නය භාවිත කරන්න",
  },
};

function pageLabel(source: Citation, label: string) {
  return `${label} ${source.printed_page || source.pdf_page}`;
}

export function StudyDesk({
  accountId, language, subjects, initialSubject, active, voiceEnabled, modelSelection, onSource, onLibrary,
}: {
  accountId: number;
  language: Language;
  subjects: Subject[];
  initialSubject?: string;
  active: boolean;
  voiceEnabled: boolean;
  modelSelection: ModelSelection;
  onSource: (source: TextbookReference) => void;
  onLibrary: () => void;
}) {
  const [turns, setTurns] = useState<Turn[]>([]);
  const [question, setQuestion] = useState("");
  const [subject, setSubject] = useState(initialSubject ?? "");
  const [topics, setTopics] = useState<Topic[]>([]);
  const [topic, setTopic] = useState<number>();
  const [tutor, setTutor] = useState(false);
  const [pending, setPending] = useState<string>();
  const [voiceActive, setVoiceActive] = useState(false);
  const voiceTurn = useRef<string>(null);
  const scroll = useRef<HTMLDivElement>(null);
  const follow = useRef(true);
  const editor = useRef<HTMLTextAreaElement>(null);
  const request = useRef<AbortController>(null);
  const storageKey = `examiner.chat.${accountId}` + (initialSubject ? "." + initialSubject : "");
  const t = copy[language];
  const selected = subjects.find((item) => item.slug === subject);
  const latestSources = turns.at(-1)?.citations ?? [];

  useEffect(() => {
    const identifier = sessionStorage.getItem(storageKey);
    if (!identifier) return;
    const controller = new AbortController();
    api(`/study/history/${identifier}`, { signal: controller.signal })
      .then(async (response) => {
        if (!response.ok) return;
        const history = await response.json() as { turns: StoredTurn[] };
        if (controller.signal.aborted || sessionStorage.getItem(storageKey) !== identifier) return;
        setTurns((current) => current.length ? current : history.turns.map((item) => ({
          ...item, id: crypto.randomUUID(), citations: item.citations ?? [],
        })));
      })
      .catch(() => undefined);
    return () => controller.abort();
  }, [storageKey]);

  useEffect(() => () => request.current?.abort(), []);

  const subjectId = selected?.id;
  useEffect(() => {
    if (!subjectId) return;
    const controller = new AbortController();
    api(`/exam/topics?subject_id=${subjectId}`, { signal: controller.signal })
      .then(async (response) => {
        if (response.ok && !controller.signal.aborted) setTopics(await response.json() as Topic[]);
      })
      .catch(() => undefined);
    return () => controller.abort();
  }, [subjectId]);

  useEffect(() => {
    if (active && follow.current && scroll.current) scroll.current.scrollTop = scroll.current.scrollHeight;
  }, [active, turns, pending]);

  function addTurn(text: string) {
    const id = crypto.randomUUID();
    follow.current = true;
    setTurns((current) => [...current, {
      id, question: text, answer: "", citations: [],
      subject: selected && (language === "si" ? selected.name_si : selected.name_en),
    }]);
    return id;
  }

  function updateTurn(id: string | null, update: (item: Turn) => Turn) {
    if (id) setTurns((current) => current.map((item) => item.id === id ? update(item) : item));
  }

  async function ask(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const text = question.trim().normalize("NFC");
    if (text.length < 3 || request.current || voiceActive) return;
    const controller = new AbortController();
    request.current = controller;
    const id = addTurn(text);
    setQuestion("");
    setPending(id);
    const fail = (message: string) => updateTurn(id, (item) => ({ ...item, error: message }));
    try {
      const identifier = sessionStorage.getItem(storageKey) || crypto.randomUUID();
      sessionStorage.setItem(storageKey, identifier);
      const response = await api(tutor ? "/agent/chat" : "/ask", {
        method: "POST", signal: controller.signal,
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          question: text, subject: subject || null, topic_id: topic ?? null, model: modelSelection.value,
          conversation_id: identifier, ...(tutor ? { subject_id: selected?.id } : {}),
        }),
      });
      if (response.status === 429) {
        fail(t.quota);
        return;
      }
      let completed = false;
      for await (const frame of events(response)) {
        const data = frame.data as { text?: string; items?: Citation[] };
        if (frame.name === "delta" && data.text) {
          const delta = data.text;
          updateTurn(id, (item) => ({ ...item, answer: item.answer + delta }));
        } else if (frame.name === "citations" && data.items) {
          const citations = data.items;
          updateTurn(id, (item) => ({ ...item, citations }));
        } else if (frame.name === "done") {
          completed = true;
        }
      }
      if (!completed) fail(t.unavailable);
    } catch {
      if (!controller.signal.aborted) fail(t.unavailable);
    } finally {
      request.current = null;
      if (!controller.signal.aborted) setPending(undefined);
    }
  }

  function newChat() {
    sessionStorage.removeItem(storageKey);
    setTurns([]);
    setQuestion("");
    editor.current?.focus();
  }

  return <div className="study-layout" hidden={!active}>
    <section className="study-main">
      <header className="study-heading">
        <h2>{t.title}</h2>
        <button className="secondary" type="button" disabled={!!pending || voiceActive} onClick={newChat}>
          <span aria-hidden="true">+</span> {t.newChat}
        </button>
      </header>
      <div ref={scroll} className="chat-log" aria-label={t.conversation} onScroll={(event) => {
        const view = event.currentTarget;
        follow.current = view.scrollHeight - view.clientHeight - view.scrollTop < 80;
      }}>
        {turns.length === 0 && <div className="chat-intro">
          <span className="brand-icon" aria-hidden="true"><span /><span /></span>
          <h3>{t.prompt}</h3>
          <p className="muted">{t.intro}</p>
        </div>}
        {turns.map((item) => <article key={item.id} className="chat-turn">
          <div className="chat-question">
            <span className="sr-only">{t.you}</span>
            {item.subject && <small>{item.subject}</small>}
            <p>{item.question}</p>
          </div>
          <div className="chat-reply">
            <span className="brand-icon" aria-hidden="true"><span /><span /></span>
            <div className="chat-reply-content">
              <span className="sr-only">Examiner AI</span>
              {item.answer && <p>{item.answer}</p>}
              {pending === item.id && !item.answer &&
                <p className="chat-wait" role="status">{t.searching}</p>}
              {item.error && <>
                <p className="error" role="alert">{item.error}</p>
                <button type="button" className="retry-question" onClick={() => {
                  setQuestion(item.question); editor.current?.focus();
                }}>{t.retry}</button>
              </>}
              {!!item.citations.length && <div className="chat-citations">
                {item.citations.map((entry) => <button type="button" key={entry.chunk_id}
                  onClick={() => onSource(entry)}>{entry.book} · {pageLabel(entry, t.page)}</button>)}
              </div>}
            </div>
          </div>
        </article>)}
      </div>
      <form className="chat-composer" onSubmit={ask}>
        <label className="sr-only" htmlFor="chat-question">{t.question}</label>
        <textarea id="chat-question" ref={editor} value={question} rows={2} maxLength={900}
          placeholder={t.placeholder} onChange={(event) => setQuestion(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
              event.preventDefault();
              event.currentTarget.form?.requestSubmit();
            }
          }} />
        <div className="composer-toolbar">
          <label className="compact-select"><span className="sr-only">{t.subject}</span>
            <select value={subject} onChange={(event) => {
              setSubject(event.target.value); setTopic(undefined); setTopics([]);
            }}>
              {!initialSubject && <option value="">{t.all}</option>}
              {subjects.map((item) => <option key={item.id} value={item.slug}>
                {language === "si" ? item.name_si : item.name_en}
              </option>)}
            </select>
          </label>
          {topics.length > 0 && <label className="compact-select composer-topic">
            <span className="sr-only">{t.topic}</span>
            <select value={topic ?? ""} onChange={(event) => setTopic(Number(event.target.value) || undefined)}>
              <option value="">{t.allTopics}</option>
              {topics.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
            </select>
          </label>}
          <ModelPicker selection={modelSelection} language={language} />
          <label className="composer-toggle"><input type="checkbox" checked={tutor}
            onChange={(event) => setTutor(event.target.checked)} /> {t.tutor}</label>
          <button type="submit" className="primary send-button" aria-label={t.send} title={t.send}
            disabled={!!pending || voiceActive || question.trim().length < 3}>
            <span aria-hidden="true">↑</span>
          </button>
        </div>
      </form>
      {voiceEnabled && active && <VoiceButton key={`${language}/${subject}/${topic ?? ""}`}
        language={language} subject={subject} topic={topic} disabled={!!pending}
        onActive={setVoiceActive} onSpeech={() => { voiceTurn.current = null; }}
        onTranscript={(text) => { if (text.trim()) voiceTurn.current = addTurn(text); }}
        onDelta={(text) => updateTurn(voiceTurn.current, (item) => ({ ...item, answer: item.answer + text }))}
        onCitations={(citations) => updateTurn(voiceTurn.current, (item) => ({ ...item, citations }))} />}
    </section>
    <aside className="source-list">
      <h2>{t.sources}</h2>
      {latestSources.length ? latestSources.map((entry) => (
        <button key={entry.chunk_id} type="button" className="citation" onClick={() => onSource(entry)}>
          <strong>{entry.book}</strong>
          <span>{pageLabel(entry, t.page)}</span>
          <span>{entry.quote}</span>
        </button>
      )) : <p className="muted source-empty">{t.empty}</p>}
      <button className="secondary library-shortcut" type="button" onClick={onLibrary}>{t.open}</button>
    </aside>
  </div>;
}
