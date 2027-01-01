"use client";

import { useEffect, useState, type FormEvent } from "react";
import { LessonAdmin } from "./lesson-admin";
import type { Language, Subject } from "../lib/api";
import type { StaffRequest } from "./staff-portal";

type Kind = "paper" | "scheme" | "textbook";
type Upload = { id: number; subject_id: number; kind: Kind; year: number | null; title: string; status: string };
type ImportResult = {
  stage: "queued" | "in_progress" | "indexed" | "waiting_for_pair" | "parsed" | "failed";
  pages: number | null;
  mcq: number | null;
  expected: number | null;
  essays: number | null;
  detail: string | null;
};

const copy = {
  en: {
    title: "Subject and document admin",
    intro: "Add a subject, then upload its PDFs. Use the same year for a past paper and its marking scheme.",
    newSubject: "Add a subject", slug: "Subject slug", slugHint: "Use lowercase letters, digits and hyphens (e.g. civic-education).",
    english: "English name", sinhala: "Sinhala name", create: "Create subject", created: "Subject created.",
    uploadTitle: "Upload a PDF", chooseSubject: "Choose a subject", subject: "Subject", kind: "Document type",
    year: "Paper year", file: "PDF file", fileHint: "Up to 50 MB. Files are stored privately.",
    upload: "Upload PDF", uploaded: "PDF uploaded.", uploads: "Uploaded PDFs", empty: "No PDFs uploaded yet.",
    paper: "Past paper", scheme: "Marking scheme", textbook: "Textbook",
    process: "Process PDF", retry: "Refresh uploads", status: "Status", pending: "Uploaded", extracted: "Text extracted",
    gemini: "Use Gemini for unresolved MCQ text",
    geminiInfo: "When selected, unresolved OCR excerpts can be sent to Google. The marking scheme supplies the answer key.",
    queued: "Waiting for the import worker.", in_progress: "Processing the PDF…",
    indexed: "Textbook indexed and ready in the library.",
    waiting_for_pair: "Text extracted. Import needs exactly one paper and one marking scheme for this subject and year.",
    parsed: "Paper import finished.", failed: "The import could not finish.",
    questions: "MCQs imported", essays: "Essay parts imported", pages: "Pages processed",
    error: "The request failed. Try again.",
  },
  si: {
    title: "විෂය සහ ලේඛන පරිපාලනය",
    intro: "විෂයක් එක් කර එහි PDF ගොනු උඩුගත කරන්න. ප්‍රශ්න පත්‍රයට සහ ලකුණු දීමේ පටිපාටියට එකම වර්ෂය යොදන්න.",
    newSubject: "විෂයක් එක් කරන්න", slug: "විෂය හඳුනාගැනීමේ නාමය", slugHint: "කුඩා ඉංග්‍රීසි අකුරු, ඉලක්කම් සහ ඉරි යොදන්න (උදා. civic-education).",
    english: "ඉංග්‍රීසි නාමය", sinhala: "සිංහල නාමය", create: "විෂය සාදන්න", created: "විෂය සාදන ලදී.",
    uploadTitle: "PDF ගොනුවක් උඩුගත කරන්න", chooseSubject: "විෂයක් තෝරන්න", subject: "විෂය", kind: "ලේඛන වර්ගය",
    year: "ප්‍රශ්න පත්‍ර වර්ෂය", file: "PDF ගොනුව", fileHint: "උපරිමය 50 MB. ගොනු පෞද්ගලිකව සුරැකේ.",
    upload: "PDF උඩුගත කරන්න", uploaded: "PDF උඩුගත කරන ලදී.", uploads: "උඩුගත කළ PDF ගොනු", empty: "තවමත් PDF ගොනු උඩුගත කර නැත.",
    paper: "පසුගිය ප්‍රශ්න පත්‍රය", scheme: "ලකුණු දීමේ පටිපාටිය", textbook: "පෙළපොත",
    process: "PDF සකසන්න", retry: "ලැයිස්තුව යාවත්කාලීන කරන්න", status: "තත්ත්වය", pending: "උඩුගත කර ඇත", extracted: "පාඨය උපුටාගෙන ඇත",
    gemini: "අපැහැදිලි බහුවරණ පාඨ සඳහා Gemini භාවිත කරන්න",
    geminiInfo: "මෙය තේරූ විට අපැහැදිලි පාඨ කොටස් Google වෙත යැවිය හැක. නිවැරදි පිළිතුරු ලකුණු දීමේ පටිපාටියෙන් ලබාගනී.",
    queued: "සැකසීම සඳහා රැඳී සිටී.", in_progress: "PDF සකසමින් පවතී…",
    indexed: "පෙළපොත සුචිගත කර පුස්තකාලයට එක් කර ඇත.",
    waiting_for_pair: "පාඨය උපුටාගෙන ඇත. මෙම විෂයට හා වර්ෂයට එක් ප්‍රශ්න පත්‍රයක් සහ එක් ලකුණු දීමේ පටිපාටියක් අවශ්‍යය.",
    parsed: "ප්‍රශ්න පත්‍රය ආනයනය කර ඇත.", failed: "සැකසීම අවසන් කළ නොහැකි විය.",
    questions: "ආනයනය කළ බහුවරණ ප්‍රශ්න", essays: "ආනයනය කළ රචනා කොටස්", pages: "සැකසූ පිටු",
    error: "ඉල්ලීම අසාර්ථක විය. නැවත උත්සාහ කරන්න.",
  },
};

async function checked<T>(response: Response): Promise<T> {
  const body = await response.json().catch(() => undefined);
  if (response.ok) return body as T;
  throw new Error(typeof body?.detail === "string" ? body.detail : "");
}

function errorMessage(reason: unknown) {
  return reason instanceof Error ? reason.message : "";
}

export function AdminDesk({ language, subjects, onSubject, request: api }: {
  language: Language;
  subjects: Subject[];
  onSubject: (subject: Subject) => void;
  request: StaffRequest;
}) {
  const t = copy[language];
  const [subjectId, setSubjectId] = useState("");
  const [tab,show]=useState(0);
  const si=language==="si";
  const tabs=si?["විෂයයන්","පෙළපොත්","ප්‍රශ්න පත්‍ර","ලකුණු යෝජනා","තත්ත්වය","පාඩම්"]:["Subjects","Textbooks","Past papers","Marking schemes","Processing status","Lessons"];
  const [kind, setKind] = useState<Kind>("paper");
  const [uploads, setUploads] = useState<Upload[]>([]);
  const [listError, setListError] = useState<string | null>(null);
  const [refresh, setRefresh] = useState(0);
  const [busy, setBusy] = useState<"subject" | "upload" | "process">();
  const [message, setMessage] = useState<"created" | "uploaded">();
  const [error, setError] = useState<string | null>(null);
  const [gemini, setGemini] = useState(false);
  const [job, setJob] = useState<{ id: string; documentId: number }>();
  const [result, setResult] = useState<{ documentId: number; data: ImportResult }>();

  useEffect(() => {
    const controller = new AbortController();
    api("/admin/uploads", { signal: controller.signal })
      .then(checked<Upload[]>)
      .then((items) => {
        if (controller.signal.aborted) return;
        setUploads(items);
        setListError(null);
      })
      .catch((reason: unknown) => {
        if (!controller.signal.aborted) setListError(errorMessage(reason));
      });
    return () => controller.abort();
  }, [refresh, api]);

  useEffect(() => {
    if (!job) return;
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout>;
    let retries = 0;
    async function poll() {
      if (!job || controller.signal.aborted) return;
      try {
        const response = await api(`/admin/uploads/jobs/${job.id}`, { signal: controller.signal });
        if (response.status >= 500 && retries < 4) {
          retries += 1;
          timer = setTimeout(poll, 3000);
          return;
        }
        const data = await checked<ImportResult>(response);
        if (controller.signal.aborted) return;
        retries = 0;
        setResult({ documentId: job.documentId, data });
        if (data.stage === "queued" || data.stage === "in_progress") {
          timer = setTimeout(poll, 1800);
        } else {
          setJob(undefined);
          setRefresh((value) => value + 1);
        }
      } catch (reason) {
        if (controller.signal.aborted) return;
        setError(errorMessage(reason));
        setJob(undefined);
        setRefresh((value) => value + 1);
      }
    }
    void poll();
    return () => { controller.abort(); clearTimeout(timer); };
  }, [job, api]);

  async function createSubject(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    setBusy("subject");
    setError(null);
    setMessage(undefined);
    try {
      const subject = await checked<Subject>(await api("/admin/subjects", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(Object.fromEntries(new FormData(form))),
      }));
      onSubject(subject);
      setSubjectId(String(subject.id));
      form.reset();
      setMessage("created");show(2);setKind("paper");
    } catch (reason) {
      setError(errorMessage(reason));
    } finally {
      setBusy(undefined);
    }
  }

  async function upload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    setBusy("upload");
    setError(null);
    setMessage(undefined);
    try {
      const item = await checked<Upload>(await api("/admin/uploads", { method: "POST", body: new FormData(form) }));
      setUploads((items) => [item, ...items.filter(({ id }) => id !== item.id)]);
      setRefresh((value) => value + 1);
      const input = form.elements.namedItem("file") as HTMLInputElement;
      input.value = "";
      setMessage("uploaded");show(4);
    } catch (reason) {
      setError(errorMessage(reason));
    } finally {
      setBusy(undefined);
    }
  }

  async function processUpload(item: Upload) {
    setBusy("process");
    setError(null);
    setMessage(undefined);
    setResult(undefined);
    try {
      const { id } = await checked<{ id: string }>(await api(`/admin/uploads/${item.id}/process`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ gemini: gemini && item.kind !== "textbook" }),
      }));
      setJob({ id, documentId: item.id });
    } catch (reason) {
      setError(errorMessage(reason));
    } finally {
      setBusy(undefined);
    }
  }

  function subjectName(id: number) {
    const subject = subjects.find((item) => item.id === id);
    return language === "si" ? subject?.name_si : subject?.name_en;
  }

  return (
    <div className="admin-desk stack">
      <header className="section-heading">
        <h2>{t.title}</h2>
        <div className="segments">{tabs.map((label,i)=><button key={i} aria-pressed={tab===i} onClick={()=>{
          show(i);setMessage(undefined);setError(null);
          if(i>0&&i<4)setKind(i===1?"textbook":i===2?"paper":"scheme");
        }}>{label}</button>)}</div>
      </header>
      {message && <p className="admin-feedback" role="status">{t[message]}</p>}
      {error !== null && <p className="error admin-feedback" role="alert">{error || t.error}</p>}
      <div className="admin-grid">
        <section hidden={tab!==0} className="panel" aria-labelledby="admin-subject-heading">
          <h2 id="admin-subject-heading">{t.newSubject}</h2>
          <form className="stack" onSubmit={createSubject}>
            <label>{t.english}<input name="name_en" maxLength={100} required /></label>
            <label lang="si">{t.sinhala}<input name="name_si" lang="si" maxLength={100} required /></label>
            <label>{t.slug}
              <input name="slug" autoCapitalize="none" spellCheck={false} maxLength={80}
                pattern="[a-z0-9]+(?:-[a-z0-9]+)*" aria-describedby="admin-slug-hint" required />
              <span id="admin-slug-hint" className="muted">{t.slugHint}</span>
            </label>
            <button className="primary" type="submit" disabled={Boolean(busy)}>{t.create}</button>
          </form>
        </section>
        <section hidden={tab===0||tab>=4} className="panel" aria-labelledby="admin-upload-heading">
          <h2 id="admin-upload-heading">{t.uploadTitle}</h2>
          <form className="stack" onSubmit={upload}>
            <label>{t.subject}
              <select name="subject_id" value={subjectId} onChange={(event) => setSubjectId(event.target.value)} required>
                <option value="">{t.chooseSubject}</option>
                {subjects.map((item) => <option key={item.id} value={item.id}>{subjectName(item.id)}</option>)}
              </select>
            </label>
            <input type="hidden" name="kind" value={kind} />
            {kind==="textbook" && <label>{si?"ශ්‍රේණිය":"Grade"}<select name="grade"><option>10</option><option>11</option></select></label>}
            <label>{si?"භාෂාව":"Language"}<select name="language">
              <option value="si">සිංහල</option><option value="en">English</option><option value="mixed">{si?"මිශ්‍ර":"Mixed"}</option>
            </select></label>
            {kind !== "textbook" &&
              <label>{t.year}<input name="year" type="number" min={1900} max={2100} required /></label>}
            <label>{t.file}
              <input name="file" type="file" accept=".pdf,application/pdf" aria-describedby="admin-file-hint" required />
              <span id="admin-file-hint" className="muted">{t.fileHint}</span>
            </label>
            <button className="primary" type="submit" disabled={Boolean(busy) || !subjects.length}>{t.upload}</button>
          </form>
        </section>
      </div>
      {tab === 5 && <LessonAdmin language={language} subjects={subjects} request={api} />}
      <section hidden={tab!==4} className="panel stack admin-uploads" aria-labelledby="admin-uploads-heading">
        <h2 id="admin-uploads-heading">{t.uploads}</h2>
        {listError !== null && <div>
          <p className="error" role="alert">{listError || t.error}</p>
          <button className="secondary" type="button" onClick={() => setRefresh((value) => value + 1)}>{t.retry}</button>
        </div>}
        {uploads.some((item) => item.kind !== "textbook") && <div>
          <label className="inline-check">
            <input type="checkbox" checked={gemini} onChange={(event) => setGemini(event.target.checked)}
              aria-describedby="admin-gemini-hint" />{t.gemini}
          </label>
          <p className="muted" id="admin-gemini-hint">{t.geminiInfo}</p>
        </div>}
        {uploads.length === 0 && listError === null && <p className="muted">{t.empty}</p>}
        <ul className="admin-list">
          {uploads.map((item) => {
            const data = result?.documentId === item.id ? result.data : undefined;
            return <li key={item.id}>
              <div className="admin-file">
                <div>
                  <h3>{item.title}</h3>
                  <p className="muted">{[subjectName(item.subject_id), t[item.kind], item.year].filter(Boolean).join(" · ")}</p>
                </div>
                <button className="secondary" type="button" disabled={Boolean(busy || job)}
                  onClick={() => processUpload(item)}>{t.process}</button>
              </div>
              <p className="muted">{t.status} · {item.status === "pending" || item.status === "extracted" ? t[item.status] : item.status}</p>
              {job?.documentId === item.id && !data && <p role="status">{t.queued}</p>}
              {data && <div role="status" className="admin-import-status">
                <p>{t[data.stage]}</p>
                {data.pages != null && <p>{t.pages} · {data.pages}</p>}
                {data.mcq != null && <p>{t.questions} · {data.mcq}{data.expected != null ? ` / ${data.expected}` : ""}</p>}
                {data.essays != null && <p>{t.essays} · {data.essays}</p>}
                {data.detail && <p>{data.detail}</p>}
              </div>}
            </li>;
          })}
        </ul>
      </section>
    </div>
  );
}
