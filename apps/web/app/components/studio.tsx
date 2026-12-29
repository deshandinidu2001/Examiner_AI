import {useEffect,useMemo,useRef,useState} from "react";
import {Headphones,Presentation,Layers,ClipboardCheck,NotebookPen,Network,X,Bookmark,ChevronDown,BookOpen} from "lucide-react";
import {api,apiJson} from "../lib/api";
import {LessonFigure} from "./lesson-figure";
import type {LessonDetail} from "./lesson-desk";
import {lessonMaterials} from "../lib/studio-content";
import {StudioEmpty} from "./studio-ui";
import {StudioAudio} from "./studio-audio";

export type Review={interval:number;due:number;favourite:boolean};
export type State={saved:string[];memo:string;slide:number;audio:number;cards:Record<string,Review>};
const tools=[Headphones,Presentation,Layers,ClipboardCheck,NotebookPen,Network];
const names=["Audio Overview","Slide Deck","Flashcards","Quiz","Short Note","Mind Map"];
export function Studio({lesson,si,start,onSource}:{lesson:LessonDetail;si:boolean;start:()=>void;onSource:(page:number)=>void}){
 const labels=si?["ශ්‍රව්‍ය පාඩම","විනිවිදක","මතක පත්","ප්‍රශ්න","කෙටි සටහන","සංකල්ප සිතියම"]:names;
 const [tool,setTool]=useState(()=>typeof window==="undefined"?-1:names.findIndex(n=>window.location.hash==="#studio-"+encodeURIComponent(n)));
 const dialog=useRef<HTMLDialogElement>(null);
 const trigger=useRef<HTMLElement|null>(null);
 const [state,setState]=useState<State>({saved:[],memo:"",slide:0,audio:0,cards:{}});
 const [failed,setFailed]=useState(false);
 const materials=useMemo(()=>lessonMaterials(lesson),[lesson]);
 const path="/lessons/"+lesson.id+"/studio";
 useEffect(()=>{
  const request=new AbortController();
  api(path,{signal:request.signal}).then(async response=>{
   if(!response.ok)throw Error();
   const value=await response.json();
   if(!request.signal.aborted && value.cards){
    setState(value);
    if(names.some(n=>window.location.hash==="#studio-"+encodeURIComponent(n)))dialog.current?.showModal();
   }
  }).catch(()=>{if(!request.signal.aborted){setFailed(true);if(window.location.hash.startsWith("#studio-"))dialog.current?.showModal()}});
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
  if(!dialog.current?.open){
   trigger.current=document.activeElement instanceof HTMLElement?document.activeElement:null;
   dialog.current?.showModal();
  }
  setTool(i);
 }
 function showSource(page:number){dialog.current?.close();onSource(page)}
 const slides=materials.concepts.map(concept=>({...concept,text:concept.points.join(" ")}));
 const toolTitle=labels[tool];
 return <>
 <details className="studio-panel studio-launcher" open><summary><BookOpen size={19} aria-hidden="true"/>{si?"අධ්‍යයන මෙවලම්":"Studio"}<ChevronDown size={16} aria-hidden="true"/></summary>
 <div className="studio-grid">{tools.map((Icon,i)=><button key={i} type="button" onClick={()=>open(i)}>
 <Icon size={18} aria-hidden="true"/><span>{labels[i]}{state.saved.includes(names[i])&&<span aria-hidden="true"> ★</span>}</span></button>)}</div>
 {failed&&<small role="alert">{si?"සුරැකීම පරීක්ෂා කරන්න":"Check your connection to sync changes."}</small>}
 </details>
 <dialog className="studio-modal studio-workspace" ref={dialog} aria-labelledby="studio-workspace-title" onClose={()=>{
  setTool(-1);
  if(window.location.hash.startsWith("#studio-"))window.history.replaceState(window.history.state,"",window.location.pathname);
  trigger.current?.focus();
 }}>
 <header className="studio-workspace-header"><div><p>{toolTitle}</p><h2 id="studio-workspace-title" lang={materials.language}>{lesson.title}</h2></div>
 <div className="studio-actions">
 <button className="secondary" aria-pressed={pinned} aria-label={si?"සුරකින්න":"Save material"} onClick={()=>save({saved:pinned?state.saved.filter(s=>s!==names[tool]):[...state.saved,names[tool]]})}><Bookmark size={18} fill={pinned?"currentColor":"none"}/></button>
 <button className="secondary" aria-label={si?"වසන්න":"Close"} onClick={()=>dialog.current?.close()}><X size={18}/></button></div></header>
 <div className="studio-workspace-main">
 <nav className="studio-nav" aria-label={si?"අධ්‍යයන මෙවලම්":"Studio tools"}>{tools.map((Icon,i)=><button type="button" key={names[i]}
   aria-current={tool===i?"page":undefined} onClick={()=>open(i)}><Icon size={17} aria-hidden="true"/>{labels[i]}</button>)}</nav>
 <div className="studio-pane" key={tool}>
 {tool===5&&<MapView lesson={lesson} close={()=>dialog.current?.close()} start={start}/>}
 {tool===4&&<Notes key={state.memo} lesson={lesson} text={state.memo} update={memo=>save({memo})} si={si}/>}
 {tool===3&&<Drill path={"/lessons/"+lesson.id+"/drill"} start={start} si={si}/>}
 {tool===2&&<Cards lesson={lesson} cards={state.cards} save={cards=>save({cards})}/>}
 {tool===1&&(slides.length>0?<Deck slides={slides} initial={state.slide} store={slide=>save({slide})}/>:<StudioEmpty si={si}/>)}
 {tool===0&&<StudioAudio materials={materials} si={si} initial={state.audio} store={audio=>save({audio})} onSource={showSource}/>}
 {tool>=0&&!slides.length&&lesson.content.references[0]&&<button className="secondary studio-source-link" onClick={()=>showSource(lesson.content.references[0].pdf_page)}>{si?"මුල් පෙළපොත":"Open textbook"}</button>}
 </div></div>
 </dialog>
 </>
}


function Deck({slides,initial,store}:{slides:{title:string;text:string;image?:string}[];initial:number;store:(i:number)=>void}){
 const [at,setAt]=useState(Math.min(initial,slides.length-1));
 const panel=useRef<HTMLElement>(null);
 function step(i:number){if(i>=0&&i<slides.length){setAt(i);store(i)}}
 const start=useRef(0);
 return <section ref={panel} tabIndex={0} onKeyDown={e=>{
 if(e.key==="ArrowRight")step(at+1);
 if(e.key==="ArrowLeft")step(at-1);
 }} onTouchStart={e=>{start.current=e.touches[0].clientX}} onTouchEnd={e=>{
 const dx=start.current-e.changedTouches[0].clientX;if(Math.abs(dx)>60)step(at+Math.sign(dx));
 }}>
 <div className="studio-tools">
 <button className="secondary" onClick={()=>step(at-1)} disabled={!at}>←</button>
 {at+1} / {slides.length}
 <button className="secondary" onClick={()=>step(at+1)} disabled={at===slides.length-1}>→</button>
 <button className="secondary" onClick={()=>document.fullscreenElement?document.exitFullscreen():panel.current?.requestFullscreen()}>⛶</button>
 <button className="secondary" onClick={()=>window.print()}>PDF</button>
 </div>
 {slides.map((s,i)=><div className="lesson-slide" key={i} hidden={i!==at}><h3>{s.title}</h3>
 {i===at&&s.image&&<LessonFigure path={s.image} label={s.title} unavailable="Open textbook" />}
 <p>{s.text.split(/(?<=[.!?])\s+/u).slice(0,2).join(" ")}</p>
 <details><summary>Notes</summary>{s.text}</details></div>)}
 <div className="studio-tools">{slides.map((s,i)=><button className="secondary" key={i} title={s.title} aria-pressed={i===at} onClick={()=>step(i)}>{i+1}</button>)}</div>
 </section>
}


function Cards({lesson,cards,save}:{lesson:LessonDetail;cards:State["cards"];save:(cards:State["cards"])=>void}){
 const [at,setAt]=useState(0);
 const [back,flip]=useState(false);
 const [filter,choose]=useState("All");
 const [now,clock]=useState(()=>Date.now());
 const [order,shuffle]=useState<number[]>([]);
 const lines=[...lesson.content.key_theory,...lesson.content.sections.flatMap(s=>s.paragraphs),
 ...(lesson.content.blocks??[]).flatMap(b=>b.paragraphs)];
 const bank=Array.from(new Set(lines)).filter(p=>p.length>30).map(p=>{
 const words=p.split(/\s+/);
 const term=words.filter(w=>w.length>=5).sort((a,b)=>b.length-a.length)[0];
 return {id:p.slice(0,120),front:term?p.replaceAll(term,"_____"):lesson.title,back:p};
 }).slice(0,32);
 const stack=(order.length?order.map(i=>bank[i]):bank).filter(c=>filter==="All"||
  (filter==="Saved"?cards[c.id]?.favourite:(cards[c.id]?.due??0)<=now));
 const current=at%Math.max(1,stack.length);
 const item=stack[current];
 const record=cards[item?.id]??{interval:0,due:0,favourite:false};
 function update(change:Partial<Review>){save({...cards,[item.id]:{...record,...change}})}
 function move(i:number){flip(false);setAt(i)}
 return <section>
 <div className="studio-tools">{["All","Due","Saved"].map(f=><button key={f} className="secondary" aria-pressed={filter===f} onClick={()=>{choose(f);move(0)}}>{f}</button>)}
 <button className="secondary" onClick={()=>{shuffle(bank.map((_,i)=>i).sort(()=>Math.random()-.5));move(0)}}>Shuffle</button></div>
 {item?<><button className="recall" onClick={()=>flip(!back)} key={String(back)+item.id}>{back?item.back:item.front}</button>
 <div className="studio-tools"><button className="secondary" onClick={()=>move(current+stack.length-1)}>←</button>
 {current+1}/{stack.length}<button className="secondary" onClick={()=>move(current+1)}>→</button>
 <button className="secondary" aria-pressed={record.favourite} onClick={()=>update({favourite:!record.favourite})}>★</button>
 </div>
 {back&&<div className="studio-tools">{["Again","Hard","Good","Easy"].map((label,i)=>
 <button key={i} className="secondary" onClick={()=>{
 const interval=Math.min(365,[0,1,Math.max(3,record.interval*2),Math.max(7,record.interval*3)][i]);
 update({interval,due:Date.now()+(interval?interval*86400000:600000)});
 clock(Date.now());move(filter==="Due"?current:current+1);
 }}>{label}</button>)}</div>}</>:<p>0 cards</p>}
 </section>
}


type Question={id:number;stem:string;why:string;page:number;options:{id:number;text:string;correct:boolean}[]};
function Drill({path,start,si}:{path:string;start:()=>void;si:boolean}){
 const [items,load]=useState<Question[]>();
 const [index,advance]=useState(0);
 const [answers,record]=useState<Record<number,number>>({});
 useEffect(()=>{api(path).then(r=>r.ok?r.json():[]).then(load).catch(()=>load([]))},[path]);
 const item=items?.[index];
 const missed=items?.filter(q=>!q.options.some(o=>o.id===answers[q.id]&&o.correct))??[];
 return <section>
 <button className="primary" onClick={start}>{si?"කාලය සහිත පුහුණුව":"Timed check · save score"}</button>
 {item?<><p>{si?"පුහුණුව":"Self-test"} · {index+1} / {items?.length}</p><h3>{item.stem}</h3>
 {item.options.map(o=><button key={o.id} className="secondary drill-option" disabled={!!answers[item.id]}
 onClick={()=>record({...answers,[item.id]:o.id})}>{answers[item.id]?(o.correct?"✓ ":o.id===answers[item.id]?"✗ ":""):""}{o.text}</button>)}
 {answers[item.id]&&<div role="status"><p>{item.why} · PDF {item.page}</p>
 <button className="primary" onClick={()=>advance(index+1)}>{si?"ඊළඟ":"Next"} →</button></div>}</>
 :items?.length?<><h3>{items.length-missed.length} / {items.length}</h3>
 {missed.length>0&&<button className="secondary" onClick={()=>{load(missed);advance(0);record({})}}>Retry mistakes</button>}</>:null}
 </section>
}


function Notes({lesson,text,update,si}:{lesson:LessonDetail;text:string;update:(s:string)=>void;si:boolean}){
 const [draft,setDraft]=useState(text);
 const [level,choose]=useState<"short"|"medium"|"detailed">("short");
 const [query,find]=useState("");
 const entries=lesson.content.notes[level]??[];
 const sections=lesson.content.blocks??[];
 const detail=level==="short"?[]:sections.flatMap(b=>b.paragraphs.slice(0,level==="medium"?1:3));
 const lines=[...entries,...detail].filter(s=>s.toLowerCase().includes(query.toLowerCase()));
 return <section>
 <div className="studio-tools">{(["short","medium","detailed"] as const).map((v,i)=>
 <button key={v} className="secondary" aria-pressed={level===v} onClick={()=>choose(v)}>{si?["කෙටි","මධ්‍යම","විස්තරාත්මක"][i]:v}</button>)}
 <button className="secondary" onClick={()=>window.print()}>PDF</button></div>
 <input type="search" placeholder={si?"සොයන්න":"Search notes"} onChange={e=>find(e.target.value)}/>
 {lines.map((s,i)=><p key={i}>{s}</p>)}
 <label>{si?"මගේ සටහන්":"My annotations"}<textarea maxLength={8000} value={draft} onChange={e=>setDraft(e.target.value)}/></label>
 <button className="primary" onClick={()=>update(draft)}>{si?"සුරකින්න":"Save annotations"}</button>
 </section>
}


function MapView({lesson,close,start}:{lesson:LessonDetail;close:()=>void;start:()=>void}){
 const [query,search]=useState("");
 const [zoom,scale]=useState(1);
 const branches=lesson.content.blocks?.length?lesson.content.blocks:lesson.content.sections;
 return <section><div className="studio-tools"><input type="search" placeholder="Find a concept" onChange={e=>search(e.target.value)}/>
 <button className="secondary" onClick={()=>scale(Math.max(.6,zoom-.2))}>−</button>
 <button className="secondary" onClick={()=>scale(1)}>Fit</button>
 <button className="secondary" onClick={()=>scale(Math.min(2,zoom+.2))}>+</button>
 <button className="secondary" onClick={()=>window.print()}>PDF</button>
 {(lesson.mcqs>0||lesson.written>0)&&<button className="secondary" onClick={start}>Quiz</button>}</div>
 <div className="map-window"><div className="map-tree" style={{fontSize:zoom+"rem"}}>
 <strong>{lesson.description}</strong>
 <div>{branches.map((b,i)=>[b.title,...b.paragraphs].join(" ").toLowerCase().includes(query.toLowerCase())&&
 <details key={i}><summary>{b.title}</summary><p>{b.paragraphs[0]}</p>
 {"page" in b&&typeof b.page==="number"&&<button className="secondary" onClick={()=>{close();window.dispatchEvent(new CustomEvent("lesson-jump",{detail:b.page}))}}>↗ {b.page}</button>}</details>)}</div>
 </div></div></section>
}
