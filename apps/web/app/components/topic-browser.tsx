import { useEffect, useState } from "react";
import { ChevronRight, Search } from "lucide-react";
import type { Subject, Language } from "../lib/api";
import { examRequest } from "../lib/exam";
import type { ModelSelection } from "./model-picker";
import { Choice } from "./choice";

type Chapter={id:number;grade:number;name:string;chapter:string;sections:string[];years:Record<string,number>};
export function TopicBrowser({subject,language,pathname,go,start,busy,error,selection}:{
  selection:ModelSelection;
  start:(setup:object)=>Promise<void>;busy:boolean;error:boolean;
  subject:Subject;language:Language;pathname:string;go:(path:string)=>void;
}){
  const si=language==="si";
  const root="/subjects/"+subject.slug+"/mcqs";
  const [grade,id,source]=pathname.split("/").slice(4);
  const [topics,setTopics]=useState<Chapter[]>();
  const [search,setSearch]=useState("");
  const [failed,fail]=useState(false);
  const [retry,reload]=useState(0);
  useEffect(()=>{
    let active=true;
    examRequest<Chapter[]>("/exam/chapters?subject_id="+subject.id)
      .then(rows=>{if(active)setTopics(rows)}).catch(()=>{if(active)fail(true)});
    return ()=>{active=false};
  },[subject.id,retry]);
  const book=topics?.filter(c=>c.grade===Number(grade));
  const selected=book?.find(c=>c.id===Number(id));
  const label=(g:string)=>si?g+" ශ්‍රේණිය":"Grade "+g;
  const filtered=book?.filter(c=>[c.name,...c.sections].join(" ").toLowerCase().includes(search.trim().toLowerCase()));
  return <section className="choice-page contents-page">
    <p>{si?subject.name_si:subject.name_en}{grade && " / "+label(grade)}</p>
    <h2 className="page-title">{selected?.name ?? (grade?(si?"මාතෘකාව තෝරන්න":"Select a topic"):(si?"බහුවරණ පුහුණුව":"MCQ Practice"))}</h2>
    {!grade?<div className="choices grades">{["10","11"].map((g,i)=>
      <Choice key={g} label={label(g)} art={12+i} onClick={()=>{setSearch("");go(root+"/"+g)}}/>)}</div>
    :failed?<button className="secondary" onClick={()=>{fail(false);reload(retry+1)}}>{si?"නැවත උත්සාහ කරන්න":"Retry loading topics"}</button>
    :!book?<progress/>:!book.length || (id&&!selected)?<p>{si?"මෙම ශ්‍රේණියට පාඩම් නොමැත.":"No indexed topics for this grade or selection yet."}</p>
     :selected?<>
      {source==="past"?<YearPicker key={selected.id} si={si} item={selected} disabled={busy}
        submit={years=>start({mode:"mcq",source:"lecture",subject_id:subject.id,chapter_id:selected.id,years})}/>
       :source==="model"?<Generate key={selected.id} item={selected} subject={subject.id} si={si}
        selection={selection} start={start} busy={busy}/>
      :<div className="choices grades">
        {Object.keys(selected.years).length > 0 &&
          <Choice art={7} label={si?"පසුගිය බහුවරණ ප්‍රශ්න":"Past Paper MCQs"} onClick={()=>go(pathname+"/past")}/>}
        {!Object.keys(selected.years).length && !["mathematics", "english"].includes(subject.slug) &&
          <button className="secondary" onClick={()=>go("/subjects/"+subject.slug+"/papers/mcq")}>
            {si?"වර්ෂය අනුව බහුවරණ පත්‍ර":"Browse MCQ papers by year"}
          </button>}
        <Choice art={14} label={si?"ආදර්ශ ප්‍රශ්න":"Model MCQs"} onClick={()=>go(pathname+"/model")}/>
      </div>}
      {error && <p role="alert">{si?"නැවත උත්සාහ කරන්න":"Could not start. Refresh and try again."}</p>}
    </>
    :<>
      <label className="topic-search"><Search size={18}/><input type="search" placeholder={si?"පාඩම් සොයන්න":"Search topics"} value={search} onChange={e=>setSearch(e.target.value)}/></label>
      {!filtered?.length && <p>{si?"ප්‍රතිඵල නැත":"No matches"}</p>}
      {filtered?.map(c=><article key={c.id}>
        <button onClick={()=>go(root+"/"+grade+"/"+c.id)}>
          <b>{String(book.indexOf(c)+1).padStart(2,"0")}</b><strong>{c.name}</strong>
          <small>{Object.values(c.years).reduce((a,b)=>a+b,0)} MCQ</small><ChevronRight size={18}/>
        </button>
        {!!c.sections.length && <details><summary>{si?"උප මාතෘකා":"Sections"} · {c.sections.length}</summary>
          {c.sections.map(s=><p key={s}>{s}</p>)}</details>}
      </article>)}
    </>}
  </section>
}
function YearPicker({item,si,disabled,submit}:{item:Chapter;si:boolean;disabled:boolean;submit:(years:number[])=>void}){
  const years=Object.keys(item.years).map(Number).sort((a,b)=>b-a);
  const [picked,pick]=useState(years);
  const count=picked.reduce((sum,y)=>sum+item.years[y],0);
  if(!years.length)return <p>{si?"ගැළපෙන ප්‍රශ්න නොමැත":"No matching past-paper questions yet."}</p>;
  return <section className="year-picker">
    <div><strong>{si?"වර්ෂ තෝරන්න":"Select paper years"}</strong>
      <button onClick={()=>pick(years)}>{si?"සියල්ල":"Select all"}</button>
      <button onClick={()=>pick([])}>{si?"හිස් කරන්න":"Clear"}</button></div>
    {years.map(y=><label key={y}>
      <input type="checkbox" checked={picked.includes(y)} onChange={e=>pick(e.target.checked?[...picked,y]:picked.filter(n=>n!==y))}/>
      <strong>{y}</strong><small>{item.years[y]} MCQ</small>
    </label>)}
    <div><span aria-live="polite">{count} {si?"ප්‍රශ්න":"questions"} · {count}:00</span>
      <button className="primary" disabled={!count||disabled} onClick={()=>submit(picked)}>{si?"පුහුණුව අරඹන්න":"Start practice"}</button></div>
  </section>
}
function Generate({item,subject,si,selection,start,busy}:{item:Chapter;subject:number;si:boolean;selection:ModelSelection;start:(setup:object)=>Promise<void>;busy:boolean}){
  const [count,setCount]=useState(5);
  const [level,choose]=useState("mixed");
  const [ids,ready]=useState<number[]>();
  const [loading,wait]=useState(false);
  const [error,fail]=useState(false);
  const [chosen,select]=useState("");
  const models=selection.options?.models.filter(m=>m.available && m.id.startsWith("gemini-"));
  const model=chosen||models?.find(m=>m.id===selection.value)?.id||models?.[0]?.id;
  async function generate(){
    wait(true);fail(false);ready(undefined);
    try {
      const result=await examRequest<{ids:number[]}>("/practice/mcqs","POST",{subject_id:subject,
        chapter_id:item.id,count,difficulty:level,model});
      ready(result.ids);
    }catch{fail(true)}finally{wait(false)}
  }
  return <fieldset className="year-picker generate" disabled={loading||busy} onChange={()=>ready(undefined)}>
    <legend>{si?"ආදර්ශ ප්‍රශ්න":"Model MCQs"}</legend>
    <label>{si?"ප්‍රශ්න ගණන":"Questions"}<select value={count} onChange={e=>setCount(+e.target.value)}>
      {[5,10,15,20].map(n=><option key={n}>{n}</option>)}</select></label>
    <label>{si?"මට්ටම":"Difficulty"}<select value={level} onChange={e=>choose(e.target.value)}>
      {["easy","medium","hard","mixed"].map((v,i)=><option key={v} value={v}>{si?["පහසු","මධ්‍යම","අපහසු","මිශ්‍ර"][i]:["Easy","Medium","Hard","Mixed"][i]}</option>)}
    </select></label>
    {model?<label>{si?"AI ආකෘතිය":"AI model"}<select value={model} onChange={e=>select(e.target.value)}>
      {models?.map(m=><option key={m.id} value={m.id}>{m.name}</option>)}</select></label>
      :<p>{si?"Gemini ලබාගත නොහැක":"Gemini is unavailable. Check the server API key."}</p>}
    <button className={ids?.length?"secondary":"primary"} disabled={!model} onClick={generate}>
      {loading?(si?"තහවුරු කරමින්…":"Checking textbook evidence…"):(si?"ප්‍රශ්න සාදන්න":"Generate questions")}</button>
    {error && <p role="alert">{si?"Gemini නැවත උත්සාහ කරන්න":"Check Gemini quota or try another chapter."}</p>}
    {ids && <p role="status">{ids.length} / {count} {si?"තහවුරු කළ ප්‍රශ්න":"questions verified"}</p>}
    {!!ids?.length && <button className="primary" onClick={()=>start({source:"mixed",subject_id:subject,mode:"mcq",generated_ids:ids})}>
      {si?"පුහුණුව අරඹන්න":"Start practice"}</button>}
  </fieldset>
}
