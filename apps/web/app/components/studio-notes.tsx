import { NotebookPen, Printer, Save, Search } from "lucide-react";
import { useState } from "react";
import type { StudioMaterials } from "../lib/studio-content";
import { StudioEmpty, StudioSource } from "./studio-ui";

const levels = [{ max: 4, points: 1 }, { max: 10, points: 2 }, { max: 24, points: 3 }];

export function StudioNotes({ materials, si, memo, onSave, onSource }: {
  materials: StudioMaterials; si: boolean; memo: string; onSave: (memo: string) => Promise<boolean>; onSource: (page: number) => void;
}) {
  const [level, choose] = useState(0);
  const [query, setQuery] = useState("");
  const [draft, setDraft] = useState<string>();
  const [status, setStatus] = useState<"idle" | "saving" | "saved" | "error">("idle");
  const labels = si ? ["කෙටි", "මධ්‍යම", "විස්තරාත්මක"] : ["Short", "Medium", "Detailed"];
  const search = query.normalize("NFC").trim().toLocaleLowerCase();
  const sets = materials.concepts.slice(0, levels[level].max).flatMap(concept => {
    const titleMatch = concept.title.toLocaleLowerCase().includes(search);
    const points = concept.points.slice(0, levels[level].points).filter(point => titleMatch || point.toLocaleLowerCase().includes(search));
    return points.length ? [{ ...concept, points }] : [];
  });

  async function save() {
    setStatus("saving");
    const success = await onSave((draft ?? memo).normalize("NFC"));
    setStatus(success ? "saved" : "error");
  }

  return <section className="studio-notes">
    <div className="studio-toolbar note-controls studio-no-print">
      <div className="studio-toolbar">{labels.map((label,i)=><button className="secondary" key={label} aria-pressed={i===level} onClick={()=>choose(i)}>{label}</button>)}</div>
      <button className="secondary" onClick={()=>window.print()}><Printer size={16}/>{si?"මුද්‍රණය":"Print"}</button>
    </div>
    <div className="studio-note-grid">
      <div className="note-material">
        <label className="note-search studio-no-print"><Search size={17} aria-hidden="true"/>
          <input type="search" aria-label={si?"සටහන් සොයන්න":"Search notes"} placeholder={si?"සටහන් සොයන්න…":"Search notes…"}
            value={query} onChange={event=>setQuery(event.target.value)}/></label>
        {sets.length ? sets.map((concept,index)=><section className="note-section" key={`${concept.page ?? 0}-${index}`}>
          <h3 lang={materials.language}>{concept.title}</h3>
          <ul lang={materials.language}>{concept.points.map(point=><li key={point}>{point}</li>)}</ul>
          <StudioSource page={concept.page} si={si} onOpen={onSource}/>
        </section>) : <StudioEmpty si={si}>{search && (si?"ගැළපෙන සටහන් නැත.":"No notes match your search.") || undefined}</StudioEmpty>}
      </div>
      <section className="note-personal studio-no-print">
        <h3><NotebookPen size={19} aria-hidden="true"/>{si?"මගේ සටහන්":"My annotations"}</h3>
        <textarea aria-label={si?"මගේ සටහන්":"My annotations"} maxLength={8000} rows={7} value={draft ?? memo}
          placeholder={si?"ඔබගේ වචනවලින් ලියන්න…":"Write a reminder in your own words…"}
          onChange={event=>{setDraft(event.target.value);if(status!=="saving")setStatus("idle");}}/>
        <button className="primary" disabled={status==="saving" || (draft??memo)===memo} onClick={()=>void save()}><Save size={16}/>{si?"සුරකින්න":"Save annotations"}</button>
        {status==="saved"&&<p role="status">{si?"සුරකින ලදී":"Saved"}</p>}
        {status==="error"&&<p role="alert">{si?"සුරැකිය නොහැක. නැවත උත්සාහ කරන්න.":"Could not save. Try again."}</p>}
      </section>
    </div>
  </section>;
}
