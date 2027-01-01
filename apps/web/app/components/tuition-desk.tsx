"use client";

import { Copy, UsersRound } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import type { Language, Subject } from "../lib/api";
import type { StaffRequest } from "./staff-portal";

export type ClassCard = { id: number; title: string; subject_id: number; members: number; join_code: string | null };

const labels = {
  en: { title: "My classes", create: "Create class", name: "Class name", subject: "Subject", code: "Class code",
    join: "Join class", leave: "Leave class", rotate: "New code", close: "Close code", copy: "Copy code", copied: "Code copied",
    students: "Students", empty: "No classes yet.", failed: "The class request failed. Check the details and try again.",
    loading: "Loading classes…" },
  si: { title: "මගේ පන්ති", create: "පන්තියක් සාදන්න", name: "පන්තියේ නම", subject: "විෂය", code: "පන්ති කේතය",
    join: "පන්තියට එක්වන්න", leave: "පන්තියෙන් ඉවත් වන්න", rotate: "නව කේතයක්", close: "කේතය වසන්න",
    copy: "කේතය පිටපත් කරන්න", copied: "කේතය පිටපත් කළා", students: "සිසුන්", empty: "තවම පන්ති නැත.",
    failed: "පන්ති ඉල්ලීම සම්පූර්ණ කළ නොහැක. තොරතුරු පරීක්ෂා කර යළි උත්සාහ කරන්න.", loading: "පන්ති ලබාගනිමින්…" },
};

export async function classRequest<T>(request: StaffRequest, path: string, method = "GET", value?: object): Promise<T> {
  const result = await request(`/tuition${path}`, {
    method, headers: value ? { "Content-Type": "application/json" } : undefined,
    body: value ? JSON.stringify(value) : undefined,
  });
  if (!result.ok) throw new Error(String(result.status));
  return result.status === 204 ? undefined as T : await result.json() as T;
}

export function TuitionDesk({ language, teacher, request, subjects, children }: {
  language: Language; teacher?: boolean; request: StaffRequest; subjects: Subject[];
  children?: (room: ClassCard) => React.ReactNode;
}) {
  const t = labels[language];
  const [rooms, setRooms] = useState<ClassCard[] | null>(null);
  const [status, setStatus] = useState("");
  const [busy, setBusy] = useState(false);
  const [chosen, setChosen] = useState<number>();

  useEffect(() => {
    let active = true;
    void classRequest<ClassCard[]>(request, "/classes").then(items => { if (active) setRooms(items); })
      .catch(() => { if (active) setStatus("failed"); });
    return () => { active = false; };
  }, [request]);

  async function change(path: string, method: "POST" | "PUT", payload?: object) {
    if (busy) return false;
    setBusy(true);
    setStatus("");
    try {
      await classRequest(request, path, method, payload);
      setRooms(await classRequest(request, "/classes"));
      return true;
    } catch { setStatus("failed"); return false; }
    finally { setBusy(false); }
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    const ok = teacher
      ? await change("/classes", "POST", { title: data.get("title"), subject_id: Number(data.get("subject")) })
      : await change("/join", "POST", { code: data.get("code") });
    if (ok) form.reset();
  }

  return <section className="staff-content tuition-desk">
    <h1>{t.title}</h1>
    <form className="tuition-form" onSubmit={submit}>
      {teacher ? <>
        <label>{t.name}<input name="title" required maxLength={120} /></label>
        <label>{t.subject}<select name="subject" required defaultValue=""><option value="">{t.subject}</option>
          {subjects.map(subject => <option key={subject.id} value={subject.id}>{language === "si" ? subject.name_si : subject.name_en}</option>)}
        </select></label>
      </> : <label>{t.code}<input name="code" required minLength={12} maxLength={12} pattern="[0-9a-fA-F]{12}" autoCapitalize="characters" /></label>}
      <button className="primary" disabled={busy}>{teacher ? t.create : t.join}</button>
    </form>
    {status === "failed" && <p role="alert">{t.failed}</p>}
    {status === "copied" && <p role="status">{t.copied}</p>}
    {!rooms && !status && <p role="status">{t.loading}</p>}
    {rooms?.length === 0 && <p>{t.empty}</p>}
    <div className="tuition-rooms">{rooms?.map(room => <article key={room.id}>
      <h2><button type="button" className="quiet" aria-expanded={chosen === room.id} onClick={() => setChosen(chosen === room.id ? undefined : room.id)}>{room.title}</button></h2>
      <p><UsersRound size={16} aria-hidden="true" /> {t.students} {room.members}</p>
      <div className="tuition-actions">
        {teacher ? <>
          {room.join_code && <><code>{room.join_code}</code><button type="button" className="secondary" onClick={() => {
            void navigator.clipboard.writeText(room.join_code ?? "").then(() => setStatus("copied")).catch(() => setStatus("failed"));
          }}><Copy size={16} aria-hidden="true" /> {t.copy}</button></>}
          <button type="button" className="secondary" disabled={busy} onClick={() => void change(`/classes/${room.id}/code`, "PUT", { enabled: true })}>{t.rotate}</button>
          {room.join_code && <button type="button" className="secondary" disabled={busy} onClick={() => void change(`/classes/${room.id}/code`, "PUT", { enabled: false })}>{t.close}</button>}
        </> : <button type="button" className="secondary" disabled={busy} onClick={() => void change(`/classes/${room.id}/leave`, "POST")}>{t.leave}</button>}
      </div>
      {chosen === room.id && children?.(room)}
    </article>)}</div>
  </section>;
}
