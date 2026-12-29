import { ArrowUpRight, Maximize, Minus, Network, Plus, Search } from "lucide-react";
import { useState } from "react";
import { conceptHeading, type Concept, type StudioMaterials } from "../lib/studio-content";
import { StudioEmpty, StudioSource } from "./studio-ui";

export function StudioMap({ materials, title, si, onSource, jump }: {
  materials: StudioMaterials; title: string; si: boolean;
  onSource: (page: number) => void; jump: (page: number) => void;
}) {
  const [query, search] = useState("");
  const [chosen, choose] = useState("");
  const [zoom, scale] = useState(1);
  const text = query.normalize("NFC").trim().toLocaleLowerCase();
  const named = materials.concepts.filter(concept => concept.named !== false && conceptHeading(concept.title, materials.language));
  const matches = named.filter(concept =>
    [concept.group ?? "", concept.title, ...concept.points].some(item => item.toLocaleLowerCase().includes(text)));
  const branches = new Map<string, Concept>();
  for (const concept of matches) {
    const key = concept.title.toLocaleLowerCase();
    if (!branches.has(key)) branches.set(key, concept);
  }
  const groups = new Map<string, Concept[]>();
  for (const concept of branches.values()) {
    const group = concept.group ?? (materials.language === "si" ? "ප්‍රධාන සංකල්ප" : "Key concepts");
    groups.set(group, [...(groups.get(group) ?? []), concept]);
  }
  const selected = branches.get(chosen.toLocaleLowerCase()) ?? branches.values().next().value;
  if (!named.length) return <StudioEmpty si={si}>
    {si ? "සිතියමට එක් කළ හැකි සංකල්ප තවම නැත." : "This lesson has no named concepts to map yet."}
  </StudioEmpty>;

  return <section className="concept-study">
    <div className="studio-toolbar concept-controls studio-no-print">
      <label className="note-search"><Search size={17} aria-hidden="true"/>
        <input type="search" value={query} aria-label={si?"සංකල්පයක් සොයන්න":"Find a concept"}
          placeholder={si?"සංකල්පයක් සොයන්න…":"Find a concept…"} onChange={event=>search(event.target.value)}/></label>
      <div className="studio-toolbar">
        <button className="secondary" disabled={zoom<=.8} aria-label={si?"කුඩා කරන්න":"Zoom out"} onClick={()=>scale(Math.max(.8,zoom-.15))}><Minus size={17}/></button>
        <button className="secondary" onClick={()=>scale(1)}><Maximize size={16}/>{si?"මුල් ප්‍රමාණය":"Fit"}</button>
        <button className="secondary" disabled={zoom>=1.45} aria-label={si?"විශාල කරන්න":"Zoom in"} onClick={()=>scale(Math.min(1.45,zoom+.15))}><Plus size={17}/></button>
      </div>
    </div>
    {selected ? <div className="concept-map-layout">
      <div className="concept-network" style={{fontSize:`${zoom}rem`}} lang={materials.language}>
        <strong className="concept-root"><Network size={19} aria-hidden="true"/>{title}</strong>
        <div className="concept-groups">{Array.from(groups, ([group, concepts]) => <section className="concept-group" key={group}>
          <h3>{group}</h3>
          <ul className="concept-branches">{concepts.map(concept => <li key={concept.title}>
            <button type="button" aria-pressed={concept === selected} onClick={() => choose(concept.title)}>{concept.title}</button>
          </li>)}</ul>
        </section>)}</div>
      </div>
      <section className="concept-detail">
        <div lang={materials.language}><h3>{selected.title}</h3><ul>{selected.points.map(point=><li key={point}>{point}</li>)}</ul></div>
        <div className="studio-toolbar">
          {selected.page && <button className="primary" onClick={()=>jump(selected.page!)}>{si?"පාඩමේ කියවන්න":"Read in lesson"}<ArrowUpRight size={16}/></button>}
          <StudioSource page={selected.page} si={si} onOpen={onSource}/>
        </div>
      </section>
    </div> : <StudioEmpty si={si}>{si?"ගැළපෙන සංකල්පයක් නැත.":"No concepts match your search."}</StudioEmpty>}
  </section>;
}
