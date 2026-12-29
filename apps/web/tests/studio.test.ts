import assert from "node:assert/strict";
import { test } from "node:test";
import { contentLanguage, readingText, studyText } from "../app/lib/lesson-text";
import { lessonMaterials } from "../app/lib/studio-content";
import type { LessonDetail } from "../app/components/lesson-desk";

test("reader cleanup preserves book titles, scientific terms and Sinhala joiners", () => {
  const original = "ශ්‍රී ලංකාව Voices from Ancient Sri Lanka ATP GIWIO";
  assert.equal(readingText(original, true), "ශ්‍රී ලංකාව Voices from Ancient Sri Lanka ATP");
  assert.equal(readingText("GIWIO", false), "GIWIO");
  assert.equal(contentLanguage("ජලයේ ගුණ", "mixed"), "si");
  assert.equal(contentLanguage("Water cycle", "en"), "en");
});

test("Studio materials use clean source points and retain original figure indices", () => {
  const lesson: LessonDetail = {
    id: 4, document_id: 11, grade: 10, chapter: "1", language: "si", title: "ජලය", description: "", mcqs: 0, written: 0,
    content: { references: [{ pdf_page: 2, label: "ජලය" }], sections: [], examples: [], notes: {}, key_theory: [], reader: [
      { page: 2, title: "ජලය", needs_review: false, ocr: true, items: [
        { kind: "paragraph", text: "This text is in the wrong language." },
        { kind: "figure", region: { left: 0, top: 0, right: 50, bottom: 50 } },
        { kind: "paragraph", text: "වැසි ජලය ටැංකියක රැස් කළ හැක." },
      ] },
      { page: 3, needs_review: true, items: [{ kind: "paragraph", text: "අපැහැදිලි පාඨයකි." }] },
    ] },
  };
  assert.deepEqual(lessonMaterials(lesson), { language: "si", concepts: [
    { title: "ජලය", points: ["වැසි ජලය ටැංකියක රැස් කළ හැක."], page: 2, image: "/lessons/4/figure/notes/2/1" },
  ] });
});

test("study material rejects OCR debris, generic directions and mismatched languages", () => {
  assert.equal(studyText("Read the chapter and use the original textbook for examples and exercises.", "en"), undefined);
  assert.equal(studyText("SSSIPOTIO - 46:50", "si", true), undefined);
  assert.equal(studyText("ජලය ද්‍රවයකි.", "en"), undefined);
  assert.equal(studyText("ජලයට H2O සූත්‍රය යෙදේ.", "si", true), "ජලයට H2O සූත්‍රය යෙදේ.");
});
