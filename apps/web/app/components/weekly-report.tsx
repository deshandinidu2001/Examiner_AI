"use client";

import Link from "next/link";
import { useState } from "react";
import { examRequest } from "../lib/exam";
import type { Language } from "../lib/api";

type Topic = { name: string; examined: number; missed: number; current_percent: number; previous_percent: number | null };
type Report = { week_of: string; improved: Topic[]; focus: Topic[]; next_steps: { title: string; href: string; minutes: number }[] };

export function WeeklyReport({ language }: { language: Language }) {
  const si = language === "si";
  const header = si ? "සතිපතා ප්‍රගති වාර්තාව" : "Weekly progress report";
  const improved = si ? "දියුණු වූ මාතෘකා" : "Improved topics";
  const focus = si ? "තව පුහුණු විය යුතු මාතෘකා" : "Topics to revisit";
  const next = si ? "ඊළඟ වැඩ" : "Next study tasks";
  const empty = si ? "තවම දත්ත ප්‍රමාණවත් නැත." : "There’s no activity to show here yet.";
  const [report, setReport] = useState<Report>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function load() {
    setBusy(true);
    setError("");
    try { setReport(await examRequest<Report>("/study-plan/report")); }
    catch (reason) { setError(si ? "වාර්තාව ලබාගත නොහැක." : reason instanceof Error ? reason.message : "Report unavailable."); }
    finally { setBusy(false); }
  }

  function download(value: Report) {
    const lines = [header, value.week_of, "", improved, ...value.improved.map(t => `${t.name} ${t.previous_percent}% → ${t.current_percent}%`),
      "", focus, ...value.focus.map(t => `${t.name} ${t.missed}/${t.examined}`), "", next,
      ...value.next_steps.map(t => `${t.title} (${t.minutes} min)`)];
    const url = URL.createObjectURL(new Blob([lines.join("\n")], { type: "text/plain;charset=utf-8" }));
    const link = document.createElement("a");
    link.href = url;
    link.download = `examiner-progress-${value.week_of}.txt`;
    link.click();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  return <section className="class-report">
    <h2>{header}</h2>
    <button type="button" className="secondary" disabled={busy} onClick={() => void load()}>{si ? "වාර්තාව විවෘත කරන්න" : "Open report"}</button>
    {error && <p role="alert">{error} <Link href="/subscription">Plus</Link></p>}
    {report && <>
      <p><time dateTime={report.week_of}>{report.week_of}</time></p>
      <h3>{improved}</h3>{report.improved.length ? <ul>{report.improved.map(item => <li key={item.name}>{item.name} · {item.previous_percent}% → {item.current_percent}%</li>)}</ul> : <p>{empty}</p>}
      <h3>{focus}</h3>{report.focus.length ? <ul>{report.focus.map(item => <li key={item.name}>{item.name} · {item.missed} / {item.examined}</li>)}</ul> : <p>{empty}</p>}
      <h3>{next}</h3>{report.next_steps.length ? <ol>{report.next_steps.map((item, index) => <li key={index}><Link href={item.href}>{item.title}</Link> · {item.minutes} {si ? "මිනිත්තු" : "min"}</li>)}</ol> : <p>{empty}</p>}
      <button className="secondary" type="button" onClick={() => download(report)}>{si ? "බෙදාගැනීමට බාගන්න" : "Download report to share"}</button>
    </>}
  </section>;
}
