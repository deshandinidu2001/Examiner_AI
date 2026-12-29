import { Headphones, Pause, Play, RotateCcw, SkipBack, SkipForward } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import type { StudioMaterials } from "../lib/studio-content";
import { StudioEmpty, StudioSource } from "./studio-ui";

const wave = [15, 26, 41, 22, 56, 77, 42, 62, 36, 24, 55, 83, 96, 57, 32, 49, 76, 55, 37, 65, 46, 28, 48, 29, 16];

export function StudioAudio({ materials, si, initial, store, onSource }: {
  materials: StudioMaterials; si: boolean; initial: number; store: (position: number) => void; onSource: (page: number) => void;
}) {
  const [all, setAll] = useState(initial >= 5);
  const [speed, setSpeed] = useState(1);
  const [position, setPosition] = useState(initial);
  const [status, setStatus] = useState<"idle" | "playing" | "paused" | "error">("idle");
  const [voices, setVoices] = useState<SpeechSynthesisVoice[]>([]);
  const sequence = useRef(0);
  const segments = materials.concepts.slice(0, all ? undefined : 5);
  const index = Math.min(position, Math.max(0, segments.length - 1));
  const current = segments[index];
  const voice = voices.find(item => item.lang.toLowerCase().split("-")[0] === materials.language);
  const sourceLanguage = materials.language === "si" ? "සිංහල" : "English";

  useEffect(() => {
    const synth = window.speechSynthesis;
    if (!synth) return;
    const update = () => setVoices(synth.getVoices());
    update();
    synth.addEventListener("voiceschanged", update);
    const revision = sequence;
    return () => { revision.current += 1; synth.cancel(); synth.removeEventListener("voiceschanged", update); };
  }, []);

  function stop() {
    sequence.current += 1;
    window.speechSynthesis?.cancel();
    setStatus("idle");
  }

  function seek(next: number) {
    stop();
    setPosition(next);
    store(next);
  }

  function play() {
    if (!voice || !current) return;
    const synth = window.speechSynthesis;
    if (status === "playing") { synth.pause(); setStatus("paused"); return; }
    if (status === "paused") { synth.resume(); setStatus("playing"); return; }
    stop();
    const revision = sequence.current;
    function speak(at: number) {
      if (sequence.current !== revision) return;
      const segment = segments[at];
      if (!segment) { setStatus("idle"); return; }
      setStatus("playing");
      setPosition(at);
      store(at);
      const speech = new SpeechSynthesisUtterance(segment.points.join(" "));
      speech.lang = voice!.lang;
      speech.voice = voice!;
      speech.rate = speed;
      speech.onend = () => speak(at + 1);
      speech.onerror = () => { if (sequence.current === revision) setStatus("error"); };
      synth.speak(speech);
    }
    speak(index);
  }

  if (!current) return <StudioEmpty si={si}/>;
  return <section className="audio-study">
    <div className="audio-surface">
      <div className="audio-track-title"><Headphones size={21} aria-hidden="true" />
        <div><span lang={materials.language}>{sourceLanguage}</span><h3 lang={materials.language}>{current.title}</h3></div>
      </div>
      <div className="audio-wave" aria-hidden="true">{wave.map((height, i) => <i key={i}
        data-played={i < (index + 1) / segments.length * wave.length} style={{ height: `${height}%` }}/>)}</div>
      <div className="audio-position"><input type="range" aria-label={si ? "ශ්‍රව්‍ය කොටස" : "Audio section"}
        min={0} max={Math.max(0, segments.length - 1)} value={index} onChange={event => seek(Number(event.target.value))}/>
        <span>{index + 1} / {segments.length}</span></div>
      <div className="audio-actions studio-no-print">
        <button className="secondary" aria-label={si?"පළමු කොටස":"Restart"} onClick={()=>seek(0)}><RotateCcw size={17}/></button>
        <button className="secondary" aria-label={si?"පෙර කොටස":"Previous audio section"} disabled={!index} onClick={()=>seek(index-1)}><SkipBack size={17}/></button>
        <button className="primary" disabled={!voice} onClick={play}>
          {status === "playing" ? <Pause size={18}/> : <Play size={18}/>}
          {status === "playing" ? (si ? "නවත්වන්න" : "Pause") : status === "paused" ? (si ? "දිගටම" : "Resume") : (si ? "වාදනය" : "Play")}
        </button>
        <button className="secondary" aria-label={si?"ඊළඟ කොටස":"Next audio section"} disabled={index===segments.length-1} onClick={()=>seek(index+1)}><SkipForward size={17}/></button>
      </div>
      <div className="audio-settings studio-no-print">
        <label>{si ? "කොටස්" : "Sections"}<select value={all ? "all" : "overview"} onChange={event=>{seek(0);setAll(event.target.value==="all");}}>
          <option value="overview">{si ? "දළ හැඳින්වීම" : "Overview"}</option><option value="all">{si ? "සියල්ල" : "All sections"}</option>
        </select></label>
        <label>{si ? "වේගය" : "Speed"}<select value={speed} onChange={event=>{stop();setSpeed(Number(event.target.value));}}>
          {[.75,1,1.25,1.5,2].map(value=><option key={value} value={value}>{value}×</option>)}
        </select></label>
      </div>
      {!voice && <p className="audio-status" role="status">{si ? "මෙම භාෂාවට හඬක් ලබාගත නොහැක. පහත පාඨය කියවන්න." : "This device has no voice for the lesson language. Read the transcript below."}</p>}
      {status === "error" && <p role="alert">{si ? "හඬ වාදනය කළ නොහැක." : "Playback failed. Try again or read the transcript."}</p>}
    </div>
    <section className="audio-transcript">
      <h3>{si ? "ශ්‍රව්‍ය පාඨය" : "Transcript"}</h3>
      <div lang={materials.language}>{current.points.map(point=><p key={point}>{point}</p>)}</div>
      <StudioSource page={current.page} si={si} onOpen={onSource}/>
      {segments.length>1 && <details><summary>{si ? "කොටස් තෝරන්න" : "Choose a section"}</summary>
        {segments.map((segment, at)=><button className="secondary" key={at} onClick={()=>seek(at)} aria-pressed={index===at} lang={materials.language}>{at+1}. {segment.title}</button>)}
      </details>}
    </section>
  </section>;
}
