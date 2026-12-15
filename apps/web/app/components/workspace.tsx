"use client";

import { ArrowLeft, ChevronRight, BookOpen, ChartNoAxesColumn, LayoutGrid, Library, Settings, Timer } from "lucide-react";
import { SubjectsHome } from "./subjects-home";
import dynamic from "next/dynamic";
import { usePathname } from "next/navigation";
import { activities, destination, subjectPath, type GlobalView } from "../lib/navigation";
import { useEffect, useRef, useState, useSyncExternalStore, type FormEvent } from "react";
import {
  api, restoreSession, storeSession, type Account,
  type AccountSession, type Language, type Subject,
} from "../lib/api";
import { ExamDesk } from "./exam-desk";
import { ProgressDesk } from "./progress-desk";
import { LibraryDesk, type ViewerSource } from "./library-desk";
import { StudyDesk } from "./study-desk";
import { AdminDesk } from "./admin-desk";
import type { StudyModels } from "./model-picker";

const PdfPane = dynamic(() => import("./pdf-pane").then(({ PdfPane }) => PdfPane), { ssr: false });
const demo = process.env.NEXT_PUBLIC_EXAMINER_DEMO === "true";
const narrowScreen = "(max-width: 850px)";

function subscribeToScreen(callback: () => void) {
  const media = window.matchMedia(narrowScreen);
  media.addEventListener("change", callback);
  return () => media.removeEventListener("change", callback);
}

function isNarrowScreen() {
  return window.matchMedia(narrowScreen).matches;
}

const copy = {
  en: {
    papers: "Paper Practice", mcqs: "MCQ Practice", missing: "This subject is unavailable.",
    subjects: "Subjects", tagline: "An open book for your next exam.",
    login: "Sign in", register: "Create account", email: "Email address", password: "Password",
    welcome: "Welcome back", accessIntro: "Sign in to open your study workspace.",
    registerIntro: "Save your practice results and pick up where you left off.",
    newAccount: "New to Examiner AI?", existingAccount: "Already have an account?",
    navigation: "Workspace", library: "Library", document: "Close document",
    passwordHint: "Use at least 10 characters.", accessError: "Check your email and password and try again.",
    duplicate: "An account already uses that email address.", signOut: "Sign out", study: "Study desk",
    practice: "Timed practice",
    openSidebar: "Show sidebar", closeSidebar: "Hide sidebar",
    demo: "Synthetic demo · original material and deterministic grading",
    progress: "Progress", admin: "Admin", close: "Close textbook",
    unavailable: "The service is unavailable. Try again shortly.",
  },
  si: {
    papers: "ප්‍රශ්න පත්‍ර පුහුණුව", mcqs: "බහුවරණ ප්‍රශ්න පුහුණුව", missing: "මෙම විෂය ලබාගත නොහැක.",
    subjects: "විෂයයන්", tagline: "ඔබේ ඊළඟ විභාගයට සූදානම් වන්න.",
    login: "පිවිසෙන්න", register: "ගිණුමක් සාදන්න", email: "විද්‍යුත් තැපැල් ලිපිනය",
    welcome: "නැවත සාදරයෙන් පිළිගනිමු", accessIntro: "ඔබේ අධ්‍යයන කවුළුව විවෘත කිරීමට පිවිසෙන්න.",
    registerIntro: "පුහුණු ප්‍රතිඵල සුරකින්න සහ නැවැත්වූ තැනින් නැවත අරඹන්න.",
    newAccount: "Examiner AI වෙත අලුත්ද?", existingAccount: "දැනටමත් ගිණුමක් තිබේද?",
    navigation: "අධ්‍යයන මෙවලම්", library: "පුස්තකාලය", document: "ලේඛනය වසන්න",
    password: "මුරපදය", passwordHint: "අවම වශයෙන් අක්ෂර 10ක් භාවිත කරන්න.",
    accessError: "විද්‍යුත් තැපැල් ලිපිනය සහ මුරපදය පරීක්ෂා කර නැවත උත්සාහ කරන්න.",
    duplicate: "මෙම ලිපිනයට දැනටමත් ගිණුමක් ඇත.", signOut: "ඉවත් වන්න", study: "අධ්‍යයන කවුළුව",
    practice: "කාල සීමා සහිත පුහුණුව",
    openSidebar: "පැති තීරුව පෙන්වන්න", closeSidebar: "පැති තීරුව සඟවන්න",
    demo: "ආදර්ශ අනුවාදය · ආදර්ශ අන්තර්ගතය සහ රීති මත ලකුණු දීම",
    progress: "ප්‍රගතිය", admin: "පරිපාලනය", close: "පෙළපොත වසන්න",
    unavailable: "සේවාව දැන් ලබාගත නොහැක. මඳකින් නැවත උත්සාහ කරන්න.",
  },
};

const sections = [
  { id: "subjects", icon: LayoutGrid },
  { id: "study", icon: BookOpen },
  { id: "library", icon: Library },
  { id: "practice", icon: Timer },
  { id: "progress", icon: ChartNoAxesColumn },
  { id: "admin", icon: Settings },
] as const;

function Brand() {
  return <div className="wordmark">
    <span className="brand-icon" aria-hidden="true"><span /><span /></span>
    <h1>Examiner AI</h1>
  </div>;
}

function LanguagePicker({ language, onChange }: { language: Language; onChange: (value: Language) => void }) {
  return <div className="language-picker">
    <button type="button" lang="en" aria-pressed={language === "en"} onClick={() => onChange("en")}>English</button>
    <button type="button" lang="si" aria-pressed={language === "si"} onClick={() => onChange("si")}>සිංහල</button>
  </div>;
}

function TextbookDialog({ source, language, onClose }: {
  source: ViewerSource;
  language: Language;
  onClose: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const t = copy[language];
  useEffect(() => {
    dialog.current?.showModal();
  }, []);

  return (
    <dialog ref={dialog} className="viewer" aria-labelledby="textbook-title" onClose={onClose}>
      <div className="viewer-title">
        <div>
          <h2 id="textbook-title">{source.book}</h2>
        </div>
        <button type="button" className="secondary" onClick={() => dialog.current?.close()}>{source.kind === "paper" ? t.document : t.close}</button>
      </div>
      <div className="viewer-body">
        <PdfPane key={`${source.document_id}/${source.pdf_page}`} citation={source} language={language} />
      </div>
    </dialog>
  );
}

export function Workspace() {
  const [language, setLanguage] = useState<Language>("en");
  const pathname = usePathname() ?? "/";
  const [account, setAccount] = useState<Account | null>(null);
  const [subjects, setSubjects] = useState<Subject[]>([]);
  const [catalogue, setCatalogue] = useState<"loading" | "ready" | "failed">("loading");
  const [reload, setReload] = useState(0);
  const examDesk = useRef<{ resume: (id: number) => Promise<void> }>(null);
  const [modelOptions, setModelOptions] = useState<StudyModels>();
  const [modelPreference, setModelPreference] = useState("");
  const [source, setSource] = useState<ViewerSource>();
  const [create, setCreate] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const narrow = useSyncExternalStore(subscribeToScreen, isNarrowScreen, () => false);
  const [sidebarPreference, setSidebarPreference] = useState<boolean>();
  const [mobileSidebar, setMobileSidebar] = useState(false);
  const sidebarToggle = useRef<HTMLButtonElement>(null);
  const sidebarOpen = narrow ? mobileSidebar : sidebarPreference ?? true;
  const t = copy[language];

  const route = destination(pathname);
  const subject = route?.slug ? subjects.find((item) => item.slug === route.slug) : undefined;
  const subjectName = language === "si" ? subject?.name_si : subject?.name_en;
  const invalid = !route || (route.view === "admin" && account?.role !== "admin");
  const view = invalid || (route.slug && !subject) ? "subjects" : route.view;
  const section = view === "mcqs" || view === "papers" ? "practice" : view;
  const librarySubject = subject ? String(subject.id) : "";

  useEffect(() => {
    if (account && invalid) window.history.replaceState(null, "", "/");
  }, [account, invalid]);

  useEffect(() => {
    function closeOverlays() {
      setMobileSidebar(false);
      setSource(undefined);
    }
    window.addEventListener("popstate", closeOverlays);
    return () => window.removeEventListener("popstate", closeOverlays);
  }, []);

  useEffect(() => {
    if (account) {
      document.title = [subjectName, view === "subject" ? "" : t[view], "Examiner AI"]
        .filter(Boolean).join(" · ");
    } else {
      document.title = "Examiner AI";
    }
  }, [account, subjectName, t, view]);

  useEffect(() => {
    let active = true;
    restoreSession().then((session) => {
      if (active && session) {
        setAccount(session.account);
        setLanguage(session.account.preferred_language);
        setSidebarPreference(localStorage.getItem(`examiner.sidebar.${session.account.id}`) !== "hidden");
        setModelPreference(localStorage.getItem(`examiner.model.${session.account.id}`) ?? "");
      }
    }).catch(() => undefined);
    return () => { active = false; };
  }, []);

  useEffect(() => {
    if (!account) return;
    const controller = new AbortController();
    api("/subjects", { signal: controller.signal })
      .then(async (response) => {
        if (!response.ok) throw new Error();
        const items: Subject[] = await response.json();
        if (!Array.isArray(items)) throw new Error();
        if (!controller.signal.aborted) {
          setSubjects(items);
          setCatalogue("ready");
        }
      })
      .catch(() => { if (!controller.signal.aborted) setCatalogue("failed"); });
    return () => controller.abort();
  }, [account, reload]);

  useEffect(() => {
    if (!account) return;
    const controller = new AbortController();
    api("/study/models", { signal: controller.signal })
      .then(async (response) => {
        if (!response.ok) return;
        const data = await response.json() as StudyModels;
        if (!controller.signal.aborted && Array.isArray(data.models)) setModelOptions(data);
      }).catch(() => undefined);
    return () => controller.abort();
  }, [account]);

  async function signIn(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    const data = new FormData(event.currentTarget);
    try {
      const credentials = { email: data.get("email"), password: data.get("password") };
      const response = await fetch(create ? "/api/auth/register" : "/api/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(create ? { ...credentials, preferred_language: language } : credentials),
      });
      if (response.ok) {
        const session = await response.json() as AccountSession;
        storeSession(session);
        setAccount(session.account);
        setLanguage(session.account.preferred_language);
        setSidebarPreference(localStorage.getItem(`examiner.sidebar.${session.account.id}`) !== "hidden");
        setModelPreference(localStorage.getItem(`examiner.model.${session.account.id}`) ?? "");
      } else {
        setError(response.status === 409 ? t.duplicate : response.status >= 500 ? t.unavailable : t.accessError);
      }
    } catch {
      setError(t.unavailable);
    } finally {
      setBusy(false);
    }
  }

  async function signOut() {
    try {
      const response = await fetch("/api/auth/logout", { method: "POST" });
      if (!response.ok) {
        setError(t.unavailable);
        return;
      }
      storeSession(null);
      setAccount(null);
      setSubjects([]);
      setCatalogue("loading");
      window.history.replaceState(null, "", "/");
      setModelOptions(undefined);
      setModelPreference("");
      setCreate(false);
      setMobileSidebar(false);
      setSource(undefined);
    } catch {
      setError(t.unavailable);
    }
  }

  function openSection(view: GlobalView) {
    if (view === "subjects") setReload((n) => n + 1);
    navigate(view === "subjects" ? "/" : "/" + view);
  }

  function navigate(path: string) {
    if (!account || !destination(path)) return;
    if (path !== window.location.pathname) window.history.pushState(null, "", path);
    window.scrollTo(0, 0);
    setSource(undefined);
    if (narrow) {
      setMobileSidebar(false);
      sidebarToggle.current?.focus();
    }
  }

  function toggleSidebar() {
    if (!account) return;
    if (narrow) {
      setMobileSidebar(!sidebarOpen);
    } else {
      setSidebarPreference(!sidebarOpen);
      localStorage.setItem(`examiner.sidebar.${account.id}`, sidebarOpen ? "hidden" : "shown");
    }
  }

  const modelSelection = {
    options: modelOptions,
    value: modelOptions?.models.find(({ id, available }) => id === modelPreference && available)?.id
      ?? modelOptions?.default,
    select: (value: string) => {
      if (account) localStorage.setItem(`examiner.model.${account.id}`, value);
      setModelPreference(value);
    },
  };

  return (
    <div className="workspace" lang={language}>
      {!account ? (
        <main className="auth-layout">
          <section className="study-cover">
            <div className="cover-content">
              <h2>{t.tagline}</h2>
              <p lang="si">ශ්‍රී ලංකාවේ සිසුන් සඳහා විභාග පුහුණුව</p>
              {demo && <p className="demo-notice">{t.demo}</p>}
            </div>
            <div className="cover-art" aria-hidden="true" />
          </section>
          <section className="auth-panel">
            <div className="auth-content">
              <div className="auth-controls">
                <Brand />
                <LanguagePicker language={language} onChange={setLanguage} />
              </div>
              <h2>{create ? t.register : t.welcome}</h2>
              <p className="muted">{create ? t.registerIntro : t.accessIntro}</p>
              <form className="stack auth-form" onSubmit={signIn}>
                <label>{t.email}<input name="email" type="email" autoComplete="email" required /></label>
                <label>
                  {t.password}
                  <input name="password" type="password" minLength={create ? 10 : 1} maxLength={128}
                    autoComplete={create ? "new-password" : "current-password"} required />
                </label>
                {create && <p className="muted">{t.passwordHint}</p>}
                {error && <p role="alert" className="error">{error}</p>}
                <button type="submit" className="primary" disabled={busy}>{create ? t.register : t.login}</button>
              </form>
              <div className="auth-switch">
                <span>{create ? t.existingAccount : t.newAccount}</span>
                <button type="button" onClick={() => { setError(""); setCreate(!create); }}>
                  {create ? t.login : t.register}
                </button>
              </div>
            </div>
          </section>
        </main>
      ) : (
        <div className="workspace-body" data-sidebar={sidebarOpen ? "open" : "hidden"}>
          <aside className="workspace-sidebar" onKeyDown={(event) => {
            if (event.key === "Escape" && sidebarOpen) {
              toggleSidebar();
              sidebarToggle.current?.focus();
            }
          }}>
            <div className="sidebar-heading">
              {sidebarOpen && <Brand />}
              <button ref={sidebarToggle} type="button" className="sidebar-toggle"
                aria-controls="sidebar-content" aria-expanded={sidebarOpen}
                aria-label={sidebarOpen ? t.closeSidebar : t.openSidebar}
                title={sidebarOpen ? t.closeSidebar : t.openSidebar} onClick={toggleSidebar}>
                <span aria-hidden="true" />
              </button>
            </div>
            <div id="sidebar-content" className="sidebar-content" hidden={!sidebarOpen}>
              <nav className="workspace-nav" aria-label={t.navigation}>
                {sections.filter(({ id }) => id !== "admin" || account.role === "admin").map(({ id, icon: Icon }) => (
                  <button key={id} type="button" aria-current={(section === "subject" ? "subjects" : section) === id ? "page" : undefined}
                    onClick={() => openSection(id)}>
                    <Icon size={19} aria-hidden="true" />{t[id]}
                  </button>
                ))}
              </nav>
              <div className="sidebar-footer">
                {demo && <p className="demo-notice">{t.demo}</p>}
                <LanguagePicker language={language} onChange={setLanguage} />
                <button type="button" className="secondary" onClick={signOut}>{t.signOut}</button>
                {error && <p role="alert" className="error">{error}</p>}
              </div>
            </div>
          </aside>
          <main className={`workspace-main workspace-${section}`}>
            {route?.slug && !subject && catalogue === "ready" && <p role="alert">{t.missing}</p>}
            {subject && <div className="subject-trail">
              <button type="button" onClick={() => section === "subject"
                ? openSection("subjects") : navigate(subjectPath(subject.slug))}>
                <ArrowLeft size={17} aria-hidden="true" />
                {section === "subject" ? t.subjects : subjectName}
              </button>
            </div>}
            {section === "subject" && subject && <section className="subject-index">
              <h2>{subjectName}</h2>
              <nav aria-label={subjectName}>
                {activities.map((activity) =>
                  <button type="button" key={activity} onClick={() => navigate(subjectPath(subject.slug, activity))}>
                    {t[activity]} <ChevronRight size={18} aria-hidden="true" />
                  </button>)}
              </nav>
            </section>}
            {section === "subjects" && <SubjectsHome
              title={t.subjects} accountId={account.id} language={language}
              subjects={subjects} catalogue={catalogue}
              retry={() => { setCatalogue("loading"); setReload((n) => n + 1); }}
              openSubject={(slug) => navigate(subjectPath(slug))}
              resume={async (id) => {
                const desk = examDesk.current;
                if (!desk) return;
                await desk.resume(id);
                if (examDesk.current) openSection("practice");
              }} />}
            <StudyDesk key={subject?.slug ?? account.id} accountId={account.id} language={language}
              initialSubject={subject?.slug} subjects={subject ? [subject] : subjects}
              active={section === "study"} voiceEnabled={!demo} modelSelection={modelSelection}
              onSource={setSource} onLibrary={() => navigate(subject ? subjectPath(subject.slug, "library") : "/library")} />
            {section === "library" && <LibraryDesk key={librarySubject} initialSubject={librarySubject} language={language} subjects={subject ? [subject] : subjects} onOpen={setSource} />}
            <div hidden={section !== "practice"}>
              <ExamDesk ref={examDesk} accountId={account.id} active={section === "practice"} language={language}
                setupSubject={section === "practice" ? subject : undefined} topicPractice={view === "mcqs"}
                openPractice={() => openSection("practice")}
                subjects={subjects} modelSelection={modelSelection} onSource={setSource} />
            </div>
            {section === "progress" && <ProgressDesk language={language} showScope={Boolean(subject)} />}
            {account.role === "admin" &&
              <div hidden={section !== "admin"}>
                <AdminDesk key={account.id} language={language} subjects={subjects}
                  onSubject={(subject) => {
                    setSubjects((current) => [...current.filter(({ id }) => id !== subject.id), subject]);
                    setCatalogue("ready");
                  }} />
              </div>}
          </main>
        </div>
      )}
      {source && <TextbookDialog source={source} language={language} onClose={() => setSource(undefined)} />}
    </div>
  );
}
