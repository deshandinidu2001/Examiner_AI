import {useEffect,useRef,useState} from "react";
import {Headphones,Presentation,Layers,ClipboardCheck,NotebookPen,Network,X,Bookmark} from "lucide-react";
import {api,apiJson} from "../lib/api";
import type {LessonDetail} from "./lesson-desk";

type Review={interval:number;due:number;favourite:boolean};
type State={saved:string[];memo:string;slide:number;audio:number;cards:Record<string,Review>};
const tools=[Headphones,Presentation,Layers,ClipboardCheck,NotebookPen,Network];
const names=["Audio Overview","Slide Deck","Flashcards","Quiz","Short Note","Mind Map"];
export function Studio({lesson,si,start}:{lesson:LessonDetail;si:boolean;start:()=>void}){
 const labels=si?["ශ්‍රව්‍ය පාඩම","විනිවිදක","මතක පත්","ප්‍රශ්න","කෙටි සටහන","සංකල්ප සිතියම"]:names;
 const [tool,setTool]=useState(-1);
 const dialog=useRef<HTMLDialogElement>(null);
 const [state,setState]=useState<State>({saved:[],memo:"",slide:0,audio:0,cards:{}});
 const [failed,setFailed]=useState(false);
 const path="/lessons/"+lesson.id+"/studio";
 useEffect(()=>{
  const request=new AbortController();
  api(path,{signal:request.signal}).then(async response=>{
   if(!response.ok)throw Error();
   const value=await response.json();
   if(!request.signal.aborted && value.cards)setState(value);
  }).catch(()=>{if(!request.signal.aborted)setFailed(true)});
  return ()=>request.abort();
 },[path]);
 const pending=useRef(Promise.resolve());
 function save(change:Partial<State>){
  setState(old=>({...old,...change}));
  pending.current=pending.current.then(async()=>{
   const response=await apiJson(path,"PUT",change);
   if(!response.ok)throw Error();
  }).catch(()=>setFailed(true));
 }
 const pinned=state.saved.includes(names[tool]);
 function open(i:number){
  if(i===3){start();return}
  if(i===4){document.getElementById("lesson-notes")?.scrollIntoView();return}
  setTool(i);dialog.current?.showModal();
 }
 const blocks=lesson.content.blocks ?? [];
 const sections=lesson.content.sections.concat(lesson.content.examples);
 const slides=sections.map(s=>({title:s.title,text:s.paragraphs.join(" ")})).concat(
   blocks.map(b=>({title:b.title,text:b.paragraphs.join(" ")}))).filter(s=>s.text);
 return <>
 <details className="studio-panel" open><summary>{si?"අධ්‍යයන මෙවලම්":"Studio"}</summary>
 <div className="studio-grid">{tools.map((Icon,i)=><button key={i} disabled={i===3&&!lesson.mcqs&&!lesson.written}
 onClick={()=>open(i)}><Icon size={21}/>{labels[i]}{state.saved.includes(names[i])&&" ★"}</button>)}</div>
 {failed&&<small role="alert">{si?"සුරැකීම පරීක්ෂා කරන්න":"Check your connection to sync changes."}</small>}
 </details>
 <dialog className="studio-modal" ref={dialog} onClose={()=>setTool(-1)}>
 <div className="studio-tools"><h2>{labels[tool]}</h2>
 <button className="secondary" aria-pressed={pinned} aria-label={si?"සුරකින්න":"Save material"} onClick={()=>save({saved:pinned?state.saved.filter(s=>s!==names[tool]):[...state.saved,names[tool]]})}><Bookmark size={18} fill={pinned?"currentColor":"none"}/></button>
 <button className="secondary" aria-label={si?"වසන්න":"Close"} onClick={()=>dialog.current?.close()}><X size={18}/></button></div>
 {tool>=0&&<h3>{lesson.title}</h3>}
 {tool>=0&&slides.length===0&&<p>{lesson.description}</p>}
 </dialog>
 </>
}
