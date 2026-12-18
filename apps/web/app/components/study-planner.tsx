import { CalendarDays } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import { api, type Language, type Subject } from "../lib/api";

const copy = {
  en: {
    title: "My Study Plan", exam: "Exam date", subjects: "Subjects", weekdays: "Study days",
    minutes: "Minutes per study day", timezone: "Time zone", save: "Save plan", loading: "Loading plan…",
    failed: "Couldn’t load your plan.", retry: "Try again",
    saveFailed: "Couldn’t save. Check the exam date, study days, subjects and time zone.",
    studyDays: "study days", available: "minutes available",
    days: ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
  },
  si: {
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
const initial: Preferences = {
  exam_date: "", subject_ids: [], weekdays: [0, 1, 2, 3, 4], daily_minutes: 45, timezone: "Asia/Colombo",
};

export function StudyPlanner({ language, subjects }: { language: Language; subjects: Subject[] }) {
  const t = copy[language];
  const [settings, setSettings] = useState(initial);
  const [plan, setPlan] = useState<Calendar>();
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
    } catch {
      setSaveFailed(true);
    } finally {
      setSaving(false);
    }
  }

  return <section className="learning-page">
    <header className="learning-heading"><h1 className="page-title">{t.title}</h1></header>
    {status === "loading" && <p role="status">{t.loading}</p>}
    {status === "failed" && <div role="alert" className="catalogue-message">{t.failed}
      <button className="secondary" onClick={() => { setStatus("loading"); setReload(n => n + 1); }}>{t.retry}</button></div>}
    {status === "ready" && <form className="stack planner-settings" onSubmit={save}>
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
    </form>}
  </section>;
}
