"use client";
import {LessonInsights} from "./lesson-insights";
import {useEffect,useState} from "react";
import {Bar,BarChart,Line,LineChart,ResponsiveContainer,Tooltip,XAxis,YAxis} from "recharts";
import { ArrowUpRight, ClipboardCheck, Clock3, Target } from "lucide-react";
import type {Language,Subject} from "../lib/api";
import {examRequest,timerLabel} from "../lib/exam";
import {Sketch} from "./choice";

type Item={id:number;number:number;topic?:string;chapter?:number;grade?:number;time:number|null;awarded:number|null;possible:number;skipped:boolean};
type Entry={id:number;paper:number|null;year:number|null;mode:string;date:string;seconds:number;earned:number;possible:number;ai:boolean;pending:boolean;items:Item[]};
const signed=(n:number)=>(n>0?"+":"")+Number(n.toFixed(2));
const key=(a:Entry)=>[a.paper,a.mode,a.possible,a.ai,...a.items.map(q=>q.id+"/"+q.possible).sort()].join(":");
const correct=(q:Item)=>q.awarded===q.possible;
function groups<T>(items:T[],group:(x:T)=>string){
  const index=new Map<string,T[]>();
  for(const item of items){
    const k=group(item);
    if(!index.has(k))index.set(k,[]);
    index.get(k)!.push(item);
  }
  return [...index.values()];
}
function Chart({rows,title,line=false,si}:{rows:{name:string;value:number}[];title:string;line?:boolean;si:boolean}){
  const axes=<><XAxis dataKey="name" fontSize={11} tickMargin={6}/><YAxis width={44} fontSize={11}/><Tooltip/></>;
  return <figure className="report-card">
    <figcaption>{title}</figcaption>
    <ResponsiveContainer width="100%" height={195} minWidth={0}>
      {line?<LineChart data={rows}>{axes}<Line name={title} dataKey="value" stroke="#51459e" strokeWidth={3} isAnimationActive={false}/></LineChart>
        :<BarChart data={rows}>{axes}<Bar name={title} dataKey="value" fill="#6258ab" maxBarSize={44} radius={[6,6,0,0]} isAnimationActive={false}/></BarChart>}
    </ResponsiveContainer>
    <details className="report-chart-data"><summary>{si ? "ප්‍රස්තාර දත්ත" : "Chart data"}</summary>
      <dl>{rows.map((row,i)=><div key={i}><dt>{row.name}</dt><dd>{row.value}</dd></div>)}</dl>
    </details>
  </figure>
}
function Comparison({list,si}:{list:Entry[];si:boolean}){
  const [from,first]=useState(0);
  const [to,last]=useState(list.length-1);
  const a=list[from],b=list[to];
  const changes=b.items.map(q=>({q,old:a.items.find(x=>x.id===q.id)!}));
  const labels=si?["වැඩි","අඩු","සමාන"]:["Improved","Declined","Unchanged"];
  return <section className="report-card">
    <h3>{si?"සසඳන්න":"Compare attempts"}</h3>
    <div className="report-tools">
      {[from,to].map((v,i)=><select key={i} aria-label={(si?"වාරය ":"Attempt ")+(i+1)} value={v}
        onChange={e=>(i?last:first)(+e.target.value)}>
        {list.map((x,j)=><option key={x.id} disabled={i?j<=from:j>=to} value={j}>#{j+1} · {x.earned}/{x.possible}</option>)}
      </select>)}
    </div>
    <strong>{signed(b.earned-a.earned)} {si?"ලකුණු":"marks"} · {signed(100*(b.earned-a.earned)/a.possible)} {si?"ප්‍රතිශත ඒකක":"percentage points"} · {signed(b.seconds-a.seconds)} s</strong>
    <p>{labels.map((l,i)=>l+" "+changes.filter(({q,old})=>Math.sign(Number(q.awarded)-Number(old.awarded))===[1,-1,0][i]).length).join(" · ")}</p>
    <details><summary>{si?"ප්‍රශ්න":"Questions"}</summary>
      {changes.map(({q,old})=><p key={q.id}>{q.id<0?"II ":""}Q{q.number}　{old.awarded} → {q.awarded} / {q.possible}</p>)}
    </details>
  </section>
}
export function ProgressDesk({language,subject,go,review}:{language:Language;subject:Subject;go:(path:string)=>void;review:(id:number)=>Promise<void>}){
  const si=language==="si";
  const tabs=si?["දළ විශ්ලේෂණය","පසුගිය පත්‍ර","මාතෘකා","වැරදි","ඉතිහාසය"]:["Overview","Past papers","Topics","Mistakes","Attempt history"];
  const modes:Record<string,string>=si?{mcq:"බහුවරණ",full:"සම්පූර්ණ",essay:"රචනා",single:"තනි",topic:"මාතෘකා",model:"ආදර්ශ"}:
    {mcq:"MCQ",full:"Full",essay:"Essay",single:"Single question",topic:"Topic",model:"Model"};
  const [tab,show]=useState(0);
  const [all,set]=useState<Entry[]>([]);
  const [year,pick]=useState("");
  const [mode,type]=useState("");
  const [date,since]=useState("");
  const [busy,wait]=useState(true);
  const [failed,fail]=useState(false);
  const [more,next]=useState<number>();
  const [cursor,load]=useState<number>();
  const [request,retry]=useState(0);
  useEffect(()=>{
    let active=true;
    examRequest<Record<string,Entry>>("/progress/"+subject.id+(cursor?"?before="+cursor:""))
      .then(data=>{
        if(!active)return;
        const rows=Object.values(data);
        set(old=>[...rows,...old.filter(existing=>!rows.some(row=>row.id===existing.id))]);
        next(rows.length===50?Math.min(...Object.keys(data).map(Number)):undefined);
      }).catch(()=>{if(active)fail(true)}).finally(()=>{if(active)wait(false)});
    return ()=>{active=false};
  },[subject.id,cursor,request]);
  const records=all.filter(a=>(!year||a.year===+year)&&(!mode||a.mode===mode)&&(!date||Date.parse(a.date)>=Date.parse(date+"T00:00:00+05:30")));
  const papers=records.filter(r=>r.paper&&!r.pending&&r.possible>0);
  const sets=groups(papers,key);
  const observations=records.flatMap(a=>a.items.filter(q=>q.awarded!==null).map(q=>({...q,session:a.id,year:a.year})));
  const timed=observations.filter(q=>q.time!==null);
  const points=groups(observations.filter(q=>q.topic),q=>String(q.chapter??q.topic));
  const hasFilters=Boolean(year||mode||date);
  const empty=!records.length||tab===1&&!records.some(a=>a.paper)||tab===2&&!points.length||tab===3&&!observations.some(q=>!correct(q));
  function clearFilters(){pick("");type("");since("")}
  const open=(id:number)=>review(id).catch(()=>fail(true));
  const title=(a:Entry)=>[a.year,modes[a.mode],a.ai?(si?"AI ඇස්තමේන්තුව":"AI estimate"):""].filter(Boolean).join(" · ");
  const history=(a:Entry)=><button className="timeline" key={a.id} onClick={()=>open(a.id)}>
    <strong>{title(a)}</strong><time>{new Date(a.date).toLocaleDateString(si?"si-LK":"en-GB",{timeZone:"Asia/Colombo"})}</time>
    <span>{timerLabel(a.seconds)}</span><b>{a.pending?(si?"අසම්පූර්ණ":"Partial")+(a.possible?" · "+a.earned+" / "+a.possible:""):a.earned+" / "+a.possible} ↗</b></button>;
  const distribution=si?["නිවැරදි","වැරදි","මඟ හැරුණු"]:["Correct","Incorrect","Skipped"];
  return <section className="report-page progress-desk">
    <header className="progress-hero"><div>
      <p>{si?subject.name_si:subject.name_en}</p><h2 className="page-title">{si?"ප්‍රගතිය":"Progress"}</h2>
    </div><Sketch art={9}/></header>
    <LessonInsights si={si} subject={subject}/>
    <div className="progress-controls">
    <div className="segments" aria-label={si?"ප්‍රගති දර්ශන":"Progress views"}>{tabs.map((t,i)=><button key={t} aria-pressed={i===tab} onClick={()=>show(i)}>{t}</button>)}</div>
    <div className="report-tools progress-filters">
      <select aria-label={si?"වර්ෂය":"Year"} value={year} onChange={e=>pick(e.target.value)}>
        <option value="">{si?"සියලු වර්ෂ":"All years"}</option>
        {[...new Set(all.map(a=>a.year))].filter(Boolean).map(y=><option key={y}>{y}</option>)}
      </select>
      <select aria-label={si?"වර්ගය":"Type"} value={mode} onChange={e=>type(e.target.value)}>
        <option value="">{si?"සියල්ල":"All types"}</option>
        {Object.keys(modes).map(m=><option key={m} value={m}>{modes[m]}</option>)}
      </select>
      <label>{si?"සිට":"From"} <input type="date" value={date} onChange={e=>since(e.target.value)}/></label>
      {hasFilters&&<button className="secondary" onClick={clearFilters}>{si?"පෙරහන් ඉවත් කරන්න":"Clear filters"}</button>}
    </div>
    </div>
    {failed && <div className="catalogue-message" role="alert">{si?"ප්‍රගතිය ලබාගත නොහැක.":"Could not load this report."}
      <button className="secondary" onClick={()=>{fail(false);wait(true);retry(n=>n+1);}}>{si?"නැවත උත්සාහ කරන්න":"Try again"}</button>
    </div>}
    {busy && <progress aria-label={si?"ප්‍රගතිය ලබාගනිමින්":"Loading progress"}/>}
    {more && <p>{si?"පූරණය කළ වාර පමණි":"Totals cover loaded attempts only."}</p>}
    {more && <button className="secondary" disabled={busy} onClick={()=>{wait(true);load(more)}}>{si?"පෙර වාර":"Load earlier attempts"}</button>}
    {!busy&&!failed&&empty&&<section className="progress-empty">
      <Sketch art={8}/><div><h3>{si?"ගැළපෙන ප්‍රතිඵල නැත":"No matching results yet."}</h3>
        {!hasFilters&&<button className="secondary" onClick={()=>go(`/subjects/${subject.slug}/papers`)}>{si?"පත්‍ර පුහුණුව අරින්න":"Open Paper Practice"} <ArrowUpRight size={15} aria-hidden="true"/></button>}
      </div>
    </section>}
    {tab===0 && !!records.length && <>
      <div className="progress-metrics">
        <div><ClipboardCheck size={21} aria-hidden="true"/><span>{si?"ඇගයූ පත්‍ර":"Graded papers"}</span><strong>{papers.length}</strong></div>
        <div><Clock3 size={21} aria-hidden="true"/><span>{si?"මුළු කාලය":"Total time"}</span><strong>{timerLabel(records.reduce((s,r)=>s+r.seconds,0))}</strong></div>
        {!!timed.length&&<div><Target size={21} aria-hidden="true"/><span>{si?"ප්‍රශ්නයකට තත්පර":"Seconds per question"}</span><strong>{Math.round(timed.reduce((s,q)=>s+Number(q.time),0)/timed.length)}</strong></div>}
      </div>
      <div className="report-grid">
        {!!observations.length && <Chart si={si} title={si?"පිළිතුරු":"Answers"} rows={distribution.map((name,i)=>({name,value:observations.filter(q=>(q.skipped?2:correct(q)?0:1)===i).length}))}/>}
        <Chart si={si} title={si?"කාලය (මිනිත්තු)":"Minutes per attempt"} rows={records.map(a=>({name:"#"+a.id,value:+(a.seconds/60).toFixed(1)}))}/>
        {groups(papers,a=>a.mode+"-"+a.possible+"-"+a.ai).map(g=><Chart si={si} key={g[0].id} title={modes[g[0].mode]+" · %"} rows={g.map(a=>({name:a.year+" #"+a.id,value:Math.round(100*a.earned/a.possible)}))}/>)}
      </div>
      {timed.sort((a,b)=>Number(b.time)-Number(a.time)).slice(0,3).map(q=><p key={q.session+"-"+q.id}>{si?"දිගුම කාලය":"Most time"} · #{q.session} Q{q.number} · {q.time}s</p>)}
    </>}
    {tab===1&&records.filter(a=>a.paper&&a.pending).map(history)}
    {tab===1&&sets.map(g=><section className="report-paper-set" key={g[0].id}>
      <h3>{title(g[0])} · {si?"සාමාන්‍ය":"Mean"} {+(g.reduce((s,a)=>s+a.earned,0)/g.length).toFixed(2)} · {si?"හොඳම":"Best"} {Math.max(...g.map(a=>a.earned))}/{g[0].possible}</h3>
      {g.map(history)}
      {g.length>1&&<><Chart si={si} line title={title(g[0])} rows={g.map((a,i)=>({name:"#"+(i+1),value:a.earned}))}/>
        <Comparison key={g.map(a=>a.id).join()} list={g} si={si}/></>}
    </section>)}
    {tab===2&&points.sort((a,b)=>(a[0].grade??99)-(b[0].grade??99)).map(g=>{
      const q=g[0],score=g.filter(correct).length,rate=Math.round(score*100/g.length);
      const attempted=g.filter(item=>!item.skipped).length;
      return <section className="report-card" key={q.chapter??q.topic}>
        <h3>{q.grade&&q.grade+" · "}{q.topic}</h3>
        <p>{attempted} {si?"පිළිතුරු දුන්":"answered"} · {g.length} {si?"නිරීක්ෂණ":"observations"}
          {g.length>=5 && rate<50 && <strong> · {si?"නැවත පුහුණු වන්න":"Needs practice"}</strong>}</p>
        <meter min="0" max="100" value={rate} aria-label={q.topic}/> {rate}% · {score}/{g.length} · {si?"අවසන්":"Latest"} {g.at(-1)?.awarded}/{g.at(-1)?.possible}
        {q.chapter&&<button className="secondary" onClick={()=>go("/subjects/"+subject.slug+"/mcqs/"+q.grade+"/"+q.chapter)}>{si?"පුහුණු වන්න":"Practise"}</button>}
      </section>})}
    {tab===3&&groups(observations.filter(q=>!correct(q)),q=>q.id<0?q.session+"-"+q.id:String(q.id)).sort((a,b)=>b.length-a.length).map(g=>{
      const q=g.at(-1)!;
      return <button key={q.session+"-"+q.id} className="timeline" onClick={()=>open(q.session)}><strong>{q.year} Q{q.number} · {q.topic}</strong>
        <span>{g.length} × · {distribution[2]} {g.filter(x=>x.skipped).length}</span>{si?"බලන්න":"Review"} ↗</button>})}
    {tab===4&&records.reverse().map(history)}
  </section>
}
