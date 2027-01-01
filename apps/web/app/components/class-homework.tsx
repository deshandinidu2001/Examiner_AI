"use client";

import { useEffect, useState, type FormEvent } from "react";
import type { Language } from "../lib/api";
import type { StaffRequest } from "./staff-portal";
import type { ClassMistake } from "./class-report";
import { classRequest } from "./tuition-desk";

const text = {
  en: { title: "Homework", set: "Set homework", prompt: "Instructions", due: "Due date and time", save: "Save answer", saved: "Saved", failed: "Couldn’t save. Check the due date and try again." },
  si: { title: "ගෙදර වැඩ", set: "ගෙදර වැඩ පවරන්න", prompt: "උපදෙස්", due: "නියමිත වේලාව", save: "පිළිතුර සුරකින්න", saved: "සුරකින ලදී", failed: "සුරැකීමට නොහැකි විය. නියමිත දිනය පරීක්ෂා කරන්න." },
};

export function HomeworkBuilder({ base, mistake, request, language }: {
  base: string; mistake: ClassMistake; request: StaffRequest; language: Language;
}) {
  const t = text[language];
  const [state, setState] = useState<"saving" | "saved" | "failed">();
  async function publish(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    setState("saving");
    try {
      await classRequest(request, base, "POST", { question_id: mistake.question_id, position: mistake.position,
        instruction: data.get("instruction"), due_at: new Date(String(data.get("due"))).toISOString() });
      setState("saved");
    } catch { setState("failed"); }
  }
  return <details><summary>{t.set}</summary><form className="tuition-form" onSubmit={publish}>
    <label>{t.prompt}<textarea name="instruction" required maxLength={1600} /></label>
    <label>{t.due}<input name="due" type="datetime-local" required /></label>
    <button className="primary" disabled={state === "saving" || state === "saved"}>{t.set}</button>
    {state === "saved" && <p role="status">{t.saved}</p>}
    {state === "failed" && <p role="alert">{t.failed}</p>}
  </form></details>;
}

type Homework = { id: number; instruction: string; focus: string; answer: string | null; due_at: string };

export function ClassHomework({ classId, request, language }: { classId: number; request: StaffRequest; language: Language }) {
  const t = text[language];
  const [items, setItems] = useState<Homework[]>([]);
  const [state, setState] = useState<{ id: number; result: "saving" | "saved" | "failed" }>();
  const base = `/classes/${classId}/homework`;
  useEffect(() => {
    let active = true;
    void classRequest<Homework[]>(request, base).then(value => { if (active) setItems(value); })
      .catch(() => { if (active) setState({ id: 0, result: "failed" }); });
    return () => { active = false; };
  }, [request, base]);
  async function save(event: FormEvent<HTMLFormElement>, id: number) {
    event.preventDefault();
    const values = new FormData(event.currentTarget);
    setState({ id, result: "saving" });
    try {
      await classRequest(request, `${base}/${id}`, "POST", { answer: values.get("answer") });
      setState({ id, result: "saved" });
    } catch { setState({ id, result: "failed" }); }
  }
  return <section><h3>{t.title}</h3>{state?.id === 0 && <p role="alert">{t.failed}</p>}
    {items.map(item => <details key={item.id}><summary>{item.focus}</summary>
      <time dateTime={item.due_at}>{new Date(item.due_at).toLocaleString()}</time>
      <p>{item.instruction}</p><form className="tuition-form" onSubmit={event => void save(event, item.id)}>
        <label>{t.save}<textarea name="answer" required maxLength={8000} defaultValue={item.answer ?? ""} /></label>
        <button className="primary" disabled={state?.result === "saving"}>{t.save}</button>
        {state?.id === item.id && state.result !== "saving" && <p role="status">{t[state.result]}</p>}
      </form>
    </details>)}
  </section>;
}
