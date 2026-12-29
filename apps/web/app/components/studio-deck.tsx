import { ArrowLeft, ArrowRight, Maximize, Printer } from "lucide-react";
import { useRef, useState } from "react";
import type { StudioMaterials } from "../lib/studio-content";
import { Sketch } from "./choice";
import { LessonFigure } from "./lesson-figure";
import { StudioEmpty, StudioSource } from "./studio-ui";

export function StudioDeck({ materials, si, initial, store, onSource }: {
  materials: StudioMaterials; si: boolean; initial: number; store: (position: number) => void; onSource: (page: number) => void;
}) {
  const slides = materials.concepts;
  const [index, setIndex] = useState(Math.max(0, Math.min(initial, slides.length - 1)));
  const [fullscreenError, setFullscreenError] = useState(false);
  const frame = useRef<HTMLElement>(null);
  const gesture = useRef<{ x: number; y: number } | null>(null);
  const slide = slides[index];
  if (!slide) return <StudioEmpty si={si}/>;

  function go(next: number) {
    if (next < 0 || next >= slides.length) return;
    setIndex(next);
    store(next);
  }

  async function fullscreen() {
    setFullscreenError(false);
    try {
      if (document.fullscreenElement) await document.exitFullscreen();
      else if (frame.current?.requestFullscreen) await frame.current.requestFullscreen();
      else setFullscreenError(true);
    } catch { setFullscreenError(true); }
  }

  return <section className="studio-deck" ref={frame} tabIndex={0} aria-label={si ? "විනිවිදක" : "Slide presentation"}
    onKeyDown={event=>{
      if (!["ArrowLeft", "ArrowRight"].includes(event.key)) return;
      event.preventDefault(); go(index+(event.key==="ArrowRight"?1:-1));
    }}>
    <div className="studio-toolbar studio-no-print">
      <div className="studio-toolbar"><button className="secondary" aria-label={si?"පෙර විනිවිදකය":"Previous slide"} disabled={!index} onClick={()=>go(index-1)}><ArrowLeft size={17}/></button>
        <span role="status">{index+1} / {slides.length}</span>
        <button className="secondary" aria-label={si?"ඊළඟ විනිවිදකය":"Next slide"} disabled={index===slides.length-1} onClick={()=>go(index+1)}><ArrowRight size={17}/></button></div>
      <div className="studio-toolbar"><button className="secondary" onClick={()=>void fullscreen()}><Maximize size={16}/>{si?"පූර්ණ තිරය":"Fullscreen"}</button>
        <button className="secondary" onClick={()=>window.print()}><Printer size={16}/>{si?"මුද්‍රණය":"Print"}</button></div>
    </div>
    {fullscreenError && <p role="alert">{si ? "පූර්ණ තිරය ලබාගත නොහැක." : "Fullscreen is unavailable here."}</p>}
    <div className="studio-deck-grid">
      <ol className="deck-thumbnails studio-no-print">{slides.map((item, position)=><li key={position}>
        <button type="button" aria-current={index===position?"step":undefined} onClick={()=>go(position)}>
          <span>{position+1}</span><strong lang={materials.language}>{item.title}</strong>
        </button>
      </li>)}</ol>
      <div className="deck-stage" data-illustration={!!slide.image}
        onTouchStart={event=>{const touch=event.touches[0];gesture.current={x:touch.clientX,y:touch.clientY};}}
        onTouchEnd={event=>{const touch=event.changedTouches[0];const start=gesture.current;gesture.current=null;
          if(start && Math.abs(touch.clientX-start.x)>60 && Math.abs(touch.clientY-start.y)<45)go(index+Math.sign(start.x-touch.clientX));}}>
        <div lang={materials.language}><h3>{slide.title}</h3><ul>{slide.points.map(point=><li key={point}>{point}</li>)}</ul></div>
        {slide.image ? <LessonFigure key={slide.image} path={slide.image} label={slide.title} unavailable={si ? "මුල් පෙළපොත් පිටුව බලන්න." : "See the original textbook page."}/> : <Sketch art={13}/>}
        <StudioSource page={slide.page} si={si} onOpen={onSource}/>
      </div>
    </div>
    <div className="studio-print-deck" lang={materials.language}>{slides.map((item, position)=><section key={position}>
      <h3>{item.title}</h3><ul>{item.points.map(point=><li key={point}>{point}</li>)}</ul>
      {item.page && <p>{si?"පිටුව":"Page"} {item.page}</p>}
    </section>)}</div>
  </section>;
}
