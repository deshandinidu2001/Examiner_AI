import Link from "next/link";
import { CalendarDays, Check, ArrowUpRight } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import { api, type Language, type Subject } from "../lib/api";

const copy = {
  en: {
    today: "Today", week: "This Week", countdown: "Exam countdown", remaining: "days remaining",
    coverage: "lessons read", unscheduled: "Couldn’t fit before the exam", timed: "Upcoming timed practice",
    done: "Mark done", complete: "Done", reschedule: "Reschedule", settings: "Study preferences",
    empty: "No tasks scheduled.", activity: "Open activity", duration: "min",
    reason: { unassessed: "Read lesson", practice: "Quick check", timed: "Timed MCQ paper",
      mistake: "Review mistakes", weekly: "Weekly review" },
    title: "My Study Plan", exam: "Exam date", subjects: "Subjects", weekdays: "Study days",
    minutes: "Minutes per study day", timezone: "Time zone", save: "Save plan", loading: "Loading plan…",
    failed: "Couldn’t load your plan.", retry: "Try again",
    saveFailed: "Couldn’t save. Check the exam date, study days, subjects and time zone.",
    studyDays: "study days", available: "minutes available",
    days: ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
  },
  si: {
    today: "අද", week: "මෙම සතිය", countdown: "විභාගයට ඉතිරි කාලය", remaining: "දින ඉතිරි",
    coverage: "කියවූ පාඩම්", unscheduled: "විභාගයට පෙර සැලසුම් කළ නොහැකි වැඩ",
    timed: "ඉදිරි කාල සීමා සහිත පුහුණුව", done: "අවසන් කරන්න", complete: "අවසන්",
    reschedule: "නැවත සැලසුම් කරන්න", settings: "අධ්‍යයන සැකසුම්", empty: "සැලසුම් කළ වැඩ නැත.",
    activity: "ක්‍රියාකාරකම අරින්න", duration: "මි.",
    reason: { unassessed: "පාඩම කියවන්න", practice: "කෙටි පුහුණුව", timed: "බහුවරණ පත්‍රය",
      mistake: "වැරදි සමාලෝචනය", weekly: "සති සමාලෝචනය" },
    title: "මගේ අධ්‍යයන සැලැස්ම", exam: "විභාග දිනය", subjects: "විෂයයන්", weekdays: "අධ්‍යයන දින",
    minutes: "දිනකට මිනිත්තු", timezone: "වේලා කලාපය", save: "සැලැස්ම සුරකින්න", loading: "සැලැස්ම ලබාගනිමින්…",
    failed: "සැලැස්ම ලබාගත නොහැක.", retry: "නැවත උත්සාහ කරන්න",
    saveFailed: "සුරැකිය නොහැක. දිනය, දින, විෂයයන් සහ වේලා කලාපය පරීක්ෂා කරන්න.",
    studyDays: "අධ්‍යයන දින", available: "අධ්‍යයන මිනිත්තු",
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

export function StudyPlanner({ language, subjects }: { language: Language; subjects: Subject[] }) {
  const t = copy[language];
  const [settings, setSettings] = useState(initial);
  const [plan, setPlan] = useState<Calendar>();
  const [schedule, setSchedule] = useState<Schedule>();
  const [view, setView] = useState<View>("today");
  const [scheduleError, setScheduleError] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const [status, setStatus] = useState<"loading" | "ready" | "failed">("loading");
  const [saving, setSaving] = useState(false);
  const [saveFailed, setSaveFailed] = useState(false);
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
    setSaveFailed(false);
    try {
      const response = await api("/study-plan", { method: "PUT", body: JSON.stringify(settings) });
      if (!response.ok) throw new Error();
      setPlan(await response.json());
      await updateSchedule();
    } catch {
      setSaveFailed(true);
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

  function taskList(items: Task[], allowDone: boolean) {
    return items.length ? <ul className="plan-tasks">{items.map(task => <li key={task.key}>
      <div>
        <strong>{task.title}</strong>
        <small>{t.reason[task.reason]} · {task.minutes} {t.duration}
          {view !== "today" && task.scheduled_for ? " · " + task.scheduled_for : ""}</small>
      </div>
      {task.completed_at ? <span className="plan-done"><Check size={16} />{t.complete}</span> :
        <><Link className="secondary" href={task.href}>{t.activity}<ArrowUpRight size={15} aria-hidden="true" /></Link>
        {allowDone && <button className="secondary" disabled={refreshing} onClick={() => void updateSchedule(task.key)}>{t.done}</button>}</>}
    </li>)}</ul> : <p className="learning-empty">{t.empty}</p>;
  }

  return <section className="learning-page">
    <header className="learning-heading"><h1 className="page-title">{t.title}</h1></header>
    {status === "loading" && <p role="status">{t.loading}</p>}
    {status === "failed" && <div role="alert" className="catalogue-message">{t.failed}
      <button className="secondary" onClick={() => { setStatus("loading"); setReload(n => n + 1); }}>{t.retry}</button></div>}
    {schedule && <section className="plan-board">
      <div className="plan-tools">
        <div className="segments" aria-label={t.title}>
          {(["today", "week", "countdown"] as const).map(tab =>
            <button key={tab} aria-pressed={tab === view} onClick={() => setView(tab)}>{t[tab]}</button>)}
        </div>
        <button className="secondary" disabled={refreshing} onClick={() => void updateSchedule()}>{t.reschedule}</button>
      </div>
      {view === "countdown" && <>
        <div className="plan-countdown"><strong>{schedule.days_remaining}</strong> {t.remaining}
          <span>{schedule.lessons_completed}/{schedule.lessons_available} {t.coverage}</span>
        </div>
        <h2>{t.timed}</h2>
      </>}
      {taskList(destination, true)}
      {!!unscheduled.length && <details className="plan-unscheduled"><summary>{t.unscheduled} ({unscheduled.length})</summary>
        {taskList(unscheduled, false)}
      </details>}
    </section>}
    {scheduleError && <div className="catalogue-message" role="alert">{t.failed}
      <button className="secondary" disabled={refreshing} onClick={() => void updateSchedule()}>{t.reschedule}</button>
    </div>}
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
      {saveFailed && <p role="alert" className="error">{t.saveFailed}</p>}
      {plan && <p className="plan-preview" role="status"><CalendarDays size={18} aria-hidden="true" />
        {plan.study_days} {t.studyDays} · {plan.study_minutes} {t.available}</p>}
      <button className="primary" type="submit" disabled={saving || !settings.weekdays.length || !settings.subject_ids.length}>{t.save}</button>
    </form></details>}
  </section>;
}
