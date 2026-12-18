import { ArrowUpRight, BookOpen, GraduationCap, MessagesSquare } from "lucide-react";
import { useEffect, useState } from "react";
import { api, type Language, type Subject } from "../lib/api";
import type { TextbookReference } from "../lib/exam";
import { subjectPath } from "../lib/navigation";

type Page = { pdf_page: number; printed_page?: string; label: string };
type Section = { title: string; paragraphs: string[]; figure?: Page };
export type Lesson = {
  id: number; document_id: number; grade: 10 | 11; title: string;
  description: string; chapter: string; language: "en" | "si" | "mixed";
};
type LessonDetail = Lesson & {
  content: { sections: Section[]; examples: Section[]; references: Page[] };
};

const copy = {
  en: {
    title: "Learn Lessons", grade: "Grade", open: "Open lesson", loading: "Opening lessons…",
    empty: "No reviewed lessons are available for this grade yet.",
    chapter: "Chapter", examples: "Worked examples", references: "Textbook references",
    ask: "Ask Study Desk", page: "Page", retry: "Try again", failed: "Couldn’t open the lesson.",
    missing: "This lesson is unavailable.", si: "Sinhala", en: "English", mixed: "Bilingual",
  },
  si: {
    title: "පාඩම් ඉගෙන ගන්න", grade: "ශ්‍රේණිය", open: "පාඩම අරින්න", loading: "පාඩම් ලබාගනිමින්…",
    empty: "මෙම ශ්‍රේණියට සමාලෝචිත පාඩම් තවම නැත.",
    chapter: "පරිච්ඡේදය", examples: "විසඳූ උදාහරණ", references: "පෙළපොත් යොමු",
    ask: "අධ්‍යයන කවුළුවෙන් අසන්න", page: "පිටුව", retry: "නැවත උත්සාහ කරන්න",
    failed: "පාඩම විවෘත කළ නොහැකි විය.", missing: "මෙම පාඩම ලබාගත නොහැක.",
    si: "සිංහල", en: "English", mixed: "ද්විභාෂික",
  },
};

export function LessonDesk({ subject, language, lessonId, go, onSource }: {
  subject: Subject; language: Language; lessonId?: number; go: (path: string) => void;
  onSource: (page: TextbookReference) => void;
}) {
  const t = copy[language];
  const base = subjectPath(subject.slug, "lessons");
  const [grade, setGrade] = useState<10 | 11>(10);
  const [catalogue, setCatalogue] = useState<Lesson[]>();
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
      if (lessonId) setLesson(result);
      else setCatalogue(result);
      setStatus("ready");
    }).catch(() => { if (!controller.signal.aborted) setStatus("failed"); });
    return () => controller.abort();
  }, [lessonId, subject.id, reload]);

  function pageButton(page: Page) {
    return <button className="secondary lesson-reference" onClick={() => lesson && onSource({
      document_id: lesson.document_id, book: lesson.title, pdf_page: page.pdf_page,
      printed_page: page.printed_page, chapter: lesson.chapter, kind: "textbook",
    })}><BookOpen size={18} aria-hidden="true" /> {page.label} · {t.page} {page.printed_page ?? page.pdf_page}</button>;
  }

  function sections(items: Section[]) {
    return items.map((section, index) => <section className="lesson-section" key={index}>
      <h3>{section.title}</h3>
      {section.paragraphs.map((paragraph, i) => <p key={i}>{paragraph}</p>)}
      {section.figure && <figure>{pageButton(section.figure)}</figure>}
    </section>);
  }

  const filtered = catalogue?.filter(item => item.grade === grade) ?? [];
  const chapters = [...new Set(filtered.map(item => item.chapter))];

  return <section className="learning-page">
    {!lesson && <header className="learning-heading"><h1 className="page-title">{t.title}</h1></header>}
    {status === "loading" && <p role="status">{t.loading}</p>}
    {status === "missing" && <p role="status">{t.missing}</p>}
    {status === "failed" && <div className="catalogue-message" role="alert">{t.failed}
      <button className="secondary" onClick={() => { setStatus("loading"); setReload(n => n + 1); }}>{t.retry}</button></div>}
    {catalogue && <>
      <div className="segments" aria-label={t.grade}>
        {([10, 11] as const).map(item =>
          <button key={item} aria-pressed={grade === item} onClick={() => setGrade(item)}>{t.grade} {item}</button>)}
      </div>
      {!filtered.length && <p className="learning-empty" role="status">{t.empty}</p>}
      {chapters.map(chapter => <section key={chapter} className="lesson-shelf">
        <h2><GraduationCap size={21} aria-hidden="true" /> {t.chapter} {chapter}</h2>
        {filtered.filter(item => item.chapter === chapter).map(item =>
          <button className="lesson-row" onClick={() => go(base + "/" + item.id)} key={item.id}>
            <span><strong>{item.title}</strong><small>{item.description}</small></span>
            <span className="lesson-language">{t[item.language]}</span><ArrowUpRight size={21} aria-hidden="true" />
          </button>)}
      </section>)}
    </>}
    {lesson && <>
      <header className="learning-heading">
        <p>{t.grade} {lesson.grade} · {t.chapter} {lesson.chapter} · {t[lesson.language]}</p>
        <h1 className="page-title">{lesson.title}</h1>
        <p>{lesson.description}</p>
      </header>
      <div className="lesson-spread">
        <article lang={lesson.language === "mixed" ? undefined : lesson.language}>
          {sections(lesson.content.sections)}
          {!!lesson.content.examples.length && <section className="lesson-examples">
            <h2>{t.examples}</h2>{sections(lesson.content.examples)}
          </section>}
        </article>
        <aside className="lesson-margin">
          <button className="primary" onClick={() => go(subjectPath(subject.slug, "study") + "/" + lesson.id)}>
            <MessagesSquare size={18} aria-hidden="true" /> {t.ask}
          </button>
          <h2>{t.references}</h2>
          {lesson.content.references.map((page, index) => <div key={index}>{pageButton(page)}</div>)}
        </aside>
      </div>
    </>}
  </section>;
}
