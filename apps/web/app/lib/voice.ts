import type { Language } from "./api";

export interface VoiceOutput {
  speak(text: string): boolean;
  cancel(): void;
}

export function browserVoice(language: Language): VoiceOutput {
  const synthesis = window.speechSynthesis;
  return {
    speak(text) {
      const voice = synthesis?.getVoices().find((item) =>
        item.lang.toLowerCase().split(/[-_]/)[0] === language);
      if (!voice) return false;
      const sentence = new SpeechSynthesisUtterance(text);
      sentence.lang = voice.lang;
      sentence.voice = voice;
      const started = performance.now();
      sentence.onstart = () => {
        performance.measure("examiner.voice.tts_queue", { start: started, end: performance.now() });
      };
      synthesis.speak(sentence);
      return true;
    },
    cancel() { synthesis?.cancel(); },
  };
}

export function voiceUrl() {
  const configured = process.env.NEXT_PUBLIC_VOICE_WS_URL;
  if (configured) return configured;
  const host = window.location.hostname;
  if (["127.0.0.1", "localhost"].includes(host)) return `ws://${host}:8000/voice`;
  throw new Error("Voice endpoint is unavailable.");
}
