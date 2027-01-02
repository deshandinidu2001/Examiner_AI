"use client";

import { Download } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { savedPacks, saveOfflinePack, removePack, activeOwner } from "../../public/revision/store.js";
import type { Language } from "../lib/api";
import { examRequest } from "../lib/exam";

export const offlineReader = "/revision/index.html";

type Pack = { id: string; lesson_id: number; owner: number };

export async function installRevisionReader() {
  if (!("serviceWorker" in navigator) || !window.isSecureContext) throw new Error();
  const registration = await navigator.serviceWorker.register("/revision/sw.js", { scope: "/revision/" });
  const worker = registration.active ?? registration.installing ?? registration.waiting;
  if (!worker || worker.state === "redundant") throw new Error();
  if (worker.state === "activated") return;
  await new Promise<void>((resolve, reject) => {
    const dispose = () => { worker.removeEventListener("statechange", check); clearTimeout(timeout); };
    const check = () => {
      if (worker.state === "activated") { dispose(); resolve(); }
      else if (worker.state === "redundant") { dispose(); reject(new Error()); }
    };
    const timeout = window.setTimeout(() => { dispose(); reject(new Error()); }, 10000);
    worker.addEventListener("statechange", check);
    check();
  });
}

export function OfflineDownload({ lesson, language }: { lesson: number; language: Language }) {
  const si = language === "si";
  const [busy, setBusy] = useState(false);
  const [success, setSuccess] = useState(false);
  const [error, setError] = useState("");

  async function download() {
    setBusy(true);
    setError("");
    try {
      await installRevisionReader();
      const pack = await examRequest<Pack>(`/offline/packs/${lesson}`, "POST");
      const owner = String(pack.owner);
      if (activeOwner() !== owner) throw new Error();
      const previous = await savedPacks(owner) as Pack[];
      await saveOfflinePack(pack);
      await Promise.all(previous.filter((item: Pack) => item.lesson_id === lesson && item.id !== pack.id)
        .map((item: Pack) => removePack(item.id)));
      setSuccess(true);
    } catch (cause) {
      const fallback = si ? "බාගත කළ නොහැක. සම්බන්ධතාව සහ දායකත්වය පරීක්ෂා කරන්න."
        : "Couldn’t save the pack on this device. Check your connection and browser storage.";
      setError(!si && cause instanceof Error && cause.message ? cause.message : fallback);
    } finally { setBusy(false); }
  }

  return <div className="offline-download">
    <button type="button" className="secondary" disabled={busy} onClick={() => void download()}>
      <Download size={17} aria-hidden="true" />{si ? "නොබැඳි කට්ටලය බාගන්න" : "Download for offline revision"}
    </button>
    {error && <p role="alert" className="error">{error} <Link href="/subscription">Plus</Link></p>}
    {success && <p role="status"><a href={offlineReader}>{si ? "බාගත් කට්ටල විවෘත කරන්න" : "Open downloaded packs"}</a></p>}
  </div>;
}
