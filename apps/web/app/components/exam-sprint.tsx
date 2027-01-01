"use client";

import Link from "next/link";
import { useState } from "react";
import type { Language } from "../lib/api";
import { examRequest } from "../lib/exam";

type Sprint = { first_day: string; last_day: string; exam_date: string; minutes: number; unscheduled: number;
  tasks: { key: string; title: string; href: string; minutes: number; scheduled_for: string; completed_at: string | null }[] };

export function ExamSprint({ language }: { language: Language }) {
  const si = language === "si";
  const [sprint, setSprint] = useState<Sprint>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function build(days: 30 | 60) {
    setBusy(true);
    setError("");
    try { setSprint(await examRequest<Sprint>("/study-plan/sprint", "POST", { days })); }
    catch (reason) { setError(si ? "විභාග සැලැස්ම ලබාගත නොහැක." : reason instanceof Error ? reason.message : "The sprint couldn’t load."); }
    finally { setBusy(false); }
  }
  return <section className="class-report">
    <h2>{si ? "විභාග සූදානම් සැලැස්ම" : "Exam Sprint"}</h2>
    <Link href="/study-plan">{si ? "විභාග දිනය හා අධ්‍යයන වේලාව සකසන්න" : "Set your exam date and study time"}</Link>
    <div className="tuition-actions">{([30, 60] as const).map(days => <button key={days} className="secondary" disabled={busy}
      onClick={() => void build(days)}>{si ? `දින ${days}` : `${days} days`}</button>)}</div>
    {error && <p role="alert">{error} <Link href="/subscription">Plus</Link></p>}
    {sprint && <><p>{sprint.first_day} – {sprint.last_day} · {sprint.minutes} {si ? "මිනිත්තු" : "minutes"}</p>
      {!!sprint.unscheduled && <p>{sprint.unscheduled} {si ? "වැඩ තවම සැලසුම් කර නැත" : "tasks could not fit before the exam"}</p>}
      <ol>{sprint.tasks.map(task => <li key={task.key}><time dateTime={task.scheduled_for}>{task.scheduled_for}</time> {task.completed_at
        ? <s>{task.title}</s> : <Link href={task.href}>{task.title}</Link>} · {task.minutes} {si ? "මිනිත්තු" : "min"}</li>)}</ol>
    </>}
  </section>;
}

export function WeeklyMock({ language, openExam }: { language: Language; openExam: (id: number) => Promise<void> }) {
  const si = language === "si";
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function start() {
    setBusy(true);
    setError("");
    try { await openExam((await examRequest<{ id: number }>("/study-plan/mock", "POST")).id); }
    catch (reason) { setError(si ? "ආදර්ශ පත්‍රය ලබාගත නොහැක." : reason instanceof Error ? reason.message : "Mock unavailable."); }
    finally { setBusy(false); }
  }
  return <section className="class-report"><h2>{si ? "සතිපතා ආදර්ශ පත්‍රය" : "Weekly timed mock"}</h2>
    <button className="secondary" type="button" disabled={busy} onClick={() => void start()}>{si ? "ආදර්ශ පත්‍රය විවෘත කරන්න" : "Open weekly mock"}</button>
    {error && <p role="alert">{error} <Link href="/subscription">Plus</Link></p>}
  </section>;
}
