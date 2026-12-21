import { useEffect, useRef } from "react";
import type { Subject, Language } from "../lib/api";
import type { ExamMode, Paper } from "../lib/exam";
import { Choice } from "./choice";

const modes = ["mcq","essay","full"] as const;
export function PaperBrowser({subject,language,mode,year,papers,go,onStart,disabled,error}:{
  subject:Subject;language:Language;mode?:ExamMode;year?:number;papers:Paper[]|undefined;
  go:(path:string)=>void;onStart:(setup:object)=>Promise<void>;disabled:boolean;error:boolean;
}) {
  const si = language==="si";
  const labels = si ? ["බහුවරණ පත්‍රය","රචනා පත්‍රය","සම්පූර්ණ පත්‍රය"] : ["MCQ Paper","Essay Paper","Full Paper"];
  const root = "/subjects/"+subject.slug+"/papers";
  const dialog = useRef<HTMLDialogElement>(null);
  const options = papers?.filter(p=>p.subject_id===subject.id && p.available_questions>0) ?? [];
  const available = options.filter(p=>p.type===(mode==="essay"?"essay":"mcq")).flatMap(p=>{
    const pair = mode==="full" ? options.find(e=>e.type==="essay" && e.document_id===p.document_id && e.year===p.year) : undefined;
    if (mode==="full" && !pair) return [];
    return [{ ...p, booklet:!!(pair??p).booklet, minutes:p.duration_minutes+(pair?.duration_minutes??0),
      count:p.available_questions+(pair?.available_questions??0) }];
  }).sort((a,b)=>b.year-a.year);
  const selected = available.find(p=>p.year===year);
  useEffect(()=>{ if(selected && !dialog.current?.open)dialog.current?.showModal(); },[selected]);
  const meta=(p:typeof available[number])=>si ? "ප්‍රශ්න "+p.count+" · විනාඩි "+p.minutes : p.count+" questions · "+p.minutes+" min";
  return <section className="choice-page">
    <h2 className="page-title">{mode? labels[modes.indexOf(mode)] : si?"ප්‍රශ්න පත්‍ර පුහුණුව":"Paper Practice"}</h2>
    {!mode ? <div className="choices">{modes.map((key,i)=><Choice key={key} art={[8,11,15][i]} label={labels[i]} onClick={()=>go(root+"/"+key)}/>)}</div> :
      !papers && !error ? <p role="status">{si?"පූරණය වෙමින්…":"Loading…"}</p> :
      !available.length ? <p>{si?"ප්‍රශ්න පත්‍ර නොමැත":"No playable papers yet."}</p> :
      <div className="year-grid">{available.map(p=><button key={p.id} className="year-card" onClick={()=>go(root+"/"+mode+"/"+p.year)}>
        <strong>{p.year}</strong>{meta(p)}
      </button>)}</div>}
    {(!mode || (papers && !available.length)) && <button className="secondary" onClick={() => go("/subjects/" + subject.slug + "/library")}>{si ? "පුස්තකාලය බලන්න" : "Browse PDFs in Library"}</button>}
    {year && papers && !selected && <p role="alert">{si?"පත්‍රය නොමැත":"Paper unavailable"}</p>}
    {mode && selected && <dialog ref={dialog} className="confirm" onCancel={event=>{event.preventDefault();if(!disabled)go(root+"/"+mode)}}>
      <p>{si?subject.name_si:subject.name_en}</p>
      <h3>{selected.year} {labels[modes.indexOf(mode)]}</h3>
      <p>{meta(selected)}</p>
      {error && <p role="alert">{si?"නැවත උත්සාහ කරන්න":"Couldn’t start. Try again."}</p>}
      <button className="secondary" disabled={disabled} onClick={()=>go(root+"/"+mode)}>{si?"අවලංගු කරන්න":"Cancel"}</button>
      <button className="primary" disabled={disabled} onClick={()=>onStart({mode,source:"paper",paper_id:selected.id,
        subject_id:subject.id,booklet:selected.booklet,timer_mode:"total_only"})}>{si?"අරඹන්න":"Start exam"}</button>
    </dialog>}
  </section>;
}
