import Link from "next/link";
import { ExamSprint, WeeklyMock } from "./exam-sprint";
import { WeeklyReport } from "./weekly-report";
import { CalendarDays, Check, ArrowUpRight, BookOpen, ClipboardCheck, RefreshCw, Clock3, CalendarCheck, Compass, Layers, Timer } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import { api, apiJson, type Language, type Subject } from "../lib/api";
import { Sketch } from "./choice";

const copy = {
  en: {
    weekly: "Weekly revision", noWeekly: "No reviewed questions from your studied lessons yet.",
    previous: "Open latest result", mcqs: "MCQs", written: "written",
    daily: "Daily revision", allCaughtUp: "No questions are due today.", startReview: "Start or resume revision",
    question: "Question", readNote: "Open lesson notes",
    today: "Today", week: "This Week", countdown: "Exam countdown", remaining: "days remaining",
    coverage: "lessons read", unscheduled: "Couldn’t fit before the exam", timed: "Upcoming timed practice",
    done: "Mark done", complete: "Done", reschedule: "Reschedule", settings: "Study preferences",
    empty: "No tasks scheduled.", activity: "Open activity", duration: "min",
    reason: { unassessed: "Read lesson", practice: "Quick check", timed: "Timed MCQ paper",
      mistake: "Review mistakes", weekly: "Weekly review", readiness: "Readiness priority" },
    readiness: "Take the O/L Readiness Check",
    title: "My Study Plan", exam: "Exam date", subjects: "Subjects", weekdays: "Study days",
    minutes: "Minutes per study day", timezone: "Time zone", save: "Save plan", loading: "Loading plan…",
    failed: "Couldn’t load your plan.", retry: "Try again",
    saveFailed: "Couldn’t save your plan. Try again.",
    pastExam: "Choose an exam date today or later.",
    subjectUnavailable: "A selected subject is unavailable. Refresh the page and choose again.",
    invalidTimezone: "Use a valid time zone such as Asia/Colombo.",
    invalidPlan: "Check your exam date, study days and daily minutes.",
    signInAgain: "Sign in again to save your study plan.",
    studyDays: "study days", available: "minutes available", tasksDone: "Tasks done today", planned: "Minutes planned today",
    dailyBudget: "Daily study target", revision: "Revision", setup: "Choose an exam date, subjects and time to build your schedule.",
    days: ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
  },
  si: {
    weekly: "සති පුනරීක්ෂණය", noWeekly: "ඉගෙනගත් පාඩම් සඳහා සමාලෝචිත ප්‍රශ්න තවම නැත.",
    previous: "නවතම ප්‍රතිඵලය අරින්න", mcqs: "බහුවරණ", written: "ලිඛිත",
    daily: "දෛනික පුනරීක්ෂණය", allCaughtUp: "අද පුනරීක්ෂණයට ප්‍රශ්න නැත.",
    startReview: "පුනරීක්ෂණය අරඹන්න", question: "ප්‍රශ්නය", readNote: "පාඩම් සටහන් අරින්න",
    today: "අද", week: "මෙම සතිය", countdown: "විභාගයට ඉතිරි කාලය", remaining: "දින ඉතිරි",
    coverage: "කියවූ පාඩම්", unscheduled: "විභාගයට පෙර සැලසුම් කළ නොහැකි වැඩ",
    timed: "ඉදිරි කාල සීමා සහිත පුහුණුව", done: "අවසන් කරන්න", complete: "අවසන්",
    reschedule: "නැවත සැලසුම් කරන්න", settings: "අධ්‍යයන සැකසුම්", empty: "සැලසුම් කළ වැඩ නැත.",
    activity: "ක්‍රියාකාරකම අරින්න", duration: "මි.",
    reason: { unassessed: "පාඩම කියවන්න", practice: "කෙටි පුහුණුව", timed: "බහුවරණ පත්‍රය",
      mistake: "වැරදි සමාලෝචනය", weekly: "සති සමාලෝචනය", readiness: "පළමුව කියවිය යුතු පාඩම" },
    readiness: "සාමාන්‍ය පෙළ සූදානම පරීක්ෂා කරන්න",
    title: "මගේ අධ්‍යයන සැලැස්ම", exam: "විභාග දිනය", subjects: "විෂයයන්", weekdays: "අධ්‍යයන දින",
    minutes: "දිනකට මිනිත්තු", timezone: "වේලා කලාපය", save: "සැලැස්ම සුරකින්න", loading: "සැලැස්ම ලබාගනිමින්…",
    failed: "සැලැස්ම ලබාගත නොහැක.", retry: "නැවත උත්සාහ කරන්න",
    saveFailed: "සැලැස්ම සුරැකිය නොහැක. නැවත උත්සාහ කරන්න.",
    pastExam: "අද හෝ ඉදිරි විභාග දිනයක් තෝරන්න.",
    subjectUnavailable: "තෝරාගත් විෂයක් ලබාගත නොහැක. පිටුව යාවත්කාලීන කර නැවත තෝරන්න.",
    invalidTimezone: "Asia/Colombo වැනි වලංගු වේලා කලාපයක් යොදන්න.",
    invalidPlan: "විභාග දිනය, අධ්‍යයන දින සහ දෛනික මිනිත්තු පරීක්ෂා කරන්න.",
    signInAgain: "සැලැස්ම සුරැකීමට නැවත පිවිසෙන්න.",
    studyDays: "අධ්‍යයන දින", available: "අධ්‍යයන මිනිත්තු", tasksDone: "අද අවසන් කළ වැඩ", planned: "අද සැලසුම් කළ මිනිත්තු",
    dailyBudget: "දෛනික අධ්‍යයන ඉලක්කය", revision: "පුනරීක්ෂණය", setup: "සැලැස්ම සෑදීමට විභාග දිනය, විෂයයන් හා කාලය තෝරන්න.",
    days: ["සඳු", "අඟ", "බදා", "බ්‍රහ", "සිකු", "සෙන", "ඉරි"],
  },
};

type Preferences = {
  exam_date: string; subject_ids: number[]; weekdays: number[]; daily_minutes: number; timezone: string;
};
type Calendar = {
  preferences: Preferences; today: string; days_remaining: number; study_days: number; study_minutes: number;
};
type Task = {
  key: string; kind: string; title: string; href: string; reason: keyof typeof copy.en.reason;
  minutes: number; scheduled_for: string | null; completed_at: string | null;
};
type Schedule = Calendar & { tasks: Task[]; lessons_completed: number; lessons_available: number };
type SaveError = "saveFailed" | "pastExam" | "subjectUnavailable" | "invalidTimezone" | "invalidPlan" | "signInAgain";

async function planSaveError(response: Response): Promise<SaveError> {
  if (response.status === 401) return "signInAgain";
  if (response.status !== 422) return "saveFailed";
  const detail: unknown = (await response.json().catch(() => null))?.detail;
  if (detail === "Choose an exam date today or in the future.") return "pastExam";
  if (detail === "One or more subjects are unavailable.") return "subjectUnavailable";
  if (Array.isArray(detail) && detail.some(issue => issue?.loc?.at?.(-1) === "timezone")) return "invalidTimezone";
  return "invalidPlan";
}

type View = "today" | "week" | "countdown";

async function fetchSchedule(signal?: AbortSignal, key?: string): Promise<Schedule> {
  const response = await api("/study-plan/" + (key ? "tasks/" + encodeURIComponent(key) : "schedule"), {
    method: key ? "PUT" : "POST", signal,
  });
  if (!response.ok) throw new Error();
  return response.json();
}

function endOfWeek(day: string) {
  const date = new Date(day + "T00:00:00Z");
  date.setUTCDate(date.getUTCDate() + (7 - date.getUTCDay()) % 7);
  return date.toISOString().slice(0, 10);
}

const initial: Preferences = {
  exam_date: "", subject_ids: [], weekdays: [0, 1, 2, 3, 4], daily_minutes: 45, timezone: "Asia/Colombo",
};

type PlannerProps = {
  language: Language; subjects: Subject[]; pathname: string; openExam: (id: number) => Promise<void>;
};

export function StudyPlanner(props: PlannerProps) {
  if (props.pathname.endsWith("/daily")) return <DailyRevision {...props} />;
  if (props.pathname.endsWith("/weekly")) return <WeeklyRevision {...props} />;
  return <Planner {...props} />;
}

function PlannerHeader({ title, art, children }: { title: string; art: number; children?: React.ReactNode }) {
  return <header className="planner-hero"><div><h1 className="page-title">{title}</h1>{children}</div><Sketch art={art}/></header>;
}

function Planner({ language, subjects, openExam }: PlannerProps) {
  const t = copy[language];
  const [settings, setSettings] = useState(initial);
  const [plan, setPlan] = useState<Calendar>();
  const [schedule, setSchedule] = useState<Schedule>();
  const [day, selectDay]=useState("");
  const [view, setView] = useState<View>("today");
  const [scheduleError, setScheduleError] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const [status, setStatus] = useState<"loading" | "ready" | "failed">("loading");
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState<SaveError>();
  const [reload, setReload] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    api("/study-plan", { signal: controller.signal }).then(async response => {
      if (!response.ok) throw new Error();
      const saved: Calendar | null = await response.json();
      if (controller.signal.aborted) return;
      if (saved) {
        setSettings(saved.preferences);
        setPlan(saved);
        try {
          const next = await fetchSchedule(controller.signal);
          if (!controller.signal.aborted) setSchedule(next);
        } catch {
          if (!controller.signal.aborted) setScheduleError(true);
        }
      }
      setStatus("ready");
    }).catch(() => { if (!controller.signal.aborted) setStatus("failed"); });
    return () => controller.abort();
  }, [reload]);

  function change<K extends keyof Preferences>(key: K, value: Preferences[K]) {
    setSettings(current => ({ ...current, [key]: value }));
  }

  function toggle(key: "subject_ids" | "weekdays", value: number) {
    change(key, settings[key].includes(value) ? settings[key].filter(item => item !== value) : [...settings[key], value]);
  }

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSaving(true);
    setSaveError(undefined);
    try {
      const response = await apiJson("/study-plan", "PUT", { ...settings, timezone: settings.timezone.trim() });
      if (!response.ok) {
        setSaveError(await planSaveError(response));
        return;
      }
      setPlan(await response.json());
      await updateSchedule();
    } catch {
      setSaveError("saveFailed");
    } finally {
      setSaving(false);
    }
  }

  async function updateSchedule(key?: string) {
    setRefreshing(true);
    setScheduleError(false);
    try {
      setSchedule(await fetchSchedule(undefined, key));
    } catch {
      setScheduleError(true);
    } finally {
      setRefreshing(false);
    }
  }

  const tasks = schedule?.tasks ?? [];
  const destination = view === "today" ? tasks.filter(task => task.scheduled_for === schedule?.today) :
    view === "week" && schedule ? tasks.filter(task => task.scheduled_for &&
      task.scheduled_for >= schedule.today && task.scheduled_for <= endOfWeek(schedule.today)) :
      tasks.filter(task => task.kind === "paper" && task.scheduled_for && !task.completed_at);
  const unscheduled = tasks.filter(task => !task.scheduled_for && !task.completed_at);
  const todays = tasks.filter(task=>task.scheduled_for===schedule?.today);
  const doneToday = todays.filter(task=>task.completed_at).length;
  const plannedMinutes = todays.reduce((total, task)=>total + task.minutes,0);

  function taskList(items: Task[], allowDone: boolean) {
    return items.length ? <ul className="plan-tasks planner-timeline">{items.map(task => {
      const Icon = task.kind === "paper" ? Clock3 : task.kind === "daily" || task.kind === "weekly" ? Layers : task.reason === "practice" ? ClipboardCheck : BookOpen;
      return <li key={task.key} data-done={!!task.completed_at}>
      <span className="planner-task-icon" aria-hidden="true"><Icon size={17}/></span><div>
        <strong>{task.kind === "daily" ? t.daily : task.kind === "weekly" ? t.weekly : task.title}</strong>
        <small>{t.reason[task.reason]} · {task.minutes} {t.duration}
          {view !== "today" && task.scheduled_for ? " · " + task.scheduled_for : ""}</small>
      </div>
      {task.completed_at ? <span className="plan-done"><Check size={16} />{t.complete}</span> :
        <><Link className="secondary" href={task.href}>{t.activity}<ArrowUpRight size={15} aria-hidden="true" /></Link>
        {allowDone && <button className="secondary" disabled={refreshing} onClick={() => void updateSchedule(task.key)}>{t.done}</button>}</>}
    </li>})}</ul> : <p className="learning-empty">{t.empty}</p>;
  }

  return <section className="learning-page planner-desk">
    <PlannerHeader title={t.title} art={7}>
      {plan ? <p><CalendarDays size={19} aria-hidden="true"/>{t.exam} <time dateTime={plan.preferences.exam_date}>{plan.preferences.exam_date}</time></p> : status==="ready" && <p>{t.setup}</p>}
      <Link href="/readiness" className="secondary planner-readiness"><Compass size={17} aria-hidden="true"/>{t.readiness}</Link>
    </PlannerHeader>
    <details className="class-report"><summary>{language === "si" ? "විභාග සූදානම් සැලැස්ම" : "Exam Sprint"}</summary><ExamSprint language={language} /></details>
    <WeeklyMock language={language} openExam={openExam} />
    <WeeklyReport language={language} />
    {schedule && <div className="planner-metrics">
      <div><CalendarCheck size={20} aria-hidden="true"/><span>{t.tasksDone}</span><strong>{doneToday} / {todays.length}</strong>
        {todays.length>0&&<progress max={todays.length} value={doneToday} aria-label={t.tasksDone}/>}</div>
      <div><Clock3 size={20} aria-hidden="true"/><span>{t.planned}</span><strong>{plannedMinutes}</strong></div>
      <div><Timer size={20} aria-hidden="true"/><span>{t.dailyBudget}</span><strong>{schedule.preferences.daily_minutes} <small>{t.duration}</small></strong></div>
    </div>}
    {status === "loading" && <p role="status">{t.loading}</p>}
    {status === "failed" && <div role="alert" className="catalogue-message">{t.failed}
      <button className="secondary" onClick={() => { setStatus("loading"); setReload(n => n + 1); }}>{t.retry}</button></div>}
    <div className="planner-layout" data-planned={!!schedule}>
    <div>
    {schedule && <section className="plan-board planner-agenda">
      <div className="plan-tools">
        <div className="segments" aria-label={t.title}>
          {(["today", "week", "countdown"] as const).map(tab =>
            <button key={tab} aria-pressed={tab === view} onClick={() => {selectDay("");setView(tab)}}>{t[tab]}</button>)}
        </div>
        <button className="secondary planner-reschedule" disabled={refreshing} onClick={() => void updateSchedule()}><RefreshCw size={15} aria-hidden="true"/>{t.reschedule}</button>
      </div>
      {view === "countdown" && <>
        <div className="plan-countdown"><strong>{schedule.days_remaining}</strong> {t.remaining}
          <span>{schedule.lessons_completed}/{schedule.lessons_available} {t.coverage}</span>
        </div>
        <h2>{t.timed}</h2>
      </>}
      {view==="week"&&<div className="study-week">
        {Array.from({length:7},(_,i)=>{
          const date=new Date(schedule.today+"T00:00:00Z");
          date.setUTCDate(date.getUTCDate()+i-(date.getUTCDay()+6)%7);
          const key=date.toISOString().slice(0,10);
          const list=tasks.filter(item=>item.scheduled_for===key);
          return <button key={key} disabled={!list.length} aria-pressed={day===key}
            aria-current={key===schedule.today?"date":undefined} onClick={()=>selectDay(day===key?"":key)}>
            {t.days[i]}<strong>{date.getUTCDate()}</strong>
            <small>{list.reduce((n,item)=>n+item.minutes,0)} {t.duration}</small>
          </button>
        })}
      </div>}
      {view==="countdown"&&schedule.lessons_available>0&&<progress className="study-coverage" aria-label={t.coverage} value={schedule.lessons_completed} max={schedule.lessons_available}/>}
      {taskList(view==="week"&&day?tasks.filter(item=>item.scheduled_for===day):destination, true)}
      {!!unscheduled.length && <details className="plan-unscheduled"><summary>{t.unscheduled} ({unscheduled.length})</summary>
        {taskList(unscheduled, false)}
      </details>}
    </section>}
    {scheduleError && <div className="catalogue-message" role="alert">{t.failed}
      <button className="secondary" disabled={refreshing} onClick={() => void updateSchedule()}>{t.reschedule}</button>
    </div>}
    </div>
    <aside className="planner-side">
    {schedule && <section className="planner-revision">
      <h2>{t.revision}</h2>
      <Link href="/study-plan/daily"><Layers size={19} aria-hidden="true"/>{t.daily}<ArrowUpRight size={16} aria-hidden="true"/></Link>
      <Link href="/study-plan/weekly"><CalendarDays size={19} aria-hidden="true"/>{t.weekly}<ArrowUpRight size={16} aria-hidden="true"/></Link>
    </section>}
    {status === "ready" && <details className="plan-preferences" open={!plan || undefined}>
      <summary>{t.settings}</summary><form className="stack planner-settings" onSubmit={save}>
      <label>{t.exam}<input type="date" value={settings.exam_date} required onChange={e => change("exam_date", e.target.value)} /></label>
      <fieldset><legend>{t.subjects}</legend><div className="planner-options">
        {subjects.map(subject => <label key={subject.id}><input type="checkbox"
          checked={settings.subject_ids.includes(subject.id)} onChange={() => toggle("subject_ids", subject.id)} />
          {language === "si" ? subject.name_si : subject.name_en}</label>)}
      </div></fieldset>
      <fieldset><legend>{t.weekdays}</legend><div className="planner-options">
        {t.days.map((day, i) => <label key={day}><input type="checkbox"
          checked={settings.weekdays.includes(i)} onChange={() => toggle("weekdays", i)} />{day}</label>)}
      </div></fieldset>
      <label>{t.minutes}<input type="number" min={10} max={720} required value={settings.daily_minutes}
        onChange={e => change("daily_minutes", Number(e.target.value))} /></label>
      <label>{t.timezone}<input required maxLength={80} value={settings.timezone} onChange={e => change("timezone", e.target.value)} /></label>
      {saveError && <p role="alert" className="error">{t[saveError]}</p>}
      {plan && <p className="plan-preview" role="status"><CalendarDays size={18} aria-hidden="true" />
        {plan.study_days} {t.studyDays} · {plan.study_minutes} {t.available}</p>}
      <button className="primary" type="submit" disabled={saving || !settings.weekdays.length || !settings.subject_ids.length}>{t.save}</button>
    </form></details>}
    </aside></div>
  </section>;
}

type DueQuestion = { id: number; title: string; subject: string; note_path?: string; due_on: string };

function DailyRevision({ language, subjects, openExam }: PlannerProps) {
  const t = copy[language];
  const [items, setItems] = useState<DueQuestion[]>();
  const [error, setError] = useState(false);
  const [starting, setStarting] = useState(false);
  const [empty, setEmpty] = useState(false);
  const [reload, setReload] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    api("/study-plan/daily", { signal: controller.signal }).then(async response => {
      if (!response.ok) throw new Error();
      const rows: DueQuestion[] = await response.json();
      if (!controller.signal.aborted) setItems(rows);
    }).catch(() => { if (!controller.signal.aborted) setError(true); });
    return () => controller.abort();
  }, [reload]);

  async function start() {
    setStarting(true);
    setError(false);
    setEmpty(false);
    try {
      const response = await api("/study-plan/daily", { method: "POST" });
      if (response.status === 409) { setEmpty(true); return; }
      if (!response.ok) throw new Error();
      const { id } = await response.json();
      await openExam(id);
    } catch {
      setError(true);
    } finally {
      setStarting(false);
    }
  }

  return <section className="learning-page planner-desk planner-revision-page">
    <PlannerHeader title={t.daily} art={13}><Link href="/study-plan">{t.title}</Link></PlannerHeader>
    {error && <div className="catalogue-message" role="alert">{t.failed}
      <button className="secondary" onClick={() => { setError(false); setReload(n => n + 1); }}>{t.retry}</button>
    </div>}
    {items?.length ? <>
      <ul className="plan-tasks">{items.map(item => {
        const subject = subjects.find(record => record.slug === item.subject);
        return <li key={item.id}>
          <div><strong>{item.note_path ? item.title : t.question + ' ' + item.title}</strong><small>
            {language === "si" ? subject?.name_si : subject?.name_en} · {item.due_on}
          </small></div>
          {item.note_path && <Link className="secondary" href={item.note_path + "#lesson-notes"}>{t.readNote}</Link>}
        </li>;
      })}</ul>
      <button className="primary" disabled={starting || empty} onClick={() => void start()}>{t.startReview}</button>
    </> : null}
    {(items?.length === 0 || empty) && <p role="status" className="learning-empty">{t.allCaughtUp}</p>}
    {!items && !error && <p role="status">{t.loading}</p>}
  </section>;
}


function WeeklyRevision({ language, openExam }: PlannerProps) {
  const t = copy[language];
  const [review, setReview] = useState<{
    week_of: string; lessons: string[]; mcqs: number; written: number; latest_session: number | null;
  }>();
  const [error, setError] = useState(false);
  const [starting, setStarting] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    api("/study-plan/weekly", { signal: controller.signal }).then(async response => {
      if (!response.ok) throw new Error();
      const value = await response.json();
      if (!controller.signal.aborted) setReview(value);
    }).catch(() => { if (!controller.signal.aborted) setError(true); });
    return () => controller.abort();
  }, []);

  async function open(session?: number) {
    setStarting(true);
    setError(false);
    try {
      if (session === undefined) {
        const response = await api("/study-plan/weekly", { method: "POST" });
        if (!response.ok) throw new Error();
        session = (await response.json()).id as number;
      }
      await openExam(session);
    } catch {
      setError(true);
    } finally {
      setStarting(false);
    }
  }

  return <section className="learning-page planner-desk planner-revision-page">
    <PlannerHeader title={t.weekly} art={7}><Link href="/study-plan">{t.title}</Link></PlannerHeader>
    {error && <p role="alert" className="error">{t.failed}</p>}
    {!review && !error && <p role="status">{t.loading}</p>}
    {review && <section className="lesson-shelf">
      <h2>{review.week_of}</h2>
      {review.mcqs || review.written ? <div className="weekly-content">
        <p>{review.mcqs} {t.mcqs} · {review.written} {t.written}</p>
        <ul>{review.lessons.map((lesson, i) => <li key={i}>{lesson}</li>)}</ul>
        <button className="primary" disabled={starting} onClick={() => void open()}>{t.startReview}</button>
      </div> : <p className="weekly-content">{t.noWeekly}</p>}
      {review.latest_session && <div className="weekly-content">
        <button className="secondary" disabled={starting}
          onClick={() => void open(review.latest_session ?? undefined)}>{t.previous}</button>
      </div>}
    </section>}
  </section>;
}
