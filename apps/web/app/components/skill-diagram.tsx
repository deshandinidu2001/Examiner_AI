"use client";

import { useEffect, useRef } from "react";

export function SkillDiagram({ item, label }: { item: number; label: string }) {
  const canvas = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const ctx = canvas.current?.getContext("2d");
    if (!ctx) return;
    ctx.fillStyle = "#edf4e8"; ctx.fillRect(0, 0, 520, 218);
    ctx.lineWidth = 4; ctx.strokeStyle = "#214839";
    const line = (coords: number[]) => {
      ctx.beginPath(); ctx.moveTo(coords[0], coords[1]);
      for (let i = 2; i < coords.length; i += 2) ctx.lineTo(coords[i], coords[i + 1]);
      ctx.stroke();
    };
    const oval = (x: number, y: number, w: number, h: number, color: string) => {
      ctx.beginPath(); ctx.ellipse(x, y, w, h, 0, 0, 2 * Math.PI); ctx.fillStyle = color; ctx.fill(); ctx.stroke();
    };
    let points: number[][];
    if (item === 0) {
      line([140, 100, 140, 62, 241, 62]); line([279, 62, 378, 62, 378, 165, 300, 165]);
      line([260, 165, 140, 165, 140, 126]); line([118, 103, 162, 103]); line([128, 123, 152, 123]);
      line([300, 165, 264, 145]); oval(260, 62, 18, 18, "#f3d682");
      line([249, 51, 271, 73]); line([271, 51, 249, 73]);
      points = [[140, 111, 72, 90], [259, 61, 320, 28], [280, 154, 333, 198]];
    } else if (item === 1) {
      ctx.fillStyle = "#34745e"; ctx.fillRect(130, 52, 260, 13);
      for (let x = 140; x < 390; x += 24) oval(x, 91, 8, 20, "#b1d389");
      for (let x = 145; x < 380; x += 32) oval(x, 130 + x % 3 * 9, 11, 9, "#cadd9e");
      line([130, 163, 245, 163]); line([280, 163, 390, 163]);
      oval(245, 162, 13, 10, "#a3bd73"); oval(280, 162, 13, 10, "#a3bd73");
      points = [[145, 58, 87, 29], [343, 89, 428, 75], [263, 164, 273, 196]];
    } else {
      ctx.fillStyle = "#9dc57c"; ctx.fillRect(138, 43, 244, 132); ctx.strokeRect(138, 43, 244, 132);
      oval(246, 109, 77, 44, "#e5f3cd"); oval(342, 123, 22, 22, "#9785bc");
      points = [[145, 51, 95, 24], [242, 92, 218, 20], [340, 125, 429, 173]];
    }
    ctx.font = "bold 15px system-ui";
    points.forEach(([x, y, bx, by], i) => {
      line([x, y, bx, by]); oval(bx, by, 13, 13, "#fcf5d4");
      ctx.fillStyle = "#18372d"; ctx.fillText("ABC"[i], bx - 5, by + 5);
    });
  }, [item]);
  return <canvas className="skill-diagram" ref={canvas} width="520" height="218" role="img" aria-label={label} />;
}
