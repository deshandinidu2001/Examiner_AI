import { useState } from "react";

export function ConceptLab({slug,grade,chapter,points,si}:{
  slug:string; grade:number; chapter:string; points:string[]; si:boolean
}) {
  const [value,setValue]=useState(4);
  const [mass,setMass]=useState(2);
  const [active,setActive]=useState(0);
  const wave=grade===11 && chapter==="4";
  const force=grade===10 && chapter==="4";
  if(slug==="science" && grade===11 && chapter==="1")return <section className="concept-lab">
    <h2>{si?"ශාකයේ පරිවහනය":"Transport in plants"}</h2>
    <div className="segments">{(si?["ශෛලම","ප්ලෝයම"]:["Xylem","Phloem"]).map((name,i)=><button key={name} aria-pressed={i===active} onClick={()=>setActive(i)}>{name}</button>)}</div>
    <svg viewBox="0 0 330 190" role="img" aria-label={si?"ශාකයේ ද්‍රව්‍ය ගමන් මාර්ග":"Transport from roots or leaves"}>
      <g fill="#dcebd4" stroke="#40603c" strokeWidth="2">
      <path d="M158 85Q90 96 68 34Q145 31 158 85M170 66Q190 8 262 18Q244 80 170 66"/>
      <path d="M155 144V54Q165 45 175 54V144L209 176L165 154L121 176Z"/></g>
      <path d={active?"M232 39L169 67V146L194 165":"M135 165L161 146V86L94 52"} fill="none" stroke={active?"#a54416":"#1458ae"} strokeWidth="4" strokeDasharray="7 4" className="transport-flow"/>
      <path d={active?"M182 164L195 166L190 154":"M101 64L92 51L107 50"} stroke={active?"#a54416":"#1458ae"} strokeWidth="3" fill="none"/>
    </svg>
    <p aria-live="polite">{active?(si?"පත්‍රවල නිපදවූ සීනි ගබඩා කරන මුල් වෙත ගමන් කළ හැක.":"Sugars can move from a source leaf to a storage root. Other sinks may be above the leaf."):(si?"ජලය හා ඛනිජ ලවණ මුල්වල සිට පත්‍ර වෙත ගමන් කරයි.":"Water and dissolved minerals move from roots to leaves.")}</p>
  </section>;
  if(grade===11 && chapter==="2" && slug==="history")return <section className="concept-lab">
    <h2>{si?"කාල රේඛාව":"Transfer of power"}</h2>
    <div className="segments">{[1796,1815].map((year,i)=><button key={year} aria-pressed={i===active} onClick={()=>setActive(i)}>{year}</button>)}</div>
    <p aria-live="polite">{active?(si?"උඩරට ගිවිසුම":"The Kandyan Convention extended British control inland."):(si?"වෙරළබඩ ප්‍රදේශ බ්‍රිතාන්‍යයට යටත් විය.":"Britain took control of Dutch coastal possessions.")}</p>
  </section>;
  if(grade===10 && chapter==="1" && slug==="buddhism-education")return <section className="concept-lab">
    <h2>{si?"මධ්‍යම ප්‍රතිපදාව":"The Middle Way"}</h2>
    <label>{si?"මාර්ගය තෝරන්න":"Explore the three approaches"}
    <input type="range" min={0} max={2} value={active} onChange={e=>setActive(+e.target.value)}/></label>
    <output>{(si?["කාමසුඛල්ලිකානුයෝගය","මධ්‍යම ප්‍රතිපදාව","අත්තකිලමථානුයෝගය"]:["Indulgence","Middle Way","Severe self-denial"])[active]}</output>
    {active===1 && <p>{points[0]}</p>}
  </section>;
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
