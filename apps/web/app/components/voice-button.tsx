"use client";

import { Mic, MicOff } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { restoreSession, type Citation, type Language } from "../lib/api";
import { browserVoice, voiceUrl } from "../lib/voice";

const copy = {
  en: { start: "Start microphone", stop: "Stop microphone", open: "Connecting microphone…",
    ready: "Listening", busy: "Preparing voice answer…",
    error: "Voice is unavailable. Check microphone access and try again.",
    quota: "You’ve used today’s study requests.", noVoice: "No matching voice is installed. Read the answer below." },
  si: { start: "මයික්‍රෆෝනය අරඹන්න", stop: "මයික්‍රෆෝනය නවත්වන්න", open: "මයික්‍රෆෝනය සම්බන්ධ වෙමින්…",
    ready: "සවන් දෙමින්", busy: "හඬ පිළිතුර සකසමින්…",
    error: "හඬ සේවාව ලබාගත නොහැක. මයික්‍රෆෝන අවසරය පරීක්ෂා කරන්න.",
    quota: "අද අධ්‍යයන ඉල්ලීම් සීමාව අවසන්.", noVoice: "සුදුසු හඬක් ස්ථාපනය කර නැත. පහත පිළිතුර කියවන්න." },
};

type Props = {
  language: Language; subject: string; topic?: number; disabled: boolean;
  onActive: (active: boolean) => void;
  onSpeech: () => void; onTranscript: (text: string) => void;
  onDelta: (text: string) => void; onCitations: (items: Citation[]) => void;
};
type Message =
  | { type: "ready" | "speech" | "done" }
  | { type: "transcript" | "delta"; text: string }
  | { type: "citations"; items: Citation[] }
  | { type: "error"; code: string };

export function VoiceButton(props: Props) {
  const { language, subject, topic, disabled } = props;
  const [active, setActive] = useState(false);
  const [status, setStatus] = useState("");
  const stop = useRef<(() => void) | null>(null);
  const t = copy[language];

  useEffect(() => () => { stop.current?.(); }, []);

  async function toggle() {
    if (stop.current) {
      stop.current();
      setActive(false);
      setStatus("");
      return;
    }
    let closed = false;
    let media: MediaStream | undefined;
    let context: AudioContext | undefined;
    let socket: WebSocket | undefined;
    let node: AudioWorkletNode | undefined;
    let part = "";
    let hasVoice = true;
    const playback = browserVoice(language);
    const close = () => {
      closed = true;
      stop.current = null;
      props.onActive(false);
      playback.cancel();
      socket?.close();
      node?.disconnect();
      media?.getTracks().forEach((track) => track.stop());
      void context?.close().catch(() => undefined);
    };
    const fail = (message = t.error) => {
      if (closed) return;
      close();
      setActive(false);
      setStatus(message);
    };
    const speakPart = (force: boolean) => {
      const last = Math.max(part.lastIndexOf("."), part.lastIndexOf("?"),
        part.lastIndexOf("!"), part.lastIndexOf("\n")) + 1;
      const end = force ? part.length : last;
      if (!end) return;
      const text = part.slice(0, end).trim();
      part = part.slice(end);
      if (text && hasVoice) hasVoice = playback.speak(text);
    };

    stop.current = close;
    props.onActive(true);
    setActive(true);
    setStatus(t.open);
    try {
      const url = voiceUrl();
      context = new AudioContext({ sampleRate: 16000 });
      const resumed = context.resume();
      const [, stream, session] = await Promise.all([
        resumed,
        navigator.mediaDevices.getUserMedia({
          audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true },
        }).then((result) => {
          if (closed) result.getTracks().forEach((track) => track.stop());
          media = result;
          return result;
        }),
        restoreSession(),
        context.audioWorklet.addModule("/voice-pcm.js"),
      ]);
      if (closed) return;
      if (!session || context.sampleRate !== 16000) throw new Error("Voice setup failed.");
      node = new AudioWorkletNode(context, "voice-pcm");
      socket = new WebSocket(url);
      socket.onopen = () => socket?.send(JSON.stringify({
        type: "start", token: session.access_token, language,
        subject: subject || null, topic_id: topic ?? null,
      }));
      socket.onerror = () => fail();
      socket.onclose = () => fail();
      socket.onmessage = ({ data }: MessageEvent<string>) => {
        if (closed) return;
        const message = JSON.parse(data) as Message;
        switch (message.type) {
          case "ready": {
            context?.createMediaStreamSource(stream).connect(node!);
            node?.connect(context!.destination);
            setStatus(t.ready);
            break;
          }
          case "speech":
            playback.cancel();
            part = "";
            hasVoice = true;
            props.onSpeech();
            setStatus(t.ready);
            break;
          case "transcript":
            props.onTranscript(message.text);
            setStatus(t.busy);
            break;
          case "citations":
            props.onCitations(message.items);
            break;
          case "delta":
            props.onDelta(message.text);
            part += message.text;
            speakPart(false);
            break;
          case "done":
            speakPart(true);
            setStatus(hasVoice ? t.ready : t.noVoice);
            break;
          case "error":
            fail(message.code === "quota" ? t.quota : t.error);
            break;
        }
      };
      node.port.onmessage = ({ data }: MessageEvent<ArrayBuffer>) => {
        if (socket?.readyState !== WebSocket.OPEN) return;
        if (socket.bufferedAmount > 65536) fail();
        else socket.send(data);
      };
    } catch {
      fail();
    }
  }

  return <div className="stack">
    <button type="button" className="secondary" onClick={toggle} disabled={disabled && !active}
      aria-pressed={active} aria-label={active?t.stop:t.start} title={active?t.stop:t.start}>{active?<MicOff size={18}/>:<Mic size={18}/> }</button>
    {status && <p role="status" className="muted">{status}</p>}
  </div>;
}
