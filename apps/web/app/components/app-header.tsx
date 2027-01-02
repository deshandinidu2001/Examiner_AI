import { ArrowLeft, ChevronDown, Compass, LogOut, UserRound } from "lucide-react";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import type { Account, Language } from "../lib/api";

const labels = {
  en: { language: "Language", account: "Account", signOut: "Sign out", admin: "Admin", readiness: "O/L Readiness Check" },
  si: { language: "භාෂාව", account: "ගිණුම", signOut: "ඉවත් වන්න", admin: "පරිපාලනය", readiness: "සාමාන්‍ය පෙළ සූදානම" },
};

type LanguageProps = {
  language: Language;
  onChange: (value: Language) => void;
};

export function Brand() {
  return <div className="wordmark" lang="en">
    <svg width="40" height="40" viewBox="0 0 40 40" fill="none" aria-hidden="true">
      <path fill="var(--accent)" d="M2 9Q11 7 19 13V36Q12 31 2 32ZM21 13Q29 7 38 9V32Q28 31 21 36Z" />
      <path d="M6 6Q13 6 19 11M21 11Q27 6 34 6" stroke="var(--accent)" strokeWidth="2" strokeLinecap="round" />
      <path d="M27 10V24L30 21L33 22.5V8.6Q30 9 27 10Z" fill="#ffca78" />
    </svg>
    <h1>Examiner AI</h1>
  </div>;
}

export function LanguagePicker({ language, onChange }: LanguageProps) {
  return <div className="language-picker" role="group" aria-label={labels[language].language}>
    <button type="button" lang="en" aria-label="English" aria-pressed={language === "en"}
      onClick={() => onChange("en")}>EN</button>
    <button type="button" lang="si" aria-pressed={language === "si"}
      onClick={() => onChange("si")}>සිංහල</button>
  </div>;
}

type AccountProps = {
  account: Account;
  language: Language;
  notice?: string;
  onReadiness: () => void;
  signOut: () => Promise<void>;
  error: string;
};

function AccountMenu({ account, language, notice, onReadiness, signOut, error }: AccountProps) {
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const container = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const t = labels[language];

  useEffect(() => {
    if (!open) return;
    function dismiss(event: Event) {
      if (event.target instanceof Node && !container.current?.contains(event.target)) setOpen(false);
    }
    document.addEventListener("pointerdown", dismiss);
    document.addEventListener("focusin", dismiss);
    return () => {
      document.removeEventListener("pointerdown", dismiss);
      document.removeEventListener("focusin", dismiss);
    };
  }, [open]);

  return <div className="account" ref={container} onKeyDown={(event) => {
    if (open && event.key === "Escape") {
      setOpen(false);
      trigger.current?.focus();
    }
  }}>
    <button type="button" className="account-trigger" ref={trigger} aria-label={t.account}
      aria-controls="account-actions" aria-expanded={open} onClick={() => setOpen(!open)}>
      <span><UserRound size={21} aria-hidden="true" /></span>
      <ChevronDown size={16} aria-hidden="true" />
    </button>
    <div id="account-actions" className="account-actions" hidden={!open}>
      <div className="account-info">
        <strong>{t.account}</strong>
        <bdi>{account.email}</bdi>
        {notice && <p>{notice}</p>}
      </div>
      <button type="button" onClick={() => { setOpen(false); onReadiness(); }}>
        <Compass size={18} aria-hidden="true" />{t.readiness}
      </button>
      <Link href="/classes" onClick={() => setOpen(false)}>{language === "si" ? "මගේ පන්ති" : "My classes"}</Link>
      <Link href="/subscription" onClick={() => setOpen(false)}>{language === "si" ? "මගේ දායකත්වය" : "My subscription"}</Link>
      <Link href="/skills" onClick={() => setOpen(false)}>{language === "si" ? "කුසලතා පුහුණුව" : "Skill practice"}</Link>
      {/* The offline reader is a standalone static page controlled by its own service worker. */}
      {/* eslint-disable-next-line @next/next/no-html-link-for-pages */}
      <a className="offline-account-link" href="/revision/index.html" onClick={() => setOpen(false)}>{language === "si" ? "නොබැඳි පුනරීක්ෂණය" : "Offline revision"}</a>
      <button type="button" disabled={busy} onClick={async () => {
        setBusy(true);
        try { await signOut(); } finally { setBusy(false); }
      }}>
        <LogOut size={18} aria-hidden="true" />{t.signOut}
      </button>
      {error && <p role="alert" className="error">{error}</p>}
    </div>
  </div>;
}

type HeaderProps = AccountProps & LanguageProps & {
  onPlan: () => void;
  back?: { label: string; action: () => void };
};

export function AppHeader({ back, onChange, onPlan, ...props }: HeaderProps) {
  return <header className="page-actions">
    {back ? <button type="button" className="back-link" onClick={back.action}>
      <ArrowLeft size={20} aria-hidden="true" /><span>{back.label}</span>
    </button> : <Brand />}
    <button className="secondary plan-entry" onClick={onPlan}>
      {props.language === "si" ? "මගේ අධ්‍යයන සැලැස්ම" : "My Study Plan"}
    </button>
    <LanguagePicker language={props.language} onChange={onChange} />
    <AccountMenu {...props} />
  </header>;
}
