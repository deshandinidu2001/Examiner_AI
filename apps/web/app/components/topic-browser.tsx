import { useEffect, useState } from "react";
import { ChevronRight, Search } from "lucide-react";
import type { Subject, Language } from "../lib/api";
import { examRequest } from "../lib/exam";
import { Choice } from "./choice";

type Chapter={id:number;grade:number;name:string;chapter:string;sections:string[];years:Record<string,number>};
export function TopicBrowser({subject,language,pathname,go}:{
  subject:Subject;language:Language;pathname:string;go:(path:string)=>void;
}){
  const si=language==="si";
  const root="/subjects/"+subject.slug+"/mcqs";
  const [grade,id]=pathname.split("/").slice(4);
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
    :selected?<p>{selected.sections.join(" · ")}</p>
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
