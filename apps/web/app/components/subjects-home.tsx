import { ArrowUpRight, Clock3, Play } from "lucide-react";
import { useEffect, useState } from "react";
import { api, type Language, type Subject } from "../lib/api";
import type { ExamMode, Paper } from "../lib/exam";
import { examCopy } from "./exam-copy";
import { SubjectSketch } from "./subject-sketch";

const copy = {
  en: {
    loading: "Loading subjects…", empty: "No subjects have been added yet.",
    failed: "Couldn’t load subjects.", retry: "Try again", latest: "Latest paper",
    resume: "Resume practice", opening: "Opening…", check: "Couldn’t check for unfinished practice.",
    failedResume: "Couldn’t open this session. Try again.",
  },
  si: {
    loading: "විෂයයන් ලබා ගනිමින්…", empty: "තවම විෂයයන් එක් කර නැත.",
    failed: "විෂයයන් ලබාගත නොහැකි විය.", retry: "නැවත උත්සාහ කරන්න", latest: "නවතම ප්‍රශ්න පත්‍රය",
    resume: "පුහුණුව දිගටම කරන්න", opening: "විවෘත කරමින්…",
    check: "අවසන් නොකළ පුහුණුවීම් පරීක්ෂා කළ නොහැකි විය.",
    failedResume: "මෙම සැසිය විවෘත කළ නොහැකි විය. නැවත උත්සාහ කරන්න.",
  },
};

type SessionSummary = {
  id: number;
  mode: ExamMode;
  subject_id: number;
  year: number | null;
  remaining_seconds: number;
};

type HomeProps = {
  title: string;
  language: Language;
  accountId: number;
  subjects: Subject[];
  catalogue: "loading" | "ready" | "failed";
  retry: () => void;
  openSubject: (slug: string) => void;
  resume: (id: number) => Promise<void>;
};

function ResumePractice({ accountId, language, subjects, resume }: Pick<HomeProps,
  "accountId" | "language" | "subjects" | "resume">) {
  const [session, setSession] = useState<SessionSummary>();
  const [status, setStatus] = useState<"idle" | "opening" | "failed" | "unavailable">("idle");
  const [request, setRequest] = useState(0);
  const t = copy[language];

  useEffect(() => {
    const controller = new AbortController();
    let timeout: number;
    const preferred = localStorage.getItem(`examiner.session.${accountId}`);
    const query = preferred && /^\d+$/.test(preferred) ? "?preferred=" + preferred : "";
    function refresh() {
      setRequest((value) => value + 1);
    }
    api("/exam/resume" + query, { signal: controller.signal })
      .then(async (response) => {
        if (!response.ok) throw new Error();
        const current: SessionSummary | null = await response.json();
        if (controller.signal.aborted) return;
        setSession(current?.id ? current : undefined);
        setStatus("idle");
        if (current?.id) timeout = window.setTimeout(refresh, current.remaining_seconds * 1000);
      }).catch(() => { if (!controller.signal.aborted) setStatus("unavailable"); });
    window.addEventListener("focus", refresh);
    return () => {
      window.removeEventListener("focus", refresh);
      window.clearTimeout(timeout);
      controller.abort();
    };
  }, [accountId, request]);

  if (status === "unavailable") return <div className="catalogue-message" role="alert">
    {t.check}<button className="secondary" onClick={() => setRequest(request + 1)}>{t.retry}</button>
  </div>;
  if (!session) return null;
  const subject = subjects.find((item) => item.id === session.subject_id);
  const name = language === "si" ? subject?.name_si : subject?.name_en;
  return <>
    <button className="resume-practice" disabled={status === "opening"} onClick={async () => {
      setStatus("opening");
      try {
        await resume(session.id);
      } catch {
        setStatus("failed");
      }
    }}>
      <Clock3 size={21} aria-hidden="true" />
      <span>{[name, session.year, examCopy[language][session.mode]].filter(Boolean).join(" · ")}</span>
      <strong><Play size={16} aria-hidden="true" />{status === "opening" ? t.opening : t.resume}</strong>
    </button>
    {status === "failed" && <p role="alert" className="error">{t.failedResume}</p>}
  </>;
}

export function SubjectsHome({ title, language, subjects, catalogue, retry, openSubject,
  accountId, resume }: HomeProps) {
  const [years, setYears] = useState(new Map<number, number>());
  const t = copy[language];
  useEffect(() => {
    const controller = new AbortController();
    api("/exam/papers", { signal: controller.signal }).then(async (response) => {
      if (!response.ok) return;
      const papers: Paper[] = await response.json();
      const latest = new Map<number, number>();
      for (const paper of papers) {
        if (paper.year > (latest.get(paper.subject_id) ?? 0)) latest.set(paper.subject_id, paper.year);
      }
      if (!controller.signal.aborted) setYears(latest);
    }).catch(() => { /* Paper years are optional. The catalogue stays usable. */ });
    return () => controller.abort();
  }, []);

  return <section className="subjects-home" aria-labelledby="subjects-title">
    <h2 id="subjects-title">{title}</h2>
    <ResumePractice accountId={accountId} language={language} subjects={subjects} resume={resume} />
    {catalogue === "loading" && <p role="status">{t.loading}</p>}
    {catalogue === "failed" && <div className="catalogue-message" role="alert">
      {t.failed}<button className="secondary" onClick={retry}>{t.retry}</button>
    </div>}
    {catalogue === "ready" && (subjects.length === 0 ? <p role="status">{t.empty}</p> :
      <ul className="subject-shelf">
        {subjects.map((subject) => {
          const name = language === "si" ? subject.name_si : subject.name_en;
          const year = years.get(subject.id);
          return <li key={subject.id}>
            <button className="subject-cover" onClick={() => openSubject(subject.slug)}>
              <span className="subject-plate"><SubjectSketch slug={subject.slug} /></span>
              <span className="subject-caption">
                <span><strong>{name}</strong>{year && <small>{t.latest} · {year}</small>}</span>
                <ArrowUpRight aria-hidden="true" size={22} />
              </span>
            </button>
          </li>;
        })}
      </ul>)}
  </section>;
}
