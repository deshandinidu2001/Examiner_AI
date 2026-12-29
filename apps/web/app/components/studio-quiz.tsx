import { ArrowRight, Check, CircleHelp, RotateCcw, Timer, X } from "lucide-react";
import { useEffect, useState } from "react";
import { api, type Language } from "../lib/api";
import { readingText, studyText } from "../lib/lesson-text";
import { recallPrompt, type StudioMaterials } from "../lib/studio-content";
import { StudioEmpty, StudioSource } from "./studio-ui";

type Question = { id: number; stem: string; why: string | null; page: number | null;
  options: { id: number; text: string; correct: boolean }[] };

function validOption(text: string, language: Language) {
  if (studyText(text, language, true)) return true;
  // Numbers, units and short scientific labels may appear in either language.
  return /^[\d\s.%+×÷=−–()⁰¹²³/-]+$/u.test(text) || /^[A-Z][A-Z\d]{0,5}$/.test(text)
    || language === "si" && /^[\u0D80-\u0DFF\s]{1,15}$/u.test(text);
}

export function StudioQuiz({ path, materials, si, timed, start, onSource }: {
  path: string; materials: StudioMaterials; si: boolean; timed: boolean; start: () => void; onSource: (page: number) => void;
}) {
  const [result, setResult] = useState<{ rows: Question[]; failed: boolean }>();
  const [index, setIndex] = useState(0);
  const [answers, setAnswers] = useState<Record<number, number>>({});
  const [retryIds, setRetryIds] = useState<number[]>();
  const [revealed, setRevealed] = useState(false);
  const [load, reload] = useState(0);
  const language = materials.language;
  const localQuestions = Boolean(materials.questions?.length);

  useEffect(() => {
    if (localQuestions) return;
    const request = new AbortController();
    api(path, { signal: request.signal }).then(async response => {
      if (!response.ok) throw Error();
      const rows: Question[] = await response.json();
      if (!request.signal.aborted) setResult({ rows, failed: false });
    }).catch(() => { if(!request.signal.aborted) setResult({ rows: [], failed: true }); });
    return () => request.abort();
  }, [path, load, localQuestions]);

  const published = result?.rows.flatMap(question => {
    const stem = studyText(question.stem, language, true);
    const options = question.options.map(option=>({...option,text:readingText(option.text,true)}));
    if (!stem || options.length<2 || options.filter(option=>option.correct).length!==1 ||
      options.some(option=>!validOption(option.text, language)) || new Set(options.map(option=>option.text)).size!==options.length) return [];
    return [{ ...question, stem, options, why: question.why ? studyText(question.why, language, true) ?? null : null }];
  }) ?? [];
  const authored = materials.questions?.map((question, i): Question => ({
    id: -(i+1), stem: question.stem, page: question.page, why: question.why,
    options: question.choices.map((text, option)=>({ id: option+1, text, correct: question.answer===option })),
  })) ?? [];
  const bank = authored.length ? authored : published;
  const questions = retryIds ? bank.filter(question=>retryIds.includes(question.id)) : bank;
  const current = questions[index];
  const selected = current ? answers[current.id] : undefined;
  const correct = current?.options.find(option=>option.correct);
  const mistakes = questions.filter(question=>!question.options.some(option=>option.correct&&answers[question.id]===option.id));
  const recall = materials.concepts.flatMap(concept => {
    const prompt = recallPrompt(concept, language);
    return prompt ? [{ ...concept, prompt }] : [];
  }).slice(0, 6);
  const point = recall[index];

  function reset(ids?: number[]) {
    setRetryIds(ids);
    setAnswers({});
    setRevealed(false);
    setIndex(0);
  }

  return <section className="studio-quiz">
    <div className="studio-toolbar quiz-intro"><strong><CircleHelp size={18}/>{si?"ස්වයං ඇගයීම":"Self-check"}</strong>
      {timed && <button className="secondary" onClick={start}><Timer size={16}/>{si?"කාල සීමා සහිත පුහුණුව":"Timed check · save score"}</button>}
    </div>
    {!result && !authored.length ? <p role="status">{si?"ප්‍රශ්න ලබාගනිමින්…":"Loading questions…"}</p> :
      bank.length ? current ? <div className="quiz-sheet">
        <progress aria-label={si?"ප්‍රශ්න ප්‍රගතිය":"Quiz progress"} max={questions.length} value={index+1}/>
        <span>{index+1} / {questions.length}</span><h3 lang={language}>{current.stem}</h3>
        <ol className="quiz-choices" lang={language}>{current.options.map((option, at)=><li key={option.id}>
          <button type="button" className="secondary" disabled={selected!==undefined}
            data-result={selected===undefined?undefined:option.correct?"correct":option.id===selected?"wrong":undefined}
            onClick={()=>setAnswers({...answers,[current.id]:option.id})}>
            <span aria-hidden="true">{String.fromCharCode(65+at)}</span>{option.text}
            {selected!==undefined&&(option.correct?<Check size={18} aria-hidden="true"/>:option.id===selected?<X size={18} aria-hidden="true"/>:null)}
          </button>
        </li>)}</ol>
        {selected!==undefined && <div className="quiz-explanation" role="status">
          <strong>{selected===correct?.id?(si?"නිවැරදි පිළිතුරයි":"Correct"):(si?"නිවැරදි පිළිතුර":"Correct answer")}</strong>
          {selected!==correct?.id && <p lang={language}>{correct?.text}</p>}
          {current.why && <p lang={language}>{current.why}</p>}
          <div className="studio-toolbar"><StudioSource page={current.page} si={si} onOpen={onSource}/>
            <button className="primary" onClick={()=>setIndex(index+1)}>{index===questions.length-1?(si?"ප්‍රතිඵලය":"See result"):(si?"ඊළඟ":"Next")} <ArrowRight size={16}/></button></div>
        </div>}
      </div> : <div className="quiz-sheet quiz-result">
        <h3>{si?"නිවැරදි පිළිතුරු":"Correct answers"}</h3><strong>{questions.length-mistakes.length} / {questions.length}</strong>
        <div className="studio-toolbar">{mistakes.length>0&&<button className="primary" onClick={()=>reset(mistakes.map(question=>question.id))}>{si?"වැරදුණු ප්‍රශ්න නැවත බලන්න":"Retry mistakes"}</button>}
          <button className="secondary" onClick={()=>reset()}><RotateCcw size={16}/>{si?"නැවත අරඹන්න":"Start over"}</button></div>
      </div> : point ? <div className="quiz-sheet">
        <span>{index+1} / {recall.length}</span><h3 lang={language}>{point.prompt}</h3>
        {revealed ? <div className="quiz-explanation"><div lang={language}>{point.points.map(line=><p key={line}>{line}</p>)}</div>
          <div className="studio-toolbar"><StudioSource page={point.page} si={si} onOpen={onSource}/>
            <button className="primary" onClick={()=>{setRevealed(false);setIndex(index+1);}}>{index===recall.length-1?(si?"අවසන්":"Finish"):(si?"ඊළඟ":"Next")}</button></div>
        </div> : <button className="primary" onClick={()=>setRevealed(true)}>{si?"ආදර්ශ පිළිතුර බලන්න":"Show key points"}</button>}
      </div> : recall.length ? <div className="quiz-sheet"><h3>{si?"පුනරීක්ෂණය අවසන්":"Self-check complete"}</h3><button className="secondary" onClick={()=>reset()}>{si?"නැවත අරඹන්න":"Start over"}</button></div>
      : <StudioEmpty si={si}/>}
    {result?.failed && <div className="studio-toolbar" role="alert">{si?"සුරැකි ප්‍රශ්න ලබාගත නොහැක.":"Saved questions could not load."}
      <button className="secondary" onClick={()=>{setResult(undefined);reload(load+1);}}>{si?"නැවත උත්සාහ කරන්න":"Try again"}</button></div>}
  </section>;
}
