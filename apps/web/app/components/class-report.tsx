"use client";

import { useEffect, useState } from "react";
import type { Language } from "../lib/api";
import type { StaffRequest } from "./staff-portal";
import { classRequest } from "./tuition-desk";

export type ClassMistake = {
  question_id: number; position: number; number: number; part: string;
  title: string; missed: number; reviewed: number;
};
type Report = { enrolled: number; started: number; submitted: number; mistakes: ClassMistake[] };

export function ClassResults({ classId, assignmentId, language, request, action }: {
  classId: number; assignmentId: number; language: Language; request: StaffRequest;
  action?: (item: ClassMistake) => React.ReactNode;
}) {
  const si = language === "si";
  const [report, setReport] = useState<Report>();
  const [error, setError] = useState(false);
  useEffect(() => {
    let active = true;
    void classRequest<Report>(request, `/classes/${classId}/assignments/${assignmentId}/report`)
      .then(value => { if (active) setReport(value); })
      .catch(() => { if (active) setError(true); });
    return () => { active = false; };
  }, [request, classId, assignmentId]);
  if (error) return <p role="alert">{si ? "පන්ති ප්‍රතිඵල ලබාගත නොහැක." : "Class results couldn’t load."}</p>;
  if (!report) return <p role="status">{si ? "ප්‍රතිඵල ලබාගනිමින්…" : "Loading results…"}</p>;
  return <section className="class-report">
    <dl className="class-metrics">
      <div><dt>{si ? "ලියාපදිංචි" : "Enrolled"}</dt><dd>{report.enrolled}</dd></div>
      <div><dt>{si ? "ආරම්භ කළ" : "Started"}</dt><dd>{report.started}</dd></div>
      <div><dt>{si ? "භාර දුන්" : "Completed"}</dt><dd>{report.submitted}</dd></div>
    </dl>
    <h4>{si ? "වැඩිපුරම මඟ හැරුණු ලකුණු" : "Most missed marking points"}</h4>
    {report.mistakes.length === 0 && <p>{si ? "සමාලෝචනය කළ වැරදි තවම නැත." : "No reviewed mistakes yet."}</p>}
    <ol>{report.mistakes.map(point => <li key={`${point.question_id}/${point.position}`}>
      <p dir="auto"><strong>{point.number}{point.part}</strong> {point.title}</p>
      <label>{point.missed} / {point.reviewed} {si ? "දෙනෙකුට මඟ හැරුණි" : "missed this"}
        <progress max={point.reviewed} value={point.missed} />
      </label>
      {action?.(point)}
    </li>)}</ol>
  </section>;
}
