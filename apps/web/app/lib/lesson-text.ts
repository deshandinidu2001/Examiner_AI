import type { Language } from "./api";

const sinhala = /[\u0D85-\u0DC6]/u;
const latin = /\p{Script=Latin}/u;
const otherScript = /[\p{Script=Tamil}\p{Script=Devanagari}\p{Script=Cyrillic}\p{Script=Han}]/u;
const visibleOcrDamage = /[\uFFFD\p{Co}]|\b(?:GIWIO|SSSIPOTIO|avGav(?: Few)?|2EIO|aBoaxss|gfomEe)\b/giu;
const reportedShortArtifacts = /\b(?:Ew|wR)\b/gu;
const unevenCaps = /\b[a-z][a-zA-Z]*[A-Z][a-zA-Z]*[A-Z][a-zA-Z]{2,}\b/g;
const genericDirections = /^(?:පාඩම කියවා මුල් පෙළපොතේ අදාළ උදාහරණ හා අභ්‍යාස බලන්න|Read the chapter and use the original textbook for examples and exercises)[.!]?$/iu;

export function contentLanguage(title: string, declared: Language | "mixed"): Language {
  if (declared !== "mixed") return declared;
  return sinhala.test(title) ? "si" : "en";
}

export function readingText(text: string, fromScan: boolean): string {
  const normalized = text.normalize("NFC");
  if (!fromScan) return normalized;
  return normalized.replace(/\bBODHI\s+2EIO\b/giu, "").replace(visibleOcrDamage, "")
    .replace(reportedShortArtifacts, "").replace(unevenCaps, "")
    .replace(/[^\S\n]{2,}/gu, " ").trim();
}

export function studyText(text: string, language: Language, fromScan = false): string | undefined {
  const cleaned = readingText(text, fromScan).replace(/\s+/gu, " ").trim();
  if (!cleaned || genericDirections.test(cleaned) || otherScript.test(cleaned)) return;
  const letters = Array.from(cleaned);
  const count = letters.filter(letter => sinhala.test(letter)).length;
  const english = letters.filter(letter => latin.test(letter)).length;
  if (language === "si" && count < Math.max(3, english * 1.1)) return;
  if (language === "en" && (english < 3 || count > english / 4)) return;
  if (fromScan && (/\b[A-Z]{7,}\b/u.test(cleaned) || /[|_~]{2,}|(?:\S\s){5}\S$/u.test(cleaned))) return;
  return cleaned;
}
