"use client";

import Link from "next/link";
import { useEffect, useState, type FormEvent } from "react";
import type { Language } from "../lib/api";
import { examRequest } from "../lib/exam";
import { HistoryMap, type Coordinates } from "./history-map";
import { SkillDiagram } from "./skill-diagram";

const tracks = {
  history: ["History map marking", "ඉතිහාස සිතියම් ලකුණු කිරීම"],
  math: ["Mathematics method", "ගණිත විසඳුම් ක්‍රම"],
  science: ["Science diagrams", "විද්‍යා රූප සටහන්"],
};
type Track = keyof typeof tracks;
type Drill = { prompt: [string, string]; labels: [string, string][]; options: [string, string][]; count: number };
type Result = { points: boolean[]; solution: string[]; distance: number | null; target: Coordinates | null };

export function SkillsDesk({ language }: { language: Language }) {
  const l = language === "si" ? 1 : 0;
  const [track, setTrack] = useState<Track>("history");
  const [item, setItem] = useState(0);
  return <section className="staff-content skill-desk">
    <h1>{l ? "විෂය කුසලතා පුහුණුව" : "Subject skill practice"}</h1>
    <div className="tuition-actions">{(Object.keys(tracks) as Track[]).map(id => <button key={id} className="secondary" aria-pressed={track === id} onClick={() => {
      setTrack(id); setItem(0);
    }}>{tracks[id][l]}</button>)}</div>
    <DrillExercise key={`${track}/${item}`} track={track} item={item} language={language} choose={setItem} />
  </section>;
}

function DrillExercise({ track, item, language, choose }: {
  track: Track; item: number; language: Language; choose: (value: number) => void;
}) {
  const l = language === "si" ? 1 : 0;
  const [drill, setDrill] = useState<Drill>();
  const [pin, setPin] = useState<Coordinates>();
  const [result, setResult] = useState<Result>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const path = `/skills/${track}?item=${item}`;
  useEffect(() => {
    let active = true;
    void examRequest<Drill>(path).then(value => { if (active) setDrill(value); }).catch(reason => {
      if (active) setError(l ? "මෙම අභ්‍යාසය සඳහා Plus අවශ්‍ය විය හැකිය." : String(reason.message));
    });
    return () => { active = false; };
  }, [path, l]);
  async function score(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const fields = new FormData(event.currentTarget);
      setResult(await examRequest<Result>(path, "POST", pin
        ? { latitude: pin[0], longitude: pin[1] } : { values: Array.from(fields.values()).map(String) }));
    } catch { setError(l ? "පිළිතුර පරීක්ෂා කළ නොහැක." : "The answer couldn’t be checked."); }
    finally { setBusy(false); }
  }
  return <article className="class-report skill-card">
    <h2>{tracks[track][l]}</h2>
    {error && <p role="alert">{error} <Link href="/subscription">Plus</Link></p>}
    {!drill ? <button className="secondary" type="button" onClick={() => choose(0)}>{l ? "නොමිලේ අභ්‍යාසය" : "Free sample"}</button> : <>
      <p>{drill.prompt[l]}</p>
      {track === "history" && <HistoryMap point={pin} target={result?.target ?? undefined} place={value => { setPin(value); setResult(undefined); }} language={language} />}
      {track === "science" && <SkillDiagram item={item} label={drill.prompt[l]} />}
      <form className="tuition-form" onSubmit={score}>
        {drill.labels.map((part, index) => <label key={index}>{part[l]}
          {drill.options.length ? <select name={String(index)} required defaultValue="">
            <option value="">{l ? "තෝරන්න" : "Select a label"}</option>
            {drill.options.map(option => <option key={option[0]} value={option[0]}>{option[l]}</option>)}
          </select> : <input name={String(index)} required maxLength={40} />}
        </label>)}
        <button className="primary" disabled={busy || (track === "history" && !pin)}>{l ? "පිළිතුර බලන්න" : "Check answer"}</button>
      </form>
      {result && <div role="status"><strong>{result.points.filter(Boolean).length} / {result.points.length}</strong>
        {result.distance !== null && <p>{result.distance} km · {l ? "පිළිගත හැකි දුර" : "Accepted within"} 22 km</p>}
        {result.solution.length > 0 && <ol>{result.solution.map((solution, index) => <li key={index}>{result.points[index] ? "✓" : "✗"} {drill.options.find(option => option[0] === solution)?.[l] ?? solution}</li>)}</ol>}
      </div>}
      <div className="tuition-actions"><button className="secondary" disabled={item === 0} onClick={() => choose(item - 1)}>{l ? "පෙර" : "Previous"}</button>
        <span>{item + 1} / {drill.count}</span><button className="secondary" disabled={item + 1 >= drill.count} onClick={() => choose(item + 1)}>{l ? "ඊළඟ" : "Next exercise"}</button></div>
    </>}
  </article>;
}
