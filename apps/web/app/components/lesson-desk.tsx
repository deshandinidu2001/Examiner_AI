import { ConceptLab } from "./concept-lab";
import { ChapterNotes, type ReaderPage } from "./chapter-notes";
import { LessonFigure } from "./lesson-figure";
import { OfflineDownload } from "./offline-download";
import { Studio } from "./studio";
import { Sketch } from "./choice";
import { ArrowUpRight, BookOpen, GraduationCap, MessagesSquare } from "lucide-react";
import { useEffect, useState } from "react";
import { api, apiJson, type Language, type Subject } from "../lib/api";
import type { TextbookReference } from "../lib/exam";
import { contentLanguage, readingText, studyText } from "../lib/lesson-text";
import { editorialLesson } from "../lib/studio-editorial";
import { subjectPath } from "../lib/navigation";

type Page = { pdf_page: number; printed_page?: string; label: string };
export type Block = {page:number; title:string; paragraphs:string[]; figure?: Page};
type Section = { title: string; paragraphs: string[]; figure?: Page };
export type Lesson = {
  id: number; document_id: number; grade: 10 | 11; title: string;
  description: string; sample?: boolean; chapter: string; language: "en" | "si" | "mixed";
};
type Variant = "short" | "medium" | "detailed";
type LessonProgress = {
  reading: "new" | "in_progress" | "completed";
  checks: { session_id: number; score: number; total: number; needs_review: boolean; submitted_at: string }[];
};
type SavedNote = Lesson & { variant: Variant };
export type LessonDetail = Lesson & {
  mcqs: number; written: number;
  content: { blocks?: Block[]; reader?: ReaderPage[]; reading_pages?: number[]; sections: Section[]; examples: Section[]; references: Page[]; key_theory: string[]; notes: Partial<Record<Variant, string[]>> };
};

const copy = {
  en: {
    complete: "Mark reading complete", completed: "Reading complete", progress: "Quick check history",
    review: "Needs review", progressError: "Couldn’t update lesson progress. Try again.",
    check: "Start or resume quick check", mcqs: "MCQs", written: "written questions",
    noCheck: "No reviewed questions yet.", startError: "Couldn’t open the quick check. Try again.",
    diagramError: "Open the textbook page to see this diagram.", sample: "Free sample", theory: "Key theory", notes: "Short notes", saved: "Saved notes", save: "Save note",
    remove: "Remove bookmark", noteError: "Couldn’t update saved notes.", noNotes: "No saved notes yet.",
    short: "Short", medium: "Medium", detailed: "Detailed",
    title: "Learn Lessons", grade: "Grade", open: "Open lesson", loading: "Opening lessons…",
    empty: "No reviewed lessons are available for this grade yet.", library: "Browse textbooks",
    chapter: "Chapter", examples: "Worked examples", references: "Textbook references",
    ask: "Ask Study Desk", page: "Page", tools: "Lesson tools", retry: "Try again", failed: "Couldn’t open the lesson.",
    missing: "This lesson is unavailable.", si: "Sinhala", en: "English", mixed: "Bilingual",
  },
  si: {
    complete: "කියවීම අවසන් ලෙස සලකුණු කරන්න", completed: "කියවීම අවසන්", progress: "කෙටි පුහුණු ඉතිහාසය",
    review: "නැවත බලන්න", progressError: "පාඩම් ප්‍රගතිය යාවත්කාලීන කළ නොහැක.",
    check: "කෙටි පුහුණුව අරඹන්න", mcqs: "බහුවරණ", written: "ලිඛිත ප්‍රශ්න",
    noCheck: "සමාලෝචිත ප්‍රශ්න තවම නැත.", startError: "කෙටි පුහුණුව විවෘත කළ නොහැකි විය.",
    diagramError: "රූපය බැලීමට පෙළපොත් පිටුව අරින්න.", sample: "නොමිලේ නියැදිය", theory: "ප්‍රධාන න්‍යාය", notes: "කෙටි සටහන්", saved: "සුරැකි සටහන්", save: "සටහන සුරකින්න",
    remove: "සුරැකුම ඉවත් කරන්න", noteError: "සුරැකි සටහන් යාවත්කාලීන කළ නොහැක.", noNotes: "සුරැකි සටහන් නැත.",
    short: "කෙටි", medium: "මධ්‍යම", detailed: "විස්තරාත්මක",
    title: "පාඩම් ඉගෙන ගන්න", grade: "ශ්‍රේණිය", open: "පාඩම අරින්න", loading: "පාඩම් ලබාගනිමින්…",
    empty: "මෙම ශ්‍රේණියට සමාලෝචිත පාඩම් තවම නැත.", library: "පෙළපොත් බලන්න",
    chapter: "පරිච්ඡේදය", examples: "විසඳූ උදාහරණ", references: "පෙළපොත් යොමු",
    ask: "අධ්‍යයන කවුළුවෙන් අසන්න", page: "පිටුව", tools: "පාඩම් මෙවලම්", retry: "නැවත උත්සාහ කරන්න",
    failed: "පාඩම විවෘත කළ නොහැකි විය.", missing: "මෙම පාඩම ලබාගත නොහැක.",
    si: "සිංහල", en: "English", mixed: "ද්විභාෂික",
  },
};

export function LessonDesk({ subject, language, lessonId, noteVariant, go, onSource, openExam }: {
  subject: Subject; language: Language; lessonId?: number; noteVariant?: string; go: (path: string) => void;
  onSource: (page: TextbookReference) => void;
  openExam: (id: number) => Promise<void>;
}) {
  const t = copy[language];
  const base = subjectPath(subject.slug, "lessons");
  const [saved, setSaved] = useState<SavedNote[]>([]);
  const [noteList, showNoteList] = useState(false);
  const [progress, setProgress] = useState<LessonProgress>();
  const [progressError, setProgressError] = useState(false);
  const [completeBusy, setCompleteBusy] = useState(false);
  const [starting, setStarting] = useState(false);
  const [startError, setStartError] = useState(false);
  const [noteError, setNoteError] = useState(false);
  const [saving, setSaving] = useState(false);
  const [chosenVariant, chooseVariant] = useState<Variant>();
  const [search, setSearch] = useState("");
  const [grade, setGrade] = useState<10 | 11>(() => typeof window !== "undefined" && sessionStorage.getItem(base) === "11" ? 11 : 10);
  const [catalogue, setCatalogue] = useState<Lesson[]>();
  const [gradeChapters, setGradeChapters] = useState<Lesson[]>();
  const [lesson, setLesson] = useState<LessonDetail>();
  const [status, setStatus] = useState<"loading" | "ready" | "failed" | "missing">("loading");
  const [reload, setReload] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    const path = lessonId ? "/lessons/" + lessonId : "/lessons";
    api(path + "?subject_id=" + subject.id, { signal: controller.signal }).then(async response => {
      if (response.status === 404) {
        if (!controller.signal.aborted) setStatus("missing");
        return;
      }
      if (!response.ok) throw new Error();
      const result = await response.json();
      if (controller.signal.aborted) return;
      if (lessonId) {
        setLesson(result);
        sessionStorage.setItem(base, String(result.grade));
      } else setCatalogue(result);
      setStatus("ready");
    }).catch(() => { if (!controller.signal.aborted) setStatus("failed"); });
    return () => controller.abort();
  }, [base, lessonId, subject.id, reload]);

  const openGrade = lesson?.grade;
  useEffect(() => {
    if (!openGrade) return;
    const controller = new AbortController();
    api(`/lessons?subject_id=${subject.id}`, { signal: controller.signal })
      .then(async response => {
        if (!response.ok) return;
        const rows: Lesson[] = await response.json();
        if (!controller.signal.aborted) setGradeChapters(rows.filter(row => row.grade === openGrade));
      }).catch(() => {});
    return () => controller.abort();
  }, [openGrade, subject.id]);

  useEffect(() => {
    const controller = new AbortController();
    api("/lessons/saved?subject_id=" + subject.id, { signal: controller.signal })
      .then(async response => {
        if (!response.ok) throw new Error();
        const items: SavedNote[] = await response.json();
        if (!controller.signal.aborted) setSaved(items);
      }).catch(() => { if (!controller.signal.aborted) setNoteError(true); });
    return () => controller.abort();
  }, [subject.id, reload]);

  const activeLesson = lesson?.id;
  useEffect(() => {
    if (!activeLesson) return;
    if (noteVariant || window.location.hash === "#lesson-notes") document.getElementById("lesson-notes")?.scrollIntoView();
    else if (window.location.hash === "#quick-check") document.getElementById("quick-check")?.scrollIntoView();
  }, [activeLesson, noteVariant]);
  useEffect(() => {
    if (!activeLesson) return;
    const controller = new AbortController();
    const path = "/lessons/" + activeLesson + "/progress";
    apiJson(path, "PUT", { complete: false }, controller.signal)
      .then(async response => {
        if (!response.ok) throw new Error();
        const status = await api(path, { signal: controller.signal });
        if (!status.ok) throw new Error();
        const record: LessonProgress = await status.json();
        if (!controller.signal.aborted) setProgress(record);
      }).catch(() => { if (!controller.signal.aborted) setProgressError(true); });
    return () => controller.abort();
  }, [activeLesson]);

  async function finishReading() {
    if (!activeLesson || completeBusy) return;
    setCompleteBusy(true);
    setProgressError(false);
    try {
      const response = await apiJson("/lessons/" + activeLesson + "/progress", "PUT", { complete: true });
      if (!response.ok) throw new Error();
      setProgress(current => ({ checks: current?.checks ?? [], reading: "completed" }));
    } catch {
      setProgressError(true);
    } finally {
      setCompleteBusy(false);
    }
  }

  const studyLanguage = lesson ? contentLanguage(lesson.title, lesson.language) : language;
  const clean = (points: string[]) => points.flatMap(point => studyText(point, studyLanguage, true) ?? []);
  const theory = clean(lesson?.content.key_theory ?? []);
  const variants = lesson ? (["short", "medium", "detailed"] as const)
    .filter(item => clean(lesson.content.notes?.[item] ?? []).length) : [];
  const variant = variants.find(item => item === (chosenVariant ?? noteVariant)) ?? variants[0];
  const bookmarked = saved.some(note => note.id === lesson?.id && note.variant === variant);
  async function bookmark() {
    if (!lesson || !variant || saving) return;
    setSaving(true);
    setNoteError(false);
    try {
      const result = await apiJson("/lessons/" + lesson.id + "/notes/" + variant, "PUT", { saved: !bookmarked });
      if (!result.ok) throw new Error();
      setSaved(items => bookmarked ?
        items.filter(item => item.id !== lesson.id || item.variant !== variant) :
        [...items, { ...lesson, variant }]);
    } catch {
      setNoteError(true);
    } finally {
      setSaving(false);
    }
  }

  async function startCheck() {
    if (!lesson || starting) return;
    setStarting(true);
    setStartError(false);
    try {
      const response = await api("/lessons/" + lesson.id + "/quick-check", { method: "POST" });
      if (!response.ok) throw new Error();
      const { id } = await response.json();
      await openExam(id);
    } catch {
      setStartError(true);
    } finally {
      setStarting(false);
    }
  }

  function pageButton(page: Page) {
    return <button className="secondary lesson-reference" onClick={() => lesson && onSource({
      document_id: lesson.document_id, book: lesson.title, pdf_page: page.pdf_page,
      printed_page: page.printed_page, chapter: lesson.chapter, kind: "textbook",
    })}><BookOpen size={18} aria-hidden="true" /> {page.label} · {t.page} {page.printed_page ?? page.pdf_page}</button>;
  }

  function sections(items: Section[], group: "sections" | "examples") {
    return items.map((section, index) => {
      const paragraphs = clean(section.paragraphs);
      if (!paragraphs.length && !section.figure) return null;
      return <section className="lesson-section" key={index}>
      <h3>{readingText(section.title, true)}</h3>
      {paragraphs.map((paragraph, i) => <p key={i}>{paragraph}</p>)}
      {section.figure && lesson && <figure>
        <LessonFigure path={"/lessons/" + lesson.id + "/figure/" + group + "/" + index}
          label={section.figure.label} unavailable={t.diagramError} />
        <figcaption>{pageButton(section.figure)}</figcaption>
      </figure>}
    </section>;
    });
  }

  const inGrade = catalogue?.filter(item => item.grade === grade) ?? [];
  const filtered = inGrade.filter(item =>
    [item.title, item.description, item.chapter].some(value =>
      value.normalize().toLowerCase().includes(search.trim().normalize().toLowerCase())));
  const blocks = lesson?.content.blocks ?? [];
  const reader = lesson?.content.reader ?? [];
  const editorial = lesson ? editorialLesson(lesson) : undefined;
  const chapters = [...new Set(filtered.map(item => item.chapter))];

  return <section className={lesson ? `learning-page open-book${reader.length ? " has-chapter-notes" : ""}` : "learning-page"}>
    {!lesson && <header className="learning-heading lesson-catalogue-heading">
      <h1 className="page-title">{t.title}</h1>
      {catalogue && <button className="secondary" aria-expanded={noteList}
        onClick={() => showNoteList(value => !value)}>{t.saved}</button>}
    </header>}
    {status === "loading" && <p role="status">{t.loading}</p>}
    {status === "missing" && <p role="status">{t.missing}</p>}
    {status === "failed" && <div className="catalogue-message" role="alert">{t.failed}
      <button className="secondary" onClick={() => { setStatus("loading"); setReload(n => n + 1); }}>{t.retry}</button></div>}
    {noteError && <p className="error" role="alert">{t.noteError}</p>}
    {noteList && <section className="lesson-shelf"><h2>{t.saved}</h2>
      {saved.length ? saved.map(item => <button className="lesson-row"
        key={item.id + item.variant} onClick={() => go(base + "/" + item.id + "/" + item.variant)}>
        <span>{item.title}</span><small>{t[item.variant]}</small>
      </button>) : <p className="learning-empty">{t.noNotes}</p>}
    </section>}
    {catalogue && <>
      <div className="grade-books" aria-label={t.grade}>
        {([10, 11] as const).map(item =>
          <button key={item} aria-pressed={grade === item} onClick={() => { setGrade(item); setSearch(""); sessionStorage.setItem(base, String(item)); }}><Sketch art={item === 10 ? 10 : 11}/><strong>{t.grade} {item}</strong><small>{catalogue.filter(row => row.grade === item).length}</small></button>)}
      </div>
      {inGrade.length > 0 && <div className="chapter-filter">
        <input type="search" value={search} onChange={event => setSearch(event.target.value)}
          aria-label={language === "si" ? "පාඩම් සොයන්න" : "Find a lesson"}
          placeholder={language === "si" ? "පාඩම් සොයන්න…" : "Find a lesson…"} />
        <span role="status">{filtered.length} / {inGrade.length}</span>
      </div>}
      {!inGrade.length && <div className="learning-empty catalogue-message">
        <p role="status">{t.empty}</p>
        <button className="secondary" onClick={() => go(subjectPath(subject.slug, "library"))}>{t.library}</button>
      </div>}
      <div className="chapter-shelves">{chapters.map(chapter => <section key={chapter} className="lesson-shelf">
        <h2><Sketch art={(Number(chapter) || 0) % 16}/><GraduationCap size={21} aria-hidden="true" /> {t.chapter} {chapter}</h2>
        {filtered.filter(item => item.chapter === chapter).map(item =>
          <button className="lesson-row" onClick={() => go(base + "/" + item.id)} key={item.id}>
            <span><strong>{item.title}</strong><small>{item.description}</small></span>
            <span className="lesson-language">{item.sample ? t.sample + " · " : ""}{t[item.language]}</span><ArrowUpRight size={21} aria-hidden="true" />
          </button>)}
      </section>)}</div>
    </>}
    {lesson && <>
      <header className="learning-heading">
        <p>{t.grade} {lesson.grade} · {t.chapter} {lesson.chapter} · {t[lesson.language]}</p>
        <h1 className="page-title">{lesson.title}</h1>
        {!blocks.length && studyText(lesson.description, studyLanguage, true) && <p>{readingText(lesson.description, true)}</p>}
        <div className="lesson-reading-actions">
          {gradeChapters && gradeChapters.length > 1 && <select aria-label={`${t.grade} ${lesson.grade} · ${t.chapter}`}
            value={lesson.id} onChange={event => go(`${base}/${event.target.value}`)}>
            {gradeChapters.map(chapter => <option key={chapter.id} value={chapter.id}>
              {chapter.chapter} · {chapter.title}
            </option>)}
          </select>}
          {reader.length > 0 && <a className="secondary lesson-tools-link" href="#lesson-tools">{t.tools}</a>}
        </div>
      </header>
      <div className="lesson-spread">
        <article lang={lesson.language === "mixed" ? undefined : lesson.language}>
          {reader.length > 0 ? <ChapterNotes key={lesson.id} id={lesson.id} pages={reader} language={language}
            contentLanguage={studyLanguage} overview={editorial?.concepts} unreadablePages={editorial?.unreadablePages} open={page => onSource({
              document_id: lesson.document_id, book: lesson.title, pdf_page: page.page,
              printed_page: page.printed_page ?? undefined, chapter: lesson.chapter, kind: "textbook",
            })} /> : blocks.length > 0 && <ChapterReader key={lesson.id} blocks={blocks} language={language}
            id={lesson.id} title={lesson.title} contentLanguage={studyLanguage} open={pdf_page => onSource({
              document_id: lesson.document_id, book: lesson.title, pdf_page,
              chapter: lesson.chapter, kind: "textbook",
            })} />}
          {sections(lesson.content.sections, "sections")}
          <ConceptLab slug={subject.slug} grade={lesson.grade} chapter={lesson.chapter}
            points={clean(lesson.content.notes.detailed ?? theory)} si={language==="si"}/>
          {!!theory.length && <section className="lesson-section">
            <h2>{t.theory}</h2><ul>{theory.map((point, i) => <li key={i}>{point}</li>)}</ul>
          </section>}
          {variant && <section id="lesson-notes" className="lesson-section lesson-examples">
            <h2>{t.notes}</h2>
            <div className="segments">{variants.map(item => <button key={item} aria-pressed={variant === item}
              onClick={() => chooseVariant(item)}>{t[item]}</button>)}</div>
            {clean(lesson.content.notes[variant] ?? []).map((point, i) => <p key={i}>{point}</p>)}
            <button className="secondary" disabled={saving} onClick={bookmark}>
              {bookmarked ? t.remove : t.save}
            </button>
          </section>}
          {!!lesson.content.examples.length && <section className="lesson-examples">
            <h2>{t.examples}</h2>{sections(lesson.content.examples, "examples")}
          </section>}
        </article>
        <aside className="lesson-margin" id="lesson-tools" aria-label={t.tools}>
          <Studio lesson={lesson} si={language==="si"} start={startCheck} onSource={pdf_page=>onSource({
            document_id:lesson.document_id,book:lesson.title,pdf_page,chapter:lesson.chapter,kind:"textbook",
          })} />
          <OfflineDownload key={lesson.id} lesson={lesson.id} language={language} />
          {variant && <a className="secondary" href="#lesson-notes" onClick={event => { event.preventDefault(); document.getElementById("lesson-notes")?.scrollIntoView(); }}>{t.notes}</a>}
          <button className="primary" onClick={() => {
            const page = Number(sessionStorage.getItem(`chapter-${lesson.id}`));
            const current = reader.find(item => item.page === page) ?? blocks.find(item => item.page === page) ?? reader[0] ?? blocks[0];
            const context = current?.title && current.title !== lesson.title ? current.title : current ? `${t.page} ${current.page}` : undefined;
            sessionStorage.setItem(`ask-section-${lesson.id}`, [lesson.title, context].filter(Boolean).join(" · ").slice(0, 250));
            go(subjectPath(subject.slug, "study") + "/" + lesson.id);
          }}>
            <MessagesSquare size={18} aria-hidden="true" /> {t.ask}
          </button>
          {lesson.mcqs || lesson.written ? <div id="quick-check" className="lesson-check">
            <p>{lesson.mcqs} {t.mcqs} · {lesson.written} {t.written}</p>
            <button className="secondary" disabled={starting} onClick={startCheck}>{t.check}</button>
          </div> : <div className="lesson-check">
            <p>{t.noCheck}</p>
            <button className="secondary" onClick={() => go(subjectPath(subject.slug, "mcqs") + "/" + lesson.grade)}>
              {language === "si" ? "මාතෘකාවක් පුහුණු වන්න" : "Practise a topic"}
            </button>
          </div>}
          {startError && <p className="error" role="alert">{t.startError}</p>}
          <button className="secondary" disabled={completeBusy || progress?.reading === "completed"}
            onClick={finishReading}>{progress?.reading === "completed" ? t.completed : t.complete}</button>
          {progressError && <p className="error" role="alert">{t.progressError}</p>}
          {!!progress?.checks.length && <details>
            <summary>{t.progress}</summary>
            <ul>{progress.checks.map(check => <li key={check.session_id}>
              <button className="secondary" onClick={() => void openExam(check.session_id).catch(() => setProgressError(true))}>
                {new Date(check.submitted_at).toLocaleDateString(language)} · {check.score}/{check.total}
                {check.needs_review ? " · " + t.review : ""}
              </button>
            </li>)}</ul>
          </details>}
          <h2>{t.references}</h2>
          {lesson.content.references.map((page, index) => <div key={index}>{pageButton(page)}</div>)}
        </aside>
      </div>
    </>}
  </section>;
}


function ChapterReader({blocks, id, language, contentLanguage, open}: {
  blocks: Block[]; id:number; language:Language; title:string; contentLanguage:Language; open:(page:number)=>void;
}) {
  const [index,setIndex]=useState(() => {
    const fragment=window.location.hash;
    const match=fragment.match(/^#(?:page|section)-(\d+)$/);
    return Math.max(0,blocks.findIndex(block=>block.page===Number(match?.[1] ?? sessionStorage.getItem("chapter-"+id))));
  });
  const current=blocks[index];
  useEffect(()=>{sessionStorage.setItem("chapter-"+id,String(current.page))},[current.page,id]);
  useEffect(()=>{
    function select(event:Event){
      const page=(event as CustomEvent<number>).detail;
      const index=blocks.findIndex(block=>block.page===page);
      if(index>=0){setIndex(index);document.getElementById("reader")?.scrollIntoView()}
    }
    window.addEventListener("lesson-jump",select);
    return ()=>window.removeEventListener("lesson-jump",select);
  },[blocks]);
  function jump(i:number){
    setIndex(i);
    sessionStorage.setItem("chapter-"+id,String(blocks[i].page));
    document.getElementById("reader")?.scrollIntoView();
  }
  const si=language==="si";
  return <section id="reader" className="chapter-reader">
    <div className="chapter-controls">
      <button className="secondary" aria-label={si?"පෙර":"Previous section"} disabled={!index} onClick={()=>jump(index-1)}>←</button>
      <select aria-label={si?"කොටස":"Section"} value={index} onChange={e=>jump(Number(e.target.value))}>
        {blocks.map((b,i)=><option key={i} value={i}>{i+1} · {b.title}</option>)}
      </select>
      <button className="secondary" aria-label={si?"ඊළඟ":"Next section"} disabled={index===blocks.length-1} onClick={()=>jump(index+1)}>→</button>
      <button className="secondary" onClick={()=>open(current.page)}>PDF · {current.page}</button>
    </div>
    <progress max={blocks.length} value={index+1} aria-label={si?"ප්‍රගතිය":"Reading position"}/>
    <div className="lesson-section" lang={contentLanguage}>
      <h2>{readingText(current.title, true)}</h2>
      {current.figure && <LessonFigure key={index} path={"/lessons/"+id+"/figure/blocks/"+index} label={current.title} unavailable={copy[language].diagramError}/>}
      {current.paragraphs.filter(p=>p!==current.title).map((p,i)=><p key={i}>{readingText(p, true)}</p>)}
    </div>
    {index+1<blocks.length && <button className="primary" onClick={()=>jump(index+1)}>{si?"ඊළඟ කොටස":"Continue"} →</button>}
  </section>;
}
