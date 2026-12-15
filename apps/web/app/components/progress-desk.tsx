"use client";

import { useEffect, useState } from "react";
import { api, type Language } from "../lib/api";
import { bookletCopy } from "./booklet-copy";

type Snapshot = {
  attempts: { id: number; mode: "mcq" | "essay" | "full"; earned: string; possible: string; created_at: string }[];
  topics: { topic_id: number; name: string; accuracy: number; observations: number }[];
};

const copy = {
  en: { title: "Progress", topics: "Topic accuracy", attempts: "Recent attempts", loading: "Loading progress…",
    empty: "Complete a practice session to see your progress.", error: "Progress is unavailable. Open this tab again to retry.",
    questionCount: "scored questions", marks: "marks", mcq: "Multiple choice", essay: "Essay", full: "Full paper" },
  si: { title: "ප්‍රගතිය", topics: "මාතෘකා අනුව නිවැරදිභාවය", attempts: "මෑත උත්සාහයන්",
    loading: "ප්‍රගතිය ලබාගනිමින්…", empty: "ප්‍රගතිය බැලීමට පුහුණු වාරයක් සම්පූර්ණ කරන්න.",
    error: "ප්‍රගතිය ලබාගත නොහැක. නැවත මෙම කවුළුව විවෘත කරන්න.", questionCount: "ඇගයූ ප්‍රශ්න",
    marks: "ලකුණු", mcq: "බහුවරණ", essay: "රචනා", full: "සම්පූර්ණ ප්‍රශ්න පත්‍රය" },
};

export function ProgressDesk({ language, showScope }: { language: Language; showScope: boolean }) {
  const [data, setData] = useState<Snapshot>();
  const [failed, setFailed] = useState(false);
  const t = copy[language];
  useEffect(() => {
    const controller = new AbortController();
    api("/progress", { signal: controller.signal })
      .then(async (response) => {
        if (!response.ok) throw new Error();
        const next = await response.json() as Snapshot;
        if (!controller.signal.aborted) setData(next);
      })
      .catch(() => { if (!controller.signal.aborted) setFailed(true); });
    return () => controller.abort();
  }, []);
  const date = new Intl.DateTimeFormat(language === "si" ? "si-LK" : "en-LK", {
    dateStyle: "medium", timeZone: "Asia/Colombo",
  });
  return (
    <section className="panel">
      <h2>{t.title}</h2>
      {showScope && <p className="muted">{language === "si" ? "සියලු විෂයයන්" : "All subjects"}</p>}
      {failed && <p role="alert" className="error">{t.error}</p>}
      {!data && !failed && <p role="status">{t.loading}</p>}
      {data && !data.attempts.length && <p>{t.empty}</p>}
      {data && <div className="progress-layout">
        {data.topics.length > 0 && <section>
          <h3>{t.topics}</h3>
          <ul>{data.topics.map((topic) => (
            <li key={topic.topic_id}>
              <span>{topic.name}</span>
              <meter min={0} max={1} value={topic.accuracy} aria-label={topic.name} />
              <small>{Math.round(topic.accuracy * 100)}% · {topic.observations} {t.questionCount}</small>
            </li>
          ))}</ul>
        </section>}
        {data.attempts.length > 0 && <section>
          <h3>{t.attempts}</h3>
          <ul>{data.attempts.map((attempt) => (
            <li key={attempt.id}>
              <span>{t[attempt.mode]}</span>
              <strong>{Number(attempt.possible) ? `${Number(attempt.earned)} / ${Number(attempt.possible)} ${t.marks}`
                : bookletCopy[language].ungraded}</strong>
              <small>{date.format(new Date(attempt.created_at))}</small>
            </li>
          ))}</ul>
        </section>}
      </div>}
    </section>
  );
}
