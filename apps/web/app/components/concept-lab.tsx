import { useState } from "react";

export function ConceptLab({slug,grade,chapter,points,si}:{
  slug:string; grade:number; chapter:string; points:string[]; si:boolean
}) {
  const [value,setValue]=useState(4);
  const [mass,setMass]=useState(2);
  const [active,setActive]=useState(0);
  const wave=grade===11 && chapter==="4";
  const force=grade===10 && chapter==="4";
  if(slug==="science" && (wave || force)) return <section className="concept-lab">
    <h2>{wave ? "v = fλ" : "F = ma"}</h2>
    <svg viewBox="0 0 340 116" role="img" aria-label={wave?"Wave over one second":"Force acting on a block"}>
      <path d="M10 55H330" stroke="#928bb9" strokeDasharray="3 4"/>
      {wave ? <polyline fill="none" stroke="#5148a5" strokeWidth="2.5" points={Array.from({length:321},(_,x)=>[10+x,55-40*Math.sin(x/320*value*2*Math.PI)].join(",")).join(" ")}/> :
        <g><rect x="20" y="22" width="80" height="66" rx="6" fill="#eac88a"/><text x="42" y="60">{mass} kg</text>
          <path d={"M100 55h"+value*20+"m-9 -8l9 8 -9 8"} stroke="#5148a5" strokeWidth="4" fill="none"/></g>}
    </svg>
    <label>{wave?"f":"F"} = {value} {wave?"Hz":"N"}<input type="range" min="1" max="10" value={value} onChange={e=>setValue(+e.target.value)}/></label>
    <label>{wave?"λ":"m"} = {mass} {wave?"m":"kg"}<input type="range" min="1" max="10" value={mass} onChange={e=>setMass(+e.target.value)}/></label>
    <output>{wave?"v = "+value*mass+" m/s":"a ≈ "+(value/mass).toFixed(2)+" m/s²"}</output>
  </section>;
  if(points.length<2)return null;
  return <section className="concept-lab"><h2>{si?"සංකල්ප සබඳතා":"Concept links"}</h2>
    <div className="segments">{points.map((point,i)=><button key={i} aria-pressed={i===active}
      onClick={()=>setActive(i)}>{point.split(" ").slice(0,4).join(" ")}…</button>)}</div>
    <p aria-live="polite" key={active}>{points[active]}</p></section>
}
