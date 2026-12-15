"use client";

import { useEffect, useRef, useState, type PointerEvent } from "react";
import type { JSONContent } from "@tiptap/core";
import { imageNode, mapCanvas } from "../lib/booklet-media";
import type { BookletCopy } from "./booklet-copy";

const tools = ["Pen","Line","Arrow","Rectangle","Circle","Eraser"] as const;
type Stroke = { tool: typeof tools[number]; points: [number, number][]; label: string; color: string };

export function DrawingPad({ documentId, page, t, insert, close }: {
  documentId: number; page: number; t: BookletCopy; insert: (node: JSONContent) => void; close: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const background = useRef<HTMLCanvasElement>(null);
  const strokes = useRef<Stroke[]>([]);
  const [tool, choose] = useState<Stroke["tool"]>("Pen");
  const [zoom, scale] = useState(1);
  const si = t.pen !== "Pen";
  const [color, setColor] = useState(page ? "#c31037" : "#251d35");
  const [label, setLabel] = useState("");
  const [state, setState] = useState<"loading" | "error" | "ready">("loading");
  const [count, setCount] = useState(0);

  useEffect(() => {
    dialog.current?.showModal();
    let active = true;
    async function prepare() {
      const sheet = page ? await mapCanvas(documentId, page) : document.createElement("canvas");
      if (!page) {
        sheet.width = 1450;
        sheet.height = 900;
        const context = sheet.getContext("2d")!;
        context.fillStyle = "white";
        context.fillRect(0, 0, sheet.width, sheet.height);
      }
      if (!active || !canvas.current) return;
      background.current = sheet;
      canvas.current.width = sheet.width;
      canvas.current.height = sheet.height;
      canvas.current.getContext("2d")!.drawImage(sheet, 0, 0);
      setState("ready");
    }
    prepare().catch(() => { if (active) setState("error"); });
    return () => { active = false; };
  }, [page, documentId]);

  function paint() {
    const ctx = canvas.current!.getContext("2d")!;
    ctx.drawImage(background.current!, 0, 0);
    for (const stroke of strokes.current) {
      const [x, y] = stroke.points[0];
      ctx.strokeStyle = ctx.fillStyle = stroke.color;
      ctx.lineWidth = 5;
      ctx.lineCap = ctx.lineJoin = "round";
      if(stroke.tool==="Eraser"){
        ctx.save();
        ctx.beginPath();
        for(const [a,b] of stroke.points){ctx.moveTo(a+22,b);ctx.arc(a,b,22,0,Math.PI*2);}
        ctx.clip();
        ctx.drawImage(background.current!,0,0);
        ctx.restore();
        continue;
      }
      ctx.beginPath();
      ctx.arc(x, y, stroke.label ? 7 : 3, 0, Math.PI * 2);
      ctx.fill();
      if (stroke.label) {
        ctx.font = "bold 32px 'Noto Sans Sinhala Variable', sans-serif";
        ctx.fillText(stroke.label, x + 10, y - 6);
      } else {
        ctx.beginPath();
        ctx.moveTo(x, y);
        const [a,b]=stroke.points.at(-1)!;
        if(stroke.tool==="Rectangle") ctx.rect(x,y,a-x,b-y);
        else if(stroke.tool==="Circle"){
          ctx.beginPath();
          ctx.arc(x,y,Math.hypot(a-x,b-y),0,2*Math.PI);
        } else if(stroke.tool==="Pen") for (const point of stroke.points) ctx.lineTo(...point);
        else {
          ctx.lineTo(a,b);
          if(stroke.tool==="Arrow") for(const offset of [-.52,.52]){
            const angle=Math.atan2(b-y,a-x)+offset;
            ctx.moveTo(a,b);
            ctx.lineTo(a-30*Math.cos(angle),b-30*Math.sin(angle));
          }
        }
        ctx.stroke();
      }
    }
  }

  function draw(event: PointerEvent<HTMLCanvasElement>) {
    const sheet = event.currentTarget;
    if (state !== "ready" || !event.isPrimary) return;
    if (event.type === "pointerdown") {
      sheet.setPointerCapture(event.pointerId);
      strokes.current.push({ points: [], color, tool, label: tool==="Eraser" ? "" : label.trim() });
      setCount(strokes.current.length);
    } else if (!sheet.hasPointerCapture(event.pointerId) || (label.trim() && tool!=='Eraser')) return;
    const rect = sheet.getBoundingClientRect();
    strokes.current.at(-1)?.points.push([
      (event.clientX - rect.x) * sheet.width / rect.width, (event.clientY - rect.y) * sheet.height / rect.height,
    ]);
    paint();
  }

  return <dialog className="drawing-pad" ref={dialog} aria-label={page ? t.map : t.draw} onCancel={close}>
    <div className="drawing-controls">
      <select aria-label={si?"මෙවලම":"Drawing tool"} value={tool} onChange={e=>{choose(e.target.value as Stroke["tool"]);setLabel("")}}>
        {tools.map((item,i)=><option value={item} key={item}>{si?["පෑන","රේඛාව","ඊතලය","සෘජුකෝණය","වෘත්තය","මකනය"][i]:item}</option>)}
      </select>
      <select aria-label={si?"විශාලනය":"Magnification"} value={zoom} onChange={e=>scale(Number(e.target.value))}>
        {[1,1.5,2,3].map(n=><option key={n} value={n}>{100*n}%</option>)}
      </select>
      <button className="secondary" disabled={!count} onClick={()=>{strokes.current=[];setCount(0);paint()}}>{si?"මකන්න":"Clear"}</button>
      <input aria-label={t.pen} type="color" value={color} onChange={(e) => setColor(e.target.value)} />
      <input type="text" aria-label={t.label} maxLength={45} placeholder={t.label} value={label}
        onChange={(e) => setLabel(e.target.value)} />
      <button type="button" className="secondary" disabled={!count} onClick={() => {
        strokes.current.pop(); setCount(strokes.current.length); paint();
      }}>{t.undo}</button>
    </div>
    <p className="muted">{state === "error" ? t.mapError : state === "loading" ? t.reading : t.mark}</p>
    <div className="drawing-view"><canvas style={zoom>1?{width:zoom*100+"%",maxWidth:"none",maxHeight:"none"}:{}} hidden={state !== "ready"} ref={canvas} onPointerDown={draw} onPointerMove={draw} /></div>
    <div className="drawing-controls">
      <button type="button" className="secondary" onClick={close}>{t.cancel}</button>
      <button type="button" className="primary" disabled={!count} onClick={() => {
        insert(imageNode(canvas.current!, page ? t.map + " " + page : t.figure)); close();
      }}>{t.insert}</button>
    </div>
  </dialog>;
}
