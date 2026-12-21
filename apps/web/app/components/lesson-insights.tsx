import {useState,useEffect} from "react";
import Link from "next/link";
import {api,type Subject} from "../lib/api";
import {Sketch} from "./choice";
type Row={id:number;title:string;completed:boolean;saved:string[];checks:number};
export function LessonInsights({subject,si,library=false}:{subject?:Subject;si:boolean;library?:boolean}){
 const [rows,set]=useState<Row[]>([]);
 const id=subject?.id;
 useEffect(()=>{
  if(!id)return;
  const c=new AbortController();
  api("/lessons/insights?subject_id="+id,{signal:c.signal}).then(async r=>{
    const list=await r.json();
    if(r.ok&&Array.isArray(list)&&!c.signal.aborted)set(list);
  }).catch(()=>{});
  return ()=>c.abort();
 },[id]);
 if(!subject||!rows.length)return null;
 const base="/subjects/"+subject.slug+"/lessons";
 const done=rows.filter(r=>r.completed).length;
 const saved=rows.filter(r=>r.saved?.length);
 return <section className="study-summary">
 <Sketch art={library?4:3}/>
 {library?<details><summary>{si?"සුරැකි දෑ":"Saved in Studio"} · {saved.length}</summary>
 {saved.map(row=><div key={row.id}><strong>{row.title}</strong>{row.saved.map(name=>
 <Link key={name} href={base+"/"+row.id+"#studio-"+encodeURIComponent(name)}>{name} ↗</Link>)}</div>)}
 <Link href={base}>{si?"පාඩම්":"Learn Lessons"} →</Link></details>:
 <div><Link href={base}>{si?"කියවූ පාඩම්":"Lessons read"} · {done}/{rows.length} ↗</Link>
 <progress aria-label={si?"කියවූ පාඩම්":"Lessons read"} max={rows.length} value={done}/>
 <small>{si?"පුහුණු වාර":"Quick checks submitted"} · {rows.reduce((n,r)=>n+r.checks,0)}</small></div>}
 </section>
}
