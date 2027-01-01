"use client";

import { useEffect, useRef, useState } from "react";
import coastline from "../lib/sri-lanka-coast.json";
import type { Language } from "../lib/api";

export type Coordinates = [number, number];
const WIDTH = 500;
const HEIGHT = 505;

export function HistoryMap({ language, point, target, place }: {
  language: Language; point?: Coordinates; target?: Coordinates; place: (value: Coordinates) => void;
}) {
  const ref = useRef<HTMLCanvasElement>(null);
  const [flat, setFlat] = useState(false);
  const [player, setPlayer] = useState<Coordinates>([7.86, 80.7]);
  const si = language === "si";
  const tilt = flat ? 0 : 17;

  useEffect(() => {
    const ctx = ref.current?.getContext("2d");
    if (!ctx) return;
    const project = (lat: number, lon: number, z = 0) => [
      250 + 104 * (lon - 80.7) + (lat - 7.8) * tilt,
      254 - (lat - 7.8) * (flat ? 101 : 88) + z,
    ] as const;
    function polygon(sea: CanvasRenderingContext2D, offset: number) {
      sea.beginPath();
      for (const ring of coastline) {
        ring.forEach(([lon, lat], i) => {
          const [x, y] = project(lat, lon, offset);
          if (i === 0) sea.moveTo(x, y);
          else sea.lineTo(x, y);
        });
        sea.closePath();
      }
    }
    const water = ctx.createLinearGradient(0, 0, WIDTH, HEIGHT);
    water.addColorStop(0, "#0e3741"); water.addColorStop(1, "#081e2a");
    ctx.fillStyle = water; ctx.fillRect(0, 0, WIDTH, HEIGHT);
    ctx.strokeStyle = "#46889466"; ctx.lineWidth = 1;
    for (let lat = 6; lat <= 10; lat += .5) {
      ctx.beginPath(); ctx.moveTo(...project(lat, 78.6)); ctx.lineTo(...project(lat, 82.8)); ctx.stroke();
    }
    for (let lon = 79; lon <= 82; lon += .5) {
      ctx.beginPath(); ctx.moveTo(...project(5.1, lon)); ctx.lineTo(...project(10.5, lon)); ctx.stroke();
    }
    if (!flat) {
      ctx.fillStyle = "#204b47";
      ctx.shadowColor = "#031115b0"; ctx.shadowBlur = 15;
      polygon(ctx, 19); ctx.fill(); ctx.shadowBlur = 0;
      for (let layer = 18; layer > 0; layer -= 2) { polygon(ctx, layer); ctx.fill(); }
    }
    const land = ctx.createLinearGradient(150, 75, 350, 418);
    land.addColorStop(0, "#9dcb8f"); land.addColorStop(.52, "#6ea97a"); land.addColorStop(1, "#53a08a");
    ctx.fillStyle = land; polygon(ctx, 0); ctx.fill(); ctx.strokeStyle = "#c3e1a9"; ctx.lineWidth = 1.35; ctx.stroke();
    ctx.font = "15px system-ui"; ctx.fillStyle = "#bfdde3";
    ctx.fillText("↑ N", 24, 32);
    const pin = (position: Coordinates, color: string, r: number) => {
      const [x, y] = project(...position);
      ctx.beginPath(); ctx.arc(x, y, r, 0, Math.PI * 2); ctx.fillStyle = color; ctx.fill();
      ctx.strokeStyle = "#102b39"; ctx.lineWidth = 1.7; ctx.stroke();
    };
    if (point && target) {
      ctx.beginPath(); ctx.moveTo(...project(...point)); ctx.lineTo(...project(...target));
      ctx.setLineDash([5, 5]); ctx.strokeStyle = "#fff0b4"; ctx.stroke(); ctx.setLineDash([]);
    }
    if (target) pin(target, "#ffffff", 8);
    pin(point ?? player, point ? "#ffb749" : "#d5f4ef88", point ? 7 : 5);
  }, [flat, player, point, target, tilt]);

  return <div className="history-map">
    <div className="tuition-actions"><button type="button" className="secondary" aria-pressed={flat} onClick={() => setFlat(!flat)}>{flat ? "3D" : "2D"}</button>
      <span>{si ? "සිතියම මත සලකුණ තබන්න" : "Place a pin. Arrow keys move the marker. Enter places it."}</span></div>
    <canvas ref={ref} width={WIDTH} height={HEIGHT} tabIndex={0} aria-label={si ? "ශ්‍රී ලංකා සිතියම" : "Interactive map of Sri Lanka"}
      onClick={event => {
        const box = event.currentTarget.getBoundingClientRect();
        const x = (event.clientX - box.left) * WIDTH / box.width;
        const y = (event.clientY - box.top) * HEIGHT / box.height;
        const lat = Math.max(5.7, Math.min(10.1, 7.8 + (254 - y) / (flat ? 101 : 88)));
        const lon = Math.max(79.3, Math.min(82.1, 80.7 + (x - 250 - (lat - 7.8) * tilt) / 104));
        setPlayer([lat, lon]); place([lat, lon]);
      }} onKeyDown={event => {
        const moves: Record<string, Coordinates> = { ArrowUp: [.07, 0], ArrowDown: [-.07, 0], ArrowLeft: [0, -.07], ArrowRight: [0, .07] };
        const move = moves[event.key];
        if (move) {
          event.preventDefault();
          setPlayer(([lat, lon]) => [Math.max(5.7, Math.min(10.1, lat + move[0])), Math.max(79.3, Math.min(82.1, lon + move[1]))]);
        } else if (event.key === "Enter" || event.key === " ") { event.preventDefault(); place(player); }
      }} />
    <output>{(point ?? player).map(value => value.toFixed(2)).join("°, ")}°</output>
  </div>;
}
