"use client";

import Link from "next/link";
import { ArrowLeft, Eye, EyeOff, School, ShieldCheck } from "lucide-react";
import { useCallback, useEffect, useRef, useState, type ComponentType, type FormEvent } from "react";
import type { AccountSession, Language } from "../lib/api";
import { LanguagePicker } from "./app-header";
import { Sketch } from "./choice";

export type StaffRole = "teacher" | "admin";
export type StaffRequest = (path: string, init?: RequestInit) => Promise<Response>;

const copy = {
  en: {
    teacher: "Tuition classroom", admin: "Platform administration", student: "Student sign-in",
    teacherIntro: "Assign papers and see where your class needs help.",
    adminIntro: "Manage the subjects, papers, and lessons students use.",
    email: "Staff email", password: "Password", signIn: "Sign in", signOut: "Sign out",
    show: "Show password", hide: "Hide password", loading: "Checking session…",
    rejected: "Check your credentials and sign-in page.", unavailable: "Unable to connect. Try again.",
    open: "Open workspace",
  },
  si: {
    teacher: "උපකාරක පන්තිය", admin: "පද්ධති පරිපාලනය", student: "ශිෂ්‍ය පිවිසුම",
    teacherIntro: "ප්‍රශ්න පත්‍ර පවරා ඔබේ පන්තියට උපකාර අවශ්‍ය කරුණු හඳුනාගන්න.",
    adminIntro: "සිසුන් භාවිත කරන විෂයයන්, ප්‍රශ්න පත්‍ර හා පාඩම් කළමනාකරණය කරන්න.",
    email: "කාර්ය මණ්ඩල විද්‍යුත් තැපෑල", password: "මුරපදය", signIn: "පිවිසෙන්න", signOut: "ඉවත් වන්න",
    show: "මුරපදය පෙන්වන්න", hide: "මුරපදය සඟවන්න", loading: "පිවිසුම පරීක්ෂා කරමින්…",
    rejected: "පිවිසුම් තොරතුරු සහ පිවිසුම් පිටුව පරීක්ෂා කරන්න.", unavailable: "සම්බන්ධ විය නොහැක. නැවත උත්සාහ කරන්න.",
    open: "වැඩබිම විවෘත කරන්න",
  },
};

export function StaffPortal({ role, workspace: Workspace }: {
  role: StaffRole;
  workspace?: ComponentType<{ language: Language; request: StaffRequest }>;
}) {
  const [session, setSession] = useState<AccountSession | null>(null);
  const [language, setLanguage] = useState<Language>("en");
  const [ready, setReady] = useState(false);
  const [busy, setBusy] = useState(false);
  const [visible, setVisible] = useState(false);
  const [error, setError] = useState<"rejected" | "unavailable">();
  const current = useRef<AccountSession | null>(null);
  const refresh = useRef<Promise<AccountSession | null> | null>(null);
  const endpoint = `/api/auth/${role}`;
  const t = copy[language];
  const Icon = role === "teacher" ? School : ShieldCheck;

  const restore = useCallback(() => {
    if (!refresh.current) {
      refresh.current = fetch(`${endpoint}/refresh`, { method: "POST" }).then(async response => {
        const value: AccountSession | null = response.ok ? await response.json() : null;
        current.current = value?.account.role === role ? value : null;
        setSession(current.current);
        return current.current;
      }).finally(() => { refresh.current = null; });
    }
    return refresh.current;
  }, [endpoint, role]);

  useEffect(() => {
    void restore().then(value => { if (value) setLanguage(value.account.preferred_language); })
      .catch(() => setError("unavailable")).finally(() => setReady(true));
  }, [restore]);

  const request: StaffRequest = useCallback(async (path, options) => {
    const send = (value: AccountSession) => {
      const headers = new Headers(options?.headers);
      headers.set("Authorization", `Bearer ${value.access_token}`);
      return fetch(`/api${path}`, { ...options, headers });
    };
    const value = current.current;
    if (!value) return new Response(null, { status: 401 });
    const first = await send(value);
    if (first.status !== 401) return first;
    const updated = current.current !== value ? current.current : await restore();
    return updated ? send(updated) : first;
  }, [restore]);

  async function signIn(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    const fields = new FormData(event.currentTarget);
    setBusy(true);
    setError(undefined);
    try {
      const response = await fetch(`${endpoint}/login`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email: fields.get("email"), password: fields.get("password") }),
      });
      if (!response.ok) { setError(response.status >= 500 ? "unavailable" : "rejected"); return; }
      const value: AccountSession = await response.json();
      if (value.account.role !== role) { setError("rejected"); return; }
      current.current = value;
      setSession(value);
      setVisible(false);
    } catch { setError("unavailable"); }
    finally { setBusy(false); }
  }

  async function signOut() {
    setBusy(true);
    setError(undefined);
    try {
      if (refresh.current) await refresh.current;
      const response = await fetch(`${endpoint}/logout`, { method: "POST" });
      if (!response.ok) throw new Error();
      current.current = null;
      setSession(null);
    } catch { setError("unavailable"); }
    finally { setBusy(false); }
  }

  return <main lang={language} className={`staff-portal staff-${role}`}>
    <header className="staff-header">
      <Link href="/login"><ArrowLeft size={18} />{t.student}</Link>
      <div><LanguagePicker language={language} onChange={setLanguage} />
        {session && <button type="button" className="secondary" onClick={() => void signOut()} disabled={busy}>{t.signOut}</button>}
      </div>
    </header>
    {session && Workspace ? <>{error && <p className="error" role="alert">{t[error]}</p>}<Workspace language={language} request={request} /></>
      : <section className="staff-entry">
        <div className="staff-illustration" aria-hidden="true">
          <div className="staff-illustration-frame"><Sketch art={role === "teacher" ? 6 : 10} /></div>
          <span className="staff-illustration-stamp"><Icon size={36} /></span>
        </div>
        <div className="staff-form">
          <h1>{t[role]}</h1>
          <p>{role === "teacher" ? t.teacherIntro : t.adminIntro}</p>
          {error && <p className="error" role="alert">{t[error]}</p>}
          {!ready ? <p role="status">{t.loading}</p> : session
            ? <Link className="primary" href={role === "teacher" ? "/teacher" : "/console"}>{t.open}</Link>
            : <form onSubmit={signIn}>
              <label>{t.email}<input name="email" type="email" autoComplete="username" required maxLength={320} /></label>
              <label>{t.password}<span className="staff-password">
                <input name="password" type={visible ? "text" : "password"} autoComplete="current-password" required maxLength={128} />
                <button type="button" className="secondary" onClick={() => setVisible(!visible)} aria-label={visible ? t.hide : t.show}>
                  {visible ? <EyeOff size={20} /> : <Eye size={20} />}
                </button>
              </span></label>
              <button type="submit" className="primary" disabled={busy}>{t.signIn}</button>
            </form>}
        </div>
      </section>}
  </main>;
}
