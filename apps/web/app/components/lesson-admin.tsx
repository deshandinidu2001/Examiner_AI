import { useEffect, useState, type FormEvent } from "react";
import type { Language, Subject } from "../lib/api";
import type { StaffRequest } from "./staff-portal";

type Chapter = { id: number; document_id: number; chapter: string; name: string; grade: number };
type Lesson = {
  id: number; title: string; description: string; language: "si" | "en" | "mixed";
  document_id: number; grade: number; chapter: string; position: number;
  mcq_count:number; question_ids: number[]; content: object; published: boolean; sample: boolean;
};
const template = {
  sections: [{ title: "", paragraphs: [""] }], examples: [],
  references: [{ pdf_page: 1, label: "" }], key_theory: [""],
  notes: { short: [""] },
};

const copy = {
  en: {
    title: "Lesson publishing", subject: "Choose a subject", chapter: "Indexed textbook chapter",
    name: "Lesson title", description: "Summary", language: "Language", position: "Display order",
    content: "Lesson content, notes and source pages (JSON)", questions: "Reviewed question IDs (comma separated)",
    sample: "Feature as a free sample", save: "Save draft", newLesson: "New lesson",
    publish: "Confirm review and publish", unpublish: "Unpublish", draft: "Draft", live: "Published",
    failed: "Couldn’t save or load the lesson. Check the fields and source pages.",
    empty: "No indexed chapters are available for this subject.",
    hint: "Use PDF page numbers. For diagrams, add a figure reference to a section or worked example.",
  },
  si: {
    title: "පාඩම් ප්‍රකාශනය", subject: "විෂයක් තෝරන්න", chapter: "සුචිගත පෙළපොත් පරිච්ඡේදය",
    name: "පාඩම් නම", description: "සාරාංශය", language: "භාෂාව", position: "පෙන්වන පිළිවෙළ",
    content: "පාඩම් අන්තර්ගතය, සටහන් සහ මූලාශ්‍ර පිටු (JSON)", questions: "සමාලෝචිත ප්‍රශ්න අංක (කොමා යොදා වෙන් කරන්න)",
    sample: "නොමිලේ නියැදියක් ලෙස පෙන්වන්න", save: "කෙටුම්පත සුරකින්න", newLesson: "නව පාඩම",
    publish: "සමාලෝචනය තහවුරු කර ප්‍රකාශ කරන්න", unpublish: "ප්‍රකාශනය ඉවත් කරන්න",
    draft: "කෙටුම්පත", live: "ප්‍රකාශිතයි", failed: "පාඩම සුරැකීමට හෝ ලබාගැනීමට නොහැක.",
    empty: "මෙම විෂයට සුචිගත පාඩම් නැත.",
    hint: "PDF පිටු අංක යොදන්න. රූප සඳහා පාඩම් කොටසකට හෝ උදාහරණයකට රූප යොමුවක් එක් කරන්න.",
  },
};

export function LessonAdmin({ language, subjects, request: api }: {
  language: Language; subjects: Subject[]; request: StaffRequest;
}) {
  const t = copy[language];
  const [subjectId, setSubjectId] = useState("");
  const [chapters, setChapters] = useState<Chapter[]>();
  const [lessons, setLessons] = useState<Lesson[]>([]);
  const [editing, setEditing] = useState<Lesson>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [revision, setRevision] = useState(0);

  useEffect(() => {
    if (!subjectId) return;
    const controller = new AbortController();
    const query = "?subject_id=" + subjectId;
    Promise.all([api("/exam/chapters" + query, { signal: controller.signal }),
      api("/admin/lessons" + query, { signal: controller.signal })]).then(async responses => {
      if (responses.some(response => !response.ok)) throw new Error();
      const [books, records] = await Promise.all(responses.map(response => response.json()));
      if (!controller.signal.aborted) { setChapters(books); setLessons(records); }
    }).catch(() => { if (!controller.signal.aborted) setError(t.failed); });
    return () => controller.abort();
  }, [subjectId, revision, t.failed, api]);

  async function send(path: string, method: "POST" | "PUT", body: object) {
    setBusy(true);
    setError("");
    try {
      const response = await api(path, { method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
      const result = await response.json();
      if (!response.ok) throw new Error(typeof result.detail === "string" ? result.detail : t.failed);
      setEditing(result);
      setRevision(n => n + 1);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : t.failed);
    } finally {
      setBusy(false);
    }
  }

  function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const chapter = chapters?.find(item => String(item.id) === form.get("chapter"));
    if (!chapter) return;
    try {
      const content = JSON.parse(String(form.get("content")));
      const ids = String(form.get("questions")).split(",").map(id => id.trim()).filter(Boolean).map(Number);
      void send("/admin/lessons" + (editing ? "/" + editing.id : ""), editing ? "PUT" : "POST", {
        document_id: chapter.document_id, chapter: chapter.chapter, grade: chapter.grade,
        title: form.get("title"), description: form.get("description"), language: form.get("language"),
        position: Number(form.get("position")), sample: form.get("sample") === "on", question_ids: ids, content,
      });
    } catch {
      setError(t.failed);
    }
  }

  const existing = chapters?.find(item => item.document_id === editing?.document_id && item.chapter === editing.chapter);

  return <section className="panel stack">
    <h2>{t.title}</h2>
    <label>{t.subject}<select value={subjectId} onChange={event => {
      setSubjectId(event.target.value); setEditing(undefined); setLessons([]); setChapters(undefined); setError("");
    }}>
      <option value="">{t.subject}</option>
      {subjects.map(subject => <option key={subject.id} value={subject.id}>
        {language === "si" ? subject.name_si : subject.name_en}
      </option>)}
    </select></label>
    {!!chapters && !chapters.length && <p role="status">{t.empty}</p>}
    {error && <p role="alert" className="error">{error}</p>}
    {!!lessons.length && <details className="study-audit">
      <summary>{language==="si"?"ප්‍රශ්න දහයකට අඩු පාඩම්":"Lessons below 10 MCQs"} · {lessons.filter(l=>l.mcq_count<10).length}</summary>
      {lessons.filter(l=>l.mcq_count<10).map(l=><button className="secondary" key={l.id} onClick={()=>setEditing(l)}>
        {l.grade} · {l.title} · {l.mcq_count}/10</button>)}
    </details>}
    {!!lessons.length && <div className="segments">
      <button onClick={() => { setEditing(undefined); setError(""); }}>{t.newLesson}</button>
      {lessons.map(item => <button key={item.id} aria-pressed={editing?.id === item.id}
        onClick={() => { setEditing(item); setError(""); }}>{item.title} · {item.published ? t.live : t.draft}</button>)}
    </div>}
    {!!chapters?.length && <form className="stack" key={editing?.id ?? "new"} onSubmit={save}>
      <fieldset disabled={busy || editing?.published} className="stack">
        <label>{t.chapter}<select name="chapter" required defaultValue={existing?.id ?? ""}>
          <option value="">{t.chapter}</option>
          {chapters.map(chapter => <option key={chapter.id} value={chapter.id}>
            {chapter.grade} · {chapter.name} · #{chapter.document_id}
          </option>)}
        </select></label>
        <label>{t.name}<input name="title" required maxLength={180} defaultValue={editing?.title} /></label>
        <label>{t.description}<textarea name="description" required defaultValue={editing?.description} /></label>
        <label>{t.language}<select name="language" defaultValue={editing?.language ?? "si"}>
          <option value="si">සිංහල</option><option value="en">English</option><option value="mixed">සිංහල / English</option>
        </select></label>
        <label>{t.position}<input name="position" type="number" min={1} required defaultValue={editing?.position ?? 1} /></label>
        <label>{t.content}<textarea name="content" required rows={16} spellCheck={false} defaultValue={
          JSON.stringify(editing?.content ?? template, null, 2)} /></label>
        <p className="muted">{t.hint}</p>
        <label>{t.questions}<input name="questions" defaultValue={editing?.question_ids.join(", ")} /></label>
        <label className="inline-check"><input name="sample" type="checkbox" defaultChecked={editing?.sample} />{t.sample}</label>
        <button type="submit" className="primary">{t.save}</button>
      </fieldset>
      {editing && <button type="button" disabled={busy} className="secondary" onClick={() => void send(
        "/admin/lessons/" + editing.id + "/publication", "PUT", { published: !editing.published },
      )}>{editing.published ? t.unpublish : t.publish}</button>}
    </form>}
  </section>;
}
