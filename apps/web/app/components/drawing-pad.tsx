"use client";

import { useEffect, useRef, useState, type PointerEvent } from "react";
import type { JSONContent } from "@tiptap/core";
import { imageNode, mapCanvas } from "../lib/booklet-media";
import type { BookletCopy } from "./booklet-copy";

type Stroke = { points: [number, number][]; label: string; color: string };

export function DrawingPad({ documentId, page, t, insert, close }: {
  documentId: number; page: number; t: BookletCopy; insert: (node: JSONContent) => void; close: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const background = useRef<HTMLCanvasElement>(null);
  const strokes = useRef<Stroke[]>([]);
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
      ctx.beginPath();
      ctx.arc(x, y, stroke.label ? 7 : 3, 0, Math.PI * 2);
      ctx.fill();
      if (stroke.label) {
        ctx.font = "bold 32px 'Noto Sans Sinhala Variable', sans-serif";
        ctx.fillText(stroke.label, x + 10, y - 6);
      } else {
        ctx.beginPath();
        ctx.moveTo(x, y);
        for (const point of stroke.points) ctx.lineTo(...point);
        ctx.stroke();
      }
    }
  }

  function draw(event: PointerEvent<HTMLCanvasElement>) {
    const sheet = event.currentTarget;
    if (state !== "ready" || !event.isPrimary) return;
    if (event.type === "pointerdown") {
      sheet.setPointerCapture(event.pointerId);
      strokes.current.push({ points: [], color, label: label.trim() });
      setCount(strokes.current.length);
    } else if (!sheet.hasPointerCapture(event.pointerId) || label.trim()) return;
    const rect = sheet.getBoundingClientRect();
    strokes.current.at(-1)?.points.push([
      (event.clientX - rect.x) * sheet.width / rect.width, (event.clientY - rect.y) * sheet.height / rect.height,
    ]);
    paint();
  }

  return <dialog className="drawing-pad" ref={dialog} aria-label={page ? t.map : t.draw} onCancel={close}>
    <div className="drawing-controls">
      <input aria-label={t.pen} type="color" value={color} onChange={(e) => setColor(e.target.value)} />
      <input type="text" aria-label={t.label} maxLength={45} placeholder={t.label} value={label}
        onChange={(e) => setLabel(e.target.value)} />
      <button type="button" className="secondary" disabled={!count} onClick={() => {
        strokes.current.pop(); setCount(strokes.current.length); paint();
      }}>{t.undo}</button>
    </div>
    <p className="muted">{state === "error" ? t.mapError : state === "loading" ? t.reading : t.mark}</p>
    <canvas hidden={state !== "ready"} ref={canvas} onPointerDown={draw} onPointerMove={draw} />
    <div className="drawing-controls">
      <button type="button" className="secondary" onClick={close}>{t.cancel}</button>
      <button type="button" className="primary" disabled={!count} onClick={() => {
        insert(imageNode(canvas.current!, page ? t.map + " " + page : t.figure)); close();
      }}>{t.insert}</button>
    </div>
  </dialog>;
}
