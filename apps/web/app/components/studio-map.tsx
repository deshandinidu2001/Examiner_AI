import { ArrowUpRight, Maximize, Minus, Network, Plus, Search } from "lucide-react";
import { useState } from "react";
import type { StudioMaterials } from "../lib/studio-content";
import { StudioEmpty, StudioSource } from "./studio-ui";

export function StudioMap({ materials, title, si, onSource, jump }: {
  materials: StudioMaterials; title: string; si: boolean;
  onSource: (page: number) => void; jump: (page: number) => void;
}) {
  const [query, search] = useState("");
  const [chosen, choose] = useState("");
  const [zoom, scale] = useState(1);
  const text = query.normalize("NFC").trim().toLocaleLowerCase();
  const matches = materials.concepts.filter(concept=>[concept.title,...concept.points].some(item=>item.toLocaleLowerCase().includes(text)));
  const branches = matches.filter((concept, index)=>matches.findIndex(item=>item.title===concept.title)===index);
  const selected = branches.find(concept=>concept.title===chosen) ?? branches[0];
  if (!materials.concepts.length) return <StudioEmpty si={si}/>;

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
        <ul className="concept-branches">{branches.map(concept=><li key={concept.title}>
          <button type="button" aria-pressed={concept===selected} onClick={()=>choose(concept.title)}>{concept.title}</button>
        </li>)}</ul>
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
