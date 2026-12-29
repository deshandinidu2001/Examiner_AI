import { ArrowLeft, ArrowRight, RotateCcw, Shuffle, Star } from "lucide-react";
import { useState } from "react";
import { recallPrompt, type StudioMaterials } from "../lib/studio-content";
import type { Review, State } from "./studio";
import { StudioEmpty, StudioSource } from "./studio-ui";

const blank: Review = { interval: 0, due: 0, favourite: false };
const levels = ["all", "due", "saved"] as const;

function shuffledIds(ids: string[]) {
  const shuffled = [...ids];
  for (let end=shuffled.length-1;end>0;end--) {
    const start = Math.floor(Math.random() * (end+1));
    [shuffled[end], shuffled[start]] = [shuffled[start], shuffled[end]];
  }
  return shuffled;
}

export function StudioCards({ materials, cards, save, si, onSource }: {
  materials: StudioMaterials; cards: State["cards"]; save: (cards: State["cards"]) => void;
  si: boolean; onSource: (page: number) => void;
}) {
  const [index, setIndex] = useState(0);
  const [revealed, setRevealed] = useState(false);
  const [filter, setFilter] = useState<typeof levels[number]>("all");
  const [now, setNow] = useState(Date.now);
  const [order, setOrder] = useState<string[]>([]);
  const bank = new Map(materials.concepts.flatMap(item => {
    const prompt = recallPrompt(item, materials.language);
    return prompt ? [[item.points[0].slice(0, 120), { ...item, prompt }]] as const : [];
  }));
  const ids = order.length ? order.filter(id=>bank.has(id)) : [...bank.keys()];
  const due = ids.filter(id => (cards[id]?.due ?? 0) <= now);
  const saved = ids.filter(id => cards[id]?.favourite);
  const stack = { all: ids, due, saved }[filter];
  const position = index % Math.max(stack.length, 1);
  const id = stack[position];
  const current = bank.get(id);
  const review = cards[id] ?? blank;
  const labels = si ? ["සියල්ල", "නියමිත", "සුරැකි"] : ["All", "Due", "Saved"];

  function move(next: number) {
    setIndex(next);
    setRevealed(false);
  }

  function rate(rating: number, timestamp: number) {
    const interval = Math.min(365, [0, 1, Math.max(3, review.interval*2), Math.max(7, review.interval*3)][rating]);
    save({ ...cards, [id]: { ...review, interval, due: timestamp + (interval ? interval*86400000 : 600000) } });
    setNow(timestamp);
    move(filter === "due" ? position : position+1);
  }

  return <section className="studio-cards">
    <div className="studio-toolbar recall-controls">
      <div className="studio-toolbar">{levels.map((level, i)=><button className="secondary" key={level}
        aria-pressed={filter===level} onClick={()=>{setFilter(level);move(0);}}>{labels[i]} <small>{[ids,due,saved][i].length}</small></button>)}</div>
      <button className="secondary" disabled={stack.length<2} onClick={()=>{setOrder(shuffledIds(ids));move(0);}}><Shuffle size={16}/>{si?"මිශ්‍ර කරන්න":"Shuffle"}</button>
    </div>
    {current ? <>
      <div className="recall-sheet" data-revealed={revealed}>
        <div className="recall-sheet-top"><span>{revealed?(si?"පිළිතුර":"Answer"):(si?"මතකයෙන් කියන්න":"Recall")}</span>
          <button className="secondary" aria-label={si?"මතක පත සුරකින්න":"Save flashcard"} aria-pressed={review.favourite}
            onClick={()=>save({...cards,[id]:{...review,favourite:!review.favourite}})}><Star size={17} fill={review.favourite?"currentColor":"none"}/></button></div>
        <div lang={materials.language}>{revealed ? current.points.map(point=><p key={point}>{point}</p>) : <p>{current.prompt}</p>}</div>
        <button className="primary" onClick={()=>setRevealed(value=>!value)}><RotateCcw size={16}/>
          {revealed?(si?"ප්‍රශ්නය බලන්න":"Show prompt"):(si?"පිළිතුර බලන්න":"Reveal answer")}</button>
      </div>
      <div className="studio-toolbar recall-controls">
        <div className="studio-toolbar"><button className="secondary" aria-label={si?"පෙර මතක පත":"Previous card"} disabled={stack.length<2} onClick={()=>move(position+stack.length-1)}><ArrowLeft size={17}/></button>
          <span role="status">{position+1} / {stack.length}</span><button className="secondary" aria-label={si?"ඊළඟ මතක පත":"Next card"} disabled={stack.length<2} onClick={()=>move(position+1)}><ArrowRight size={17}/></button></div>
        <StudioSource page={current.page} si={si} onOpen={onSource}/>
      </div>
      {revealed && <div className="recall-rating"><h3>{si?"ඔබට කොපමණ මතක ද?":"How well did you remember?"}</h3>
        <div className="studio-toolbar">{(si?["නැවත","අපහසු","හොඳයි","පහසු"]:["Again","Hard","Good","Easy"]).map((label, rating)=><button className="secondary" key={label} onClick={()=>rate(rating,Date.now())}>{label}</button>)}</div>
      </div>}
    </> : <StudioEmpty si={si}>{filter !== "all" && (filter === "due" ? (si ? "දැනට නියමිත මතක පත් නැත." : "No cards are due right now.")
      : (si ? "සුරැකි මතක පත් නැත." : "No saved flashcards yet.")) || undefined}</StudioEmpty>}
  </section>;
}
