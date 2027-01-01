"use client";

import { useCallback, useEffect, useEffectEvent, useRef, useState, type ReactNode } from "react";
import { Editor, type JSONContent } from "@tiptap/core";
import { Document } from "@tiptap/extension-document";
import { Paragraph } from "@tiptap/extension-paragraph";
import { Text } from "@tiptap/extension-text";
import { Bold } from "@tiptap/extension-bold";
import { HardBreak } from "@tiptap/extension-hard-break";
import { TableKit } from "@tiptap/extension-table";
import { Image } from "@tiptap/extension-image";
import { UndoRedo } from "@tiptap/extensions";
import { api, type Language } from "../lib/api";
import { examRequest, type Booklet, type EssayQuestion, type ExamResult, type TextbookReference } from "../lib/exam";
import { handwrittenPages } from "../lib/booklet-media";
import { bookletCopy } from "./booklet-copy";
import { BookletRecovery } from "./booklet-recovery";
import { examCopy } from "./exam-copy";
import { DrawingPad } from "./drawing-pad";
import { PdfPane } from "./pdf-pane";
import type { ModelSelection } from "./model-picker";

const extensions = [Document, Paragraph, Text, Bold, HardBreak, TableKit, UndoRedo,
  Image.extend({ addInputRules: () => [], parseHTML: () => [] }).configure({ allowBase64: true })];

const roman = "i ii iii iv v vi vii viii ix x xi xii xiii xiv xv xvi xvii xviii xix xx".split(" ");
const sinhala = "අ ආ ඇ ඈ ඉ ඊ උ ඌ එ ඒ ඔ ඕ ක ඛ ග ඝ ච ජ ට ඩ ත ද න ප බ ම ය ර ල ව ස හ".split(" ");

function answerSpaces(questions: EssayQuestion[]): JSONContent[] {
  return questions.flatMap(({ number, labels }) => labels.flatMap(text => [
    { type: "paragraph", content: [{ type: "text", marks: [{ type: "bold" }], text }] },
    ...Array.from({ length: number <= 4 ? 1 : 2 }, () => ({ type: "paragraph" })),
  ]));
}

const answerLabel = /^(\d{1,2})\. (?:\([A-Za-z]+\) ?)+/;

function useScript(path: string, label: string, readOnly = false, wordPaper = false) {
  const mount = useRef<HTMLDivElement>(null);
  const [editor, setEditor] = useState<Editor>();
  const [failed, setFailed] = useState(false);
  const [reload, retry] = useState(0);
  const [rev, setRev] = useState(0);
  const [table, setTable] = useState(false);
  const [bold, setBold] = useState(false);
  const [questions, setQuestions] = useState<EssayQuestion[]>([]);
  useEffect(() => {
    let disposed = false;
    let instance: Editor | undefined;
    Promise.all([
      examRequest<JSONContent | null>(path),
      wordPaper ? examRequest<EssayQuestion[]>(path + "/questions").catch(() => []) : [],
    ]).then(([content, source]) => {
      if (!mount.current || disposed) return;
      setQuestions(source);
      const spaces = answerSpaces(source);
      const hasDraft = content?.content?.some(node => node.type !== "paragraph" || node.content?.length);
      const initial = spaces.length && !hasDraft ? { type: "doc", content: spaces } : content;
      instance = new Editor({
        element: mount.current, editable: !readOnly, extensions,
        content: initial ?? { type: "doc", content: [{ type: "paragraph" }] },
        editorProps: {
          attributes: { role: "textbox", "aria-multiline": "true" },
          handleDrop: () => true,
          handlePaste(view, event) {
            const text = event.clipboardData?.getData("text/plain");
            if (text) view.dispatch(view.state.tr.insertText(text.normalize("NFC")));
            return true;
          },
        },
        onUpdate: () => setRev((value) => value + 1),
        onTransaction: ({ editor }) => {
          setTable(editor.isActive("table"));
          setBold(editor.isActive("bold"));
        },
      });
      setEditor(instance);
    }).catch(() => { if (!disposed) setFailed(true); });
    return () => { disposed = true; instance?.destroy(); };
  }, [path, readOnly, reload, wordPaper]);
  useEffect(() => { editor?.view.dom.setAttribute("aria-label", label); }, [editor, label]);
  return { mount, editor, rev, table, bold, questions, failed,
    retry: () => { setFailed(false); retry(reload + 1); } };
}

export function AnswerBooklet({
  session, documentId, language, info, year, header, busy, seconds, back, leave, submit, onSource,
}: {
  session: number; documentId: number; language: Language; info: Booklet; year: number; header: ReactNode;
  busy: boolean; seconds: number; back?: () => void; leave: () => void; submit: () => void;
  onSource: (source: TextbookReference) => void;
}) {
  const path = `/sessions/${session}/booklet`;
  const t = bookletCopy[language];
  const copy = examCopy[language];
  const wordPaper = info.subject === "science" && year === 2025;
  const { mount, editor, rev, table, bold, failed, retry, questions } =
    useScript(path, copy.answer, false, wordPaper);
  const [question, setQuestion] = useState(1);
  const [part, setPart] = useState(0);
  const [letter, setLetter] = useState(0);
  const [anchor, setAnchor] = useState(0);
  const questionPane = useRef<HTMLDivElement>(null);
  const [drawing, setDrawing] = useState<number>();
  const si=language==="si";
  const [pages,setPages]=useState<JSONContent[]>([]);
  const [reading, setReading] = useState(false);
  const [fileError, setFileError] = useState(false);
  const [status, setStatus] = useState<"saving" | "saved" | "failed" | "limit">();
  const [leaving, setLeaving] = useState(false);
  const upload = useRef<HTMLInputElement>(null);
  const saved = useRef(0);
  const [storedRev, setStoredRev] = useState(0);
  const queue = useRef(Promise.resolve(true));
  const locked = busy || leaving || reading || !editor || !seconds;
  const selected = questions.find(item => item.number === question);
  const sourcePage = info.pages[question] ?? info.start_page;
  const hasSpaces = Boolean(questions.length && editor?.state.doc.children.some(node =>
    node.type.name === "paragraph" && answerLabel.test(node.firstChild?.text ?? "")));
  const words = editor?.getText().split("\n").map(line => hasSpaces ? line.replace(answerLabel, "") : line)
    .join(" ").trim().split(/\s+/).filter(Boolean).length ?? 0;

  function selectQuestion(number: number) {
    setQuestion(number);
    setAnchor(anchor + 1);
    if (questionPane.current) questionPane.current.scrollTop = 0;
    if (!editor || !hasSpaces) return;
    let position = -1;
    editor.state.doc.forEach((node, offset) => {
      if (position < 0 && node.type.name === "paragraph" &&
          Number(answerLabel.exec(node.textContent)?.[1]) === number) {
        position = offset;
      }
    });
    if (position >= 0) {
      const element = editor.view.nodeDOM(position);
      if (element instanceof HTMLElement && mount.current) {
        mount.current.scrollBy({ top: element.getBoundingClientRect().top -
          mount.current.getBoundingClientRect().top - 12 });
      }
    }
  }

  const save = useCallback(() => {
    if (!editor) return Promise.resolve(false);
    const version = rev;
    const task = queue.current.then(async () => {
      if (saved.current >= version || editor.isDestroyed) return true;
      const body = JSON.stringify(editor.getJSON());
      if (new Blob([body]).size > 7_990_000) { setStatus("limit"); return false; }
      setStatus("saving");
      try {
        const response = await api(path, { method: "PUT", headers: { "Content-Type": "application/json" }, body });
        if (!response.ok) throw new Error();
        saved.current = version;
        setStoredRev(version);
        setStatus("saved");
        return true;
      } catch {
        setStatus("failed");
        return false;
      }
    });
    queue.current = task;
    return task;
  }, [editor, path, rev]);

  const flush = useEffectEvent(save);
  const urgent = seconds <= 5;
  useEffect(() => {
    if (!editor || !rev || saved.current >= rev) return;
    const timer = window.setTimeout(() => void save(), urgent ? 0 : 900);
    return () => window.clearTimeout(timer);
  }, [rev, editor, urgent, save]);
  useEffect(() => {
    const timer = window.setInterval(() => void flush(), 12000);
    return () => window.clearInterval(timer);
  }, []);

  useEffect(()=>{
    if(storedRev===rev && !pages.length)return;
    function warn(event:BeforeUnloadEvent){event.preventDefault();event.returnValue=true}
    function saveNow(){if(document.hidden)void flush()}
    window.addEventListener("beforeunload",warn);
    document.addEventListener("visibilitychange",saveNow);
    return ()=>{
      window.removeEventListener("beforeunload",warn);
      document.removeEventListener("visibilitychange",saveNow);
    };
  },[storedRev,rev,pages.length]);

  const editable = !busy && !leaving && seconds > 0;
  useEffect(() => {
    editor?.setEditable(editable, false);
  }, [editor, editable]);

  async function finish(action: () => void) {
    setLeaving(true);
    if (await save()) action();
    setLeaving(false);
  }

  function insert(nodes: JSONContent[]) {
    if (!editor || editor.isDestroyed) return;
    const doc = editor.state.doc;
    const end = doc.content.size;
    const from = doc.lastChild?.type.name === "paragraph" && !doc.lastChild.content.size
      ? end - doc.lastChild.nodeSize : end;
    editor.chain().insertContentAt({ from, to: end }, [...nodes, { type: "paragraph" }]).focus("end").run();
    editor.view.focus();
  }

  async function attach(files: File[]) {
    setReading(true); setFileError(false);
    try {
      const nodes = await handwrittenPages(files, t.upload);
      setPages(nodes);
    } catch {
      setFileError(true);
    } finally {
      setReading(false);
    }
  }

  function marker(options: string[], index: number, advance: (n: number) => void, name: string) {
    const label = options[index] + ".";
    return <div className="part-control">
      <button type="button" aria-label={language === "si" ? label + " එක් කරන්න" : "Insert " + label}
        onMouseDown={(e) => e.preventDefault()} onClick={() => {
          if (!editor) return;
          const chain = editor.chain().focus();
          if (editor.state.selection.$from.parent.content.size) chain.splitBlock();
          chain.unsetBold().insertContent(label + " ").run();
          editor.view.focus();
          advance(Math.min(index + 1, options.length - 1));
          if (options === roman) setLetter(0);
        }}>{label}</button>
      <select aria-label={name} value={index} onChange={(e) => advance(Number(e.target.value))}>
        {options.map((item, n) => <option key={item} value={n}>{item}.</option>)}
      </select>
    </div>;
  }

  return <div className="quiz-layout quiz-with-paper booklet-layout">
    {selected ? <div ref={questionPane} className="quiz-paper word-question"
      role="region" aria-label={copy.questionPrompt} lang="si">
      {/* The server emits allowlisted Word markup and local PNG figures. */}
      <div dangerouslySetInnerHTML={{ __html: selected.html }} />
    </div> : <section className="quiz-paper" aria-label={copy.originalPaper}>
      <PdfPane citation={{ document_id: documentId, pdf_page: sourcePage, book: copy.paper }}
        language={language} anchor={anchor} />
    </section>}
    <section className="panel quiz-main booklet-main">
      <div className="exam-session">{header}
        <button className="secondary" type="button" disabled={busy || reading || leaving || !!pages.length}
          onClick={() => editor ? void finish(leave) : leave()}>{copy.leave}</button>
      </div>
      <h2>{info.section === "whole" ? t.title : info.section === "written"
        ? si ? "ලිඛිත කොටස් · " + t.title : "Written sections · " + t.title
        : t.part + " · " + t.title}</h2>
      <p className="muted">{questions.length
        ? si ? "1–4 ප්‍රශ්න සියල්ලටත්, 5–9 අතරින් ප්‍රශ්න තුනකටත් පිළිතුරු සපයන්න."
          : "Answer questions 1–4 and any three of questions 5–9."
        : t.instructions} {si ? "සිංග්ලිෂ් භාවිත කළ හැක." : "Singlish answers are welcome."}</p>
      {selected && <p className="quiz-paper-help">{copy.paperHelp}{" "}
        <button type="button" onClick={() => onSource({
          document_id: documentId, pdf_page: sourcePage,
          book: `${copy.originalPaper} · ${copy.goto} ${question}`, kind: "paper",
        })}>{copy.readOriginal}</button>
      </p>}
      <div className="booklet-questions" aria-label={copy.questionList}>
        {(questions.length ? questions.map(item => item.number)
          : Array.from({ length: info.section === "whole" || info.section === "written" ? 0 : info.count }, (_, i) => i + 1)).map((n) =>
          <button key={n} type="button" aria-label={t.question + " " + n} aria-pressed={question === n}
            onClick={() => selectQuestion(n)}>{n}</button>)}
        {!!questions.length && !hasSpaces && <button type="button" disabled={locked}
          onClick={() => insert(answerSpaces(questions))}>
          {si ? "අංකිත පිළිතුරු ඉඩ එක් කරන්න" : "Add numbered answer spaces"}
        </button>}
        <button type="button" disabled={locked} onMouseDown={(e) => e.preventDefault()} onClick={() => {
          setPart(0); setLetter(0);
          insert([{ type: "paragraph", content: [
          { type: "text", marks: [{ type: "bold" }], text: question + ". " },
        ] }]); }}>{t.add}</button>
      </div>
      <div className="booklet-sheet">
        <fieldset className="part-tools" disabled={locked}>
          <span>{language === "si" ? "උප කොටස්" : "Subparts"}</span>
          {marker(roman, part, setPart, language === "si" ? "රෝම ඉලක්කම්" : "Roman numeral")}
          {marker(sinhala, letter, setLetter, language === "si" ? "සිංහල අකුර" : "Sinhala letter")}
        </fieldset>
        <fieldset className="booklet-tools" disabled={locked} onMouseDown={(e) => e.preventDefault()}>
          <button type="button" aria-label={t.bold} title={t.bold} aria-pressed={bold}
            onClick={() => editor?.chain().focus().toggleBold().run()}><strong>B</strong></button>
          <button type="button" aria-label={t.undo} title={t.undo} onClick={() => editor?.chain().focus().undo().run()}>↶</button>
          <button type="button" aria-label={t.redo} title={t.redo} onClick={() => editor?.chain().focus().redo().run()}>↷</button>
          {table ? <>
            <button type="button" onClick={() => editor?.chain().focus().addRowAfter().run()}>{t.row}</button>
            <button type="button" onClick={() => editor?.chain().focus().addColumnAfter().run()}>{t.column}</button>
            <button type="button" onClick={() => editor?.chain().focus().deleteTable().run()}>{t.remove}</button>
          </> : <button type="button" onClick={() => editor?.chain().focus().insertTable({ rows: 3, cols: 2 }).run()}>{t.table}</button>}
          <button type="button" onClick={() => setDrawing(0)}>{t.draw}</button>
          {info.maps.map((page, i) => <button type="button" key={page}
            onClick={() => setDrawing(page)}>{t.map} {i + 1}</button>)}
        </fieldset>
        {failed && <p role="alert">{t.openError} <button type="button" onClick={retry}>{t.retry}</button></p>}
        <div className="booklet-content" ref={mount} />
      </div>
      <div className="booklet-upload">
        <button type="button" className="secondary" disabled={locked || !!pages.length} onClick={() => upload.current?.click()}>
          {reading ? t.reading : t.upload}
        </button>
        <input hidden ref={upload} aria-label={t.upload} type="file" multiple accept="application/pdf,image/png,image/jpeg"
          onChange={(e) => {
            const files = Array.from(e.target.files ?? []);
            e.target.value = "";
            if (files.length) void attach(files);
          }} />
        <small>{t.file}</small>
      </div>
      {reading && <progress aria-label={t.reading} />}
      {!!pages.length && <section className="scan-tray">
        <div>{pages.map((node,i)=><figure key={i}>
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src={node.attrs?.src} alt={copy.page+" "+(i+1)} />
          <figcaption>{i+1} <button disabled={!i} aria-label={(si?"පෙර පිටුවට ":"Move earlier ")+(i+1)}
            onClick={()=>{const next=[...pages];next.splice(i-1,0,...next.splice(i,1));setPages(next)}}>←</button>
          <button aria-label={(si?"ඉවත් කරන්න ":"Remove page ")+(i+1)} onClick={()=>setPages(pages.filter((_,j)=>i!==j))}>×</button></figcaption>
        </figure>)}</div>
        <button disabled={locked} className="primary" onClick={()=>{
          if (hasSpaces) editor?.chain().insertContentAt(0, pages).run();
          else insert(pages);
          setPages([]);
        }}>{si?"පිටු ඇතුළත් කරන්න":"Insert pages"}</button>
      </section>}
      {fileError && <p className="error" role="alert">{t.error}</p>}
      {status === "failed" || status === "limit" ? <p className="error" role="alert">{status === "limit" ? t.limit : copy.saveError}</p> : null}
      <div className="quiz-actions">
        {back && <button type="button" className="secondary" disabled={locked || !!pages.length} onClick={() => void finish(back)}>{t.back}</button>}
        <small>{words} {si?"වචන":"words"}</small>
        <span role="status" className="muted">{status === "saving" ? copy.saving : status === "saved" && storedRev === rev ? copy.saved : ""}</span>
        <button className="secondary" type="button" disabled={locked} onClick={() => void save()}>{t.save}</button>
        <button type="button" className="primary" disabled={locked || !!pages.length} onClick={() => void finish(submit)}>{copy.submit}</button>
      </div>
      {drawing !== undefined && <DrawingPad documentId={documentId} page={drawing} t={t}
        insert={(node) => {
          if (hasSpaces) editor?.chain().focus().insertContent(node).run();
          else insert([node]);
        }} close={() => setDrawing(undefined)} />}
    </section>
  </div>;
}

export function BookletResult({ info, language, session, selection, onSource, onReview }: {
  info: Booklet; language: Language; session: number; selection: ModelSelection;
  onSource: (source: TextbookReference) => void; onReview: (result: ExamResult) => void;
}) {
  const path = `/sessions/${session}/booklet`;
  const t = bookletCopy[language];
  const { mount, editor, failed, retry } = useScript(path, t.script, true);
  const [status, setStatus] = useState<"loading" | "failed">();
  const [reason, setReason] = useState("");
  const [choice, setChoice] = useState("");
  const models = selection.options?.models.filter((m) => m.available && m.id.startsWith("gemini-")) ?? [];
  const model = choice || models.find((m) => m.id === selection.value)?.id || models[0]?.id;
  const scheme = (page: number) => onSource({
    bookletSession: session, document_id: 0, pdf_page: page, book: t.scheme, kind: "paper",
  });
  async function review() {
    setStatus("loading");
    try {
      const result = await examRequest<ExamResult>(`${path}/review?model=${model}&language=${language}`, "POST");
      setStatus(undefined);
      onReview(result);
    } catch (failure) {
      const message = failure instanceof Error ? failure.message : "";
      setReason(message.includes("source references")
        ? language === "si" ? "ලකුණු හෝ පිටු අංක තහවුරු කළ නොහැක. වෙනත් ආකෘතියක් තෝරන්න."
          : "Gemini returned unverified marks or page numbers. Try another model."
        : language === "en" && /^(The |There |Check )/.test(message) ? message : t.failed);
      setStatus("failed");
    }
  }
  return <section className="booklet-result">
    <div className="booklet-upload">
      <strong>{info.section === "whole" ? t.title : info.section === "written"
        ? language === "si" ? "ලිඛිත කොටස්" : "Written sections"
        : t.part}</strong>
      <button type="button" className="secondary" onClick={() => scheme(info.scheme_start)}>{t.scheme}</button>
    </div>
    <details><summary>{t.script}</summary><div className="booklet-content" ref={mount} /></details>
    {failed && <p role="alert">{t.openError} <button type="button" onClick={retry}>{t.retry}</button></p>}
    {info.review ? <>
      <p className="muted">{t.notice}</p>
      {info.review.questions.map((row) => <article key={row.number} className="exam-feedback">
        <h3>{t.question} {row.number} · {row.awarded} / {row.possible}</h3>
        <p>{row.feedback}</p>
        <button className="secondary" type="button" onClick={() => scheme(row.scheme_page)}>
          {t.scheme} · {examCopy[language].page} {row.scheme_page}
        </button>
        {row.awarded < row.possible && <BookletRecovery session={session} number={row.number} language={language}
          model={selection.options?.models.some(item => item.id === selection.value && item.available)
            ? selection.value : model} />}
      </article>)}
      <p>{info.review.note}</p>
    </> : editor && (editor.isEmpty ? <p>{t.empty}</p> : !model ? <p>{t.unavailable}</p> : <>
      <p className="muted">{t.consent}</p>
      <div className="booklet-upload">
        <select aria-label={language === "si" ? "AI ආකෘතිය" : "AI model"} value={model} onChange={(e) => setChoice(e.target.value)}>
          {models.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}
        </select>
        <button type="button" className="primary" disabled={status === "loading"} onClick={() => void review()}>{t.review}</button>
      </div>
      {status === "loading" && <p role="status">{t.assessing}</p>}
      {status === "failed" && <p className="error" role="alert">{reason}</p>}
    </>)}
  </section>;
}
