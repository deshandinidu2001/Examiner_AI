import assert from "node:assert/strict";
import { test } from "node:test";
import { contentLanguage, readingText, studyText } from "../app/lib/lesson-text";
import { conceptHeading, lessonMaterials, recallPrompt } from "../app/lib/studio-content";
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

test("Studio takes separate chapter concepts and asks specific recall questions", () => {
  const lesson: LessonDetail = {
    id: 5, document_id: 11, grade: 10, chapter: "1", language: "en", title: "Water cycle", description: "", mcqs: 0, written: 0,
    content: { references: [], sections: [], examples: [], notes: {}, key_theory: [], reader: [
      { page: 2, title: "Changes of state", needs_review: false, items: [
        { kind: "heading", text: "Evaporation" },
        { kind: "paragraph", text: "Evaporation is the change of liquid water into water vapour." },
        { kind: "heading", text: "Condensation" },
        { kind: "paragraph", text: "Condensation can be seen on the outside of a cold glass." },
      ] },
      { page: 3, title: "Page 3", needs_review: false, items: [
        { kind: "paragraph", text: "Observe the diagram at the end of this section." },
      ] },
      { page: 4, title: "Page 4", needs_review: false, items: [
        { kind: "paragraph", text: "The water cycle carries moisture between the sky and the ground." },
      ] },
    ] },
  };
  const { concepts } = lessonMaterials(lesson);
  assert.deepEqual(concepts.map(concept => [concept.title, concept.group]), [
    ["Evaporation", "Changes of state"], ["Condensation", "Changes of state"], ["Water cycle", undefined], ["water cycle", undefined],
  ]);
  assert.deepEqual(concepts.map(concept => recallPrompt(concept, "en")), [
    "What is Evaporation?", "Fill in the missing term. ____ can be seen on the outside of a cold glass.", undefined,
    "Fill in the missing term. The ____ carries moisture between the sky and the ground.",
  ]);
  assert.equal(conceptHeading("පිටුව 17", "si"), undefined);
});
