"use client";

import { Choice } from "./choice";
import { Eye, EyeOff, LoaderCircle } from "lucide-react";
import { AppHeader, Brand, LanguagePicker } from "./app-header";
import { ResumePractice, SubjectsHome } from "./subjects-home";

import { usePathname } from "next/navigation";
import { activities, destination, subjectPath } from "../lib/navigation";
import { useEffect, useRef, useState, type FormEvent } from "react";
import {
  api, restoreSession, storeSession, type Account,
  type AccountSession, type Language, type Subject,
} from "../lib/api";
import { ExamDesk } from "./exam-desk";
import dynamic from "next/dynamic";
import { LibraryDesk, type ViewerSource } from "./library-desk";
import { StudyDesk } from "./study-desk";
import { StudyPlanner } from "./study-planner";
import { ReadinessDesk } from "./readiness-desk";
import { LessonDesk } from "./lesson-desk";
import Link from "next/link";
import { TuitionDesk } from "./tuition-desk";
import { ClassAssignments } from "./class-assignments";
import { ClassHomework } from "./class-homework";
import { SubscriptionDesk } from "./subscription-desk";
import { SkillsDesk } from "./skills-desk";
import { activeOwner, setOfflineOwner, syncResults } from "../../public/revision/store.js";
import type { StudyModels } from "./model-picker";

const PdfPane = dynamic(() => import("./pdf-pane").then(({ PdfPane }) => PdfPane), { ssr: false });
const demo = process.env.NEXT_PUBLIC_EXAMINER_DEMO === "true";
const ProgressDesk=dynamic(()=>import("./progress-desk").then(m=>m.ProgressDesk),{ssr:false});
const copy = {
  en: {
    readiness: "O/L Readiness Check",
    classes: "My classes",
    subscription: "My subscription",
    skills: "Skill practice",
    "study-plan": "My Study Plan", lessons: "Learn Lessons", papers: "Paper Practice", mcqs: "MCQ Practice", missing: "This subject is unavailable.",
    subjects: "Subjects", tagline: "An open book for your next exam.",
    login: "Sign in", register: "Create account", email: "Email address", password: "Password",
    welcome: "Welcome back", accessIntro: "Sign in to open your study workspace.",
    registerIntro: "Save your practice results and pick up where you left off.",
    newAccount: "New to Examiner AI?", existingAccount: "Already have an account?",
    library: "Library", document: "Close document",
    passwordHint: "Use at least 10 characters.", accessError: "Check your email and password and try again.",
    duplicate: "An account already uses that email address.", study: "Study desk",
    practice: "Timed practice",
    demo: "Synthetic demo · original material and deterministic grading",
    progress: "Progress", admin: "Admin", close: "Close textbook",
    unavailable: "The service is unavailable. Try again shortly.",
  },
  si: {
    readiness: "සාමාන්‍ය පෙළ සූදානම", classes: "මගේ පන්ති", subscription: "මගේ දායකත්වය",
    skills: "කුසලතා පුහුණුව",
    "study-plan": "මගේ අධ්‍යයන සැලැස්ම", lessons: "පාඩම් ඉගෙන ගන්න", papers: "ප්‍රශ්න පත්‍ර පුහුණුව", mcqs: "බහුවරණ ප්‍රශ්න පුහුණුව", missing: "මෙම විෂය ලබාගත නොහැක.",
    subjects: "විෂයයන්", tagline: "ඔබේ ඊළඟ විභාගයට සූදානම් වන්න.",
    login: "පිවිසෙන්න", register: "ගිණුමක් සාදන්න", email: "විද්‍යුත් තැපැල් ලිපිනය",
    welcome: "නැවත සාදරයෙන් පිළිගනිමු", accessIntro: "ඔබේ අධ්‍යයන කවුළුව විවෘත කිරීමට පිවිසෙන්න.",
    registerIntro: "පුහුණු ප්‍රතිඵල සුරකින්න සහ නැවැත්වූ තැනින් නැවත අරඹන්න.",
    newAccount: "Examiner AI වෙත අලුත්ද?", existingAccount: "දැනටමත් ගිණුමක් තිබේද?",
    library: "පුස්තකාලය", document: "ලේඛනය වසන්න",
    password: "මුරපදය", passwordHint: "අවම වශයෙන් අක්ෂර 10ක් භාවිත කරන්න.",
    accessError: "විද්‍යුත් තැපැල් ලිපිනය සහ මුරපදය පරීක්ෂා කර නැවත උත්සාහ කරන්න.",
    duplicate: "මෙම ලිපිනයට දැනටමත් ගිණුමක් ඇත.", study: "අධ්‍යයන කවුළුව",
    practice: "කාල සීමා සහිත පුහුණුව",
    demo: "ආදර්ශ අනුවාදය · ආදර්ශ අන්තර්ගතය සහ රීති මත ලකුණු දීම",
    progress: "ප්‍රගතිය", admin: "පරිපාලනය", close: "පෙළපොත වසන්න",
    unavailable: "සේවාව දැන් ලබාගත නොහැක. මඳකින් නැවත උත්සාහ කරන්න.",
  },
};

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
        <PdfPane key={`${source.document_id}/${source.pdf_page}`} citation={source}
          language={language} question={source.question} continuous={!source.question} />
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
  const authRoute = pathname === "/login" || pathname === "/register";
  const [registerHere, setCreate] = useState(false);
  const create = authRoute ? pathname === "/register" : registerHere;
  const [visible, reveal] = useState(false);
  const [confirmed, revealConfirm] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const t = copy[language];

  const route = destination(pathname);
  const subject = route?.slug ? subjects.find((item) => item.slug === route.slug) : undefined;
  const subjectName = language === "si" ? subject?.name_si : subject?.name_en;
  const invalid = !route;
  const view = invalid || (route.slug && !subject) ? "subjects" : route.view;
  const section = view === "mcqs" || view === "papers" ? "practice" : view;
  const librarySubject = subject ? String(subject.id) : "";

  useEffect(() => {
    if (account && (invalid || authRoute)) window.history.replaceState(null, "", "/");
  }, [account, invalid, authRoute]);

  useEffect(() => {
    function closeOverlays() {
      setSource(undefined);
    }
    window.addEventListener("popstate", closeOverlays);
    return () => window.removeEventListener("popstate", closeOverlays);
  }, []);

  const title = account
    ? [subjectName, view === "subject" ? "" : t[view], "Examiner AI"].filter(Boolean).join(" · ")
    : "Examiner AI";

  useEffect(() => {
    let active = true;
    restoreSession().then((session) => {
      if (active && session) {
        setOfflineOwner(session.account.id);
        setAccount(session.account);
        setLanguage(session.account.preferred_language);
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
    if (!account || typeof indexedDB === "undefined") return;
    const owner = String(account.id);
    function flush() {
      if (navigator.onLine && activeOwner() === owner) void syncResults(owner, (value: object) =>
        api("/offline/sync", { method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify(value) })).catch(() => undefined);
    }
    window.addEventListener("online", flush);
    flush();
    return () => window.removeEventListener("online", flush);
  }, [account]);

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
    if (busy) return;
    setBusy(true);
    setError("");
    const data = new FormData(event.currentTarget);
    try {
      const credentials = { email: data.get("email"), password: data.get("password") };
      if (create && data.get("confirm") !== credentials.password) {
        setError(language === "si" ? "මුරපද දෙක සමාන විය යුතුය." : "The passwords don’t match. Check both entries.");
        return;
      }
      const response = await fetch(create ? "/api/auth/register" : "/api/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(create ? { ...credentials, preferred_language: language } : credentials),
      });
      if (response.ok) {
        const session = await response.json() as AccountSession;
        reveal(false);
        revealConfirm(false);
        storeSession(session);
        setOfflineOwner(session.account.id);
        setAccount(session.account);
        setLanguage(session.account.preferred_language);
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
    setError("");
    try {
      const response = await fetch("/api/auth/logout", { method: "POST" });
      if (!response.ok) {
        setError(t.unavailable);
        return;
      }
      storeSession(null);
      setOfflineOwner(null);
      setAccount(null);
      setSubjects([]);
      setCatalogue("loading");
      window.history.replaceState(null, "", "/");
      setModelOptions(undefined);
      setModelPreference("");
      setCreate(false);
      setSource(undefined);
    } catch {
      setError(t.unavailable);
    }
  }

  function navigate(path: string) {
    if (!destination(path)) return;
    if (path !== window.location.pathname) window.history.pushState(null, "", path);
    window.scrollTo(0, 0);
    setSource(undefined);
  }

  async function openExam(id: number) {
    const desk = examDesk.current;
    if (!desk) throw new Error("Exam unavailable");
    await desk.resume(id);
    navigate("/practice");
  }

  const depth = pathname.split("/").length;
  const lessonId = (view === "study" || view === "lessons") && depth >= 5 ?
    Number(pathname.split("/")[4]) : undefined;
  const back = subject && lessonId ? {
    label: t.lessons,
    action: () => navigate(subjectPath(subject.slug, "lessons") + (view === "study" ? "/" + lessonId : "")),
  } : (view === "papers" || view==="mcqs") && depth > 4 ? {
    label: view==="mcqs"?t.mcqs:t.papers, action:()=>navigate(pathname.split("/").slice(0,-1).join("/")),
  } : !route?.slug && section === "subjects" ? undefined : {
    label: subjectName && section !== "subject" ? subjectName : t.subjects,
    action: () => {
      if (subject && section !== "subject") {
        navigate(subjectPath(subject.slug));
      } else {
        setReload((n) => n + 1);
        navigate("/");
      }
    },
  };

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
      <title>{title}</title>
      {!account ? (
        <main className="auth-layout">
          <div className="auth-mast"><Brand /><LanguagePicker language={language} onChange={setLanguage} /></div>
          <section className="island">
            <div aria-hidden="true" />
            <p>{t.tagline}</p>
            {demo && <small>{t.demo}</small>}
          </section>
          <section className="auth-panel">
            <div className="auth-content">
              <h2 className="page-title">{create ? t.register : t.welcome}</h2>
              <form className="stack auth-form" onSubmit={signIn}>
                <label>{t.email}<input name="email" type="email" autoComplete="email" required /></label>
                {(create ? ["password", "confirm"] : ["password"]).map((id) => {
                  const first = id === "password";
                  const show = first ? visible : confirmed;
                  const label = first ? t.password : language === "si" ? "මුරපදය තහවුරු කරන්න" : "Confirm password";
                  return <div className="secret" key={id}>
                    <label htmlFor={id}>{label}</label>
                    <div>
                      <input id={id} name={id} type={show ? "text" : "password"} required
                        minLength={create ? 10 : 1} maxLength={128} autoComplete={create ? "new-password" : "current-password"} />
                      <button type="button" aria-pressed={show} aria-label={language === "si" ? label + " පෙන්වන්න" : "Show " + label.toLowerCase()}
                        onClick={() => (first ? reveal : revealConfirm)(!show)}>
                        {show ? <EyeOff size={19} /> : <Eye size={19} />}
                      </button>
                    </div>
                    {create && first && <small>{t.passwordHint}</small>}
                  </div>;
                })}
                {create && <small>{language === "si" ? "කැමති භාෂාව · සිංහල" : "Preferred language · English"}</small>}
                {error && <p role="alert" className="error">{error}</p>}
                <button type="submit" className="primary" disabled={busy} aria-busy={busy}>{busy && <LoaderCircle size={19} />}{create ? t.register : t.login}</button>
              </form>
              <div className="auth-switch">
                <span>{create ? t.existingAccount : t.newAccount}</span>
                <button type="button" disabled={busy} onClick={() => { setError(""); reveal(false); revealConfirm(false);
                  if (pathname === "/" || authRoute) navigate(create ? "/login" : "/register");
                  else setCreate(!create); }}>
                  {create ? t.login : t.register}
                </button>
              </div>
              <div className="auth-switch staff-links">
                <Link href="/teacher/login">{language === "si" ? "ගුරු පිවිසුම" : "Teacher sign-in"}</Link>
                <Link href="/admin/login">{language === "si" ? "පරිපාලක පිවිසුම" : "Admin sign-in"}</Link>
              </div>
            </div>
          </section>
        </main>
      ) : (
        <>
          {view !== "practice" && <AppHeader key={pathname} account={account} language={language} onChange={setLanguage}
            back={back} onPlan={() => navigate("/study-plan")} notice={demo ? t.demo : undefined}
            onReadiness={() => navigate("/readiness")}
            signOut={signOut} error={error} />}
          <main className={`workspace-main workspace-${section}`}>
            {route?.slug && !subject && catalogue === "ready" && <p role="alert">{t.missing}</p>}
            {section === "subject" && subject && <section className="choice-page features">
              <h2 className="page-title">{subjectName}</h2>
              <nav className="choices" aria-label={subjectName}>
                {activities.map((activity, index) =>
                  <Choice art={6 + index} label={t[activity]} key={activity}
                    onClick={() => navigate(subjectPath(subject.slug, activity))} />)}
              </nav>
            </section>}
            {section === "subjects" && <SubjectsHome
              language={language}
              subjects={subjects} catalogue={catalogue}
              retry={() => { setCatalogue("loading"); setReload((n) => n + 1); }}
              openSubject={(slug) => navigate(subjectPath(slug))} />}
            {view === "papers" && depth===4 && subject && <ResumePractice accountId={account.id} language={language} subjects={[subject]}
              resume={async (id) => {
                const desk = examDesk.current;
                if (!desk) return;
                await desk.resume(id);
                if (examDesk.current) navigate("/practice");
              }} />}
            {section === "study-plan" && <StudyPlanner language={language} subjects={subjects} pathname={pathname} openExam={openExam} />}
            {section === "readiness" && <ReadinessDesk language={language} subjects={subjects} />}
            {section === "subscription" && <SubscriptionDesk language={language} />}
            {section === "skills" && <SkillsDesk language={language} />}
            {section === "subject" && subject && ["history", "mathematics", "science"].includes(subject.slug) &&
              <p className="staff-content"><Link className="secondary" href="/skills">{t.skills}</Link></p>}
            {section === "classes" && <TuitionDesk language={language} subjects={subjects} request={api}>
              {room => <div key={room.id}>
                <ClassAssignments room={room} language={language} request={api} openExam={openExam} />
                <ClassHomework classId={room.id} language={language} request={api} />
              </div>}
            </TuitionDesk>}
            {section === "lessons" && subject && <LessonDesk key={pathname} subject={subject}
              lessonId={lessonId} noteVariant={depth === 6 ? pathname.split("/")[5] : undefined} language={language} go={navigate} onSource={setSource} openExam={openExam} />}
            {section === "study" && <StudyDesk key={pathname} lessonId={lessonId} accountId={account.id} language={language}
              initialSubject={subject?.slug} subjects={subject ? [subject] : subjects}
              active={section === "study"} voiceEnabled={!demo} modelSelection={modelSelection}
              onLibrary={() => navigate(subject ? subjectPath(subject.slug, "library") : "/")} />}
            {section === "library" && <LibraryDesk key={librarySubject} initialSubject={librarySubject} language={language} subjects={subject ? [subject] : subjects} onOpen={setSource} />}
            <div hidden={section !== "practice"}>
              <ExamDesk pathname={pathname} go={navigate} ref={examDesk} accountId={account.id} active={section === "practice"} language={language}
                setupSubject={section === "practice" ? subject : undefined} topicPractice={view === "mcqs"}
                openPractice={() => navigate("/practice")}
                modelSelection={modelSelection} onSource={setSource} />
            </div>
            {section === "progress" && subject && <ProgressDesk key={subject.id} language={language} subject={subject} go={navigate}
              review={async id=>{await examDesk.current?.resume(id);navigate("/practice")}} />}
          </main>
        </>
      )}
      {source && <TextbookDialog source={source} language={language} onClose={() => setSource(undefined)} />}
    </div>
  );
}
