"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";
import type { Language } from "../lib/api";
import type { StaffRequest } from "./staff-portal";
import { classRequest, type ClassCard } from "./tuition-desk";

export type Assignment = { id: number; title: string; due_at: string; session_id: number | null; status: string | null };
type Paper = { id: number; subject_id: number; year: number; type: "essay" | "mcq" };

export function ClassAssignments({ room, request, language, openExam, reports }: {
  room: ClassCard; request: StaffRequest; language: Language;
  openExam?: (id: number) => Promise<void>; reports?: (task: Assignment) => React.ReactNode;
}) {
  const si = language === "si";
  const path = `/classes/${room.id}/assignments`;
  const [tasks, setTasks] = useState<Assignment[]>([]);
  const [papers, setPapers] = useState<Paper[]>([]);
  const [error, setError] = useState(false);
  const [busy, setBusy] = useState(false);
  const [selected, setSelected] = useState<number>();
  const load = useCallback(() => classRequest<Assignment[]>(request, path), [path, request]);

  useEffect(() => {
    let active = true;
    void load().then(value => { if (active) setTasks(value); }).catch(() => { if (active) setError(true); });
    if (!openExam) void request("/exam/papers").then(async response => {
      if (!response.ok) throw new Error();
      const values: Paper[] = await response.json();
      if (active) setPapers(values.filter(paper => paper.subject_id === room.subject_id));
    }).catch(() => { if (active) setError(true); });
    return () => { active = false; };
  }, [load, openExam, request, room.subject_id]);

  async function publish(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const values = new FormData(form);
    setBusy(true);
    setError(false);
    try {
      await classRequest(request, path, "POST", { title: values.get("title"),
        paper_id: Number(values.get("paper")), due_at: new Date(String(values.get("due"))).toISOString() });
      setTasks(await load());
      form.reset();
    } catch { setError(true); }
    finally { setBusy(false); }
  }

  async function start(task: Assignment) {
    if (!openExam || busy) return;
    setError(false);
    setBusy(true);
    try {
      const id = task.session_id ?? (await classRequest<{ id: number }>(request, `${path}/${task.id}/start`, "POST")).id;
      await openExam(id);
    } catch { setError(true); }
    finally { setBusy(false); }
  }

  return <section className="class-assignments">
    <h3>{si ? "පැවරුම්" : "Assignments"}</h3>
    {!openExam && <form className="tuition-form" onSubmit={publish}>
      <label>{si ? "පැවරුමේ නම" : "Assignment title"}<input name="title" required maxLength={120} /></label>
      <label>{si ? "ප්‍රශ්න පත්‍රය" : "Paper"}<select name="paper" required defaultValue="">
        <option value="">{si ? "පත්‍රයක් තෝරන්න" : "Select a paper"}</option>
        {papers.map(paper => <option key={paper.id} value={paper.id}>{paper.year} · {paper.type.toUpperCase()}</option>)}
      </select></label>
      <label>{si ? "නියමිත වේලාව" : "Due date and time"}<input type="datetime-local" name="due" required /></label>
      <button className="primary" disabled={busy || !papers.length}>{si ? "පත්‍රය පවරන්න" : "Assign paper"}</button>
    </form>}
    {error && <p role="alert">{si ? "පැවරුම ලබාගත නොහැක." : "The assignment request failed. Check the paper and due date."}</p>}
    {!tasks.length && <p>{si ? "තවම පැවරුම් නැත." : "No assignments yet."}</p>}
    <ul>{tasks.map(task => <li key={task.id}>
      <strong>{task.title}</strong> <time dateTime={task.due_at}>{new Date(task.due_at).toLocaleString(language === "si" ? "si-LK" : "en-LK")}</time>
      {openExam ? <button className="secondary" disabled={busy} onClick={() => void start(task)}>{task.session_id
        ? si ? "පිළිතුරු විවෘත කරන්න" : "Open attempt" : si ? "අරඹන්න" : "Start assignment"}</button> : reports && <button type="button" className="secondary"
        aria-expanded={task.id === selected} onClick={() => setSelected(task.id === selected ? undefined : task.id)}>{si ? "පන්ති ප්‍රතිඵල" : "Class results"}</button>}
      {task.id === selected && reports?.(task)}
    </li>)}</ul>
  </section>;
}
