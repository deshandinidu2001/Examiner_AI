import type { LessonDetail } from "../components/lesson-desk";
import type { Language } from "./api";
import { contentLanguage, studyText } from "./lesson-text";
import { editorialLesson, type EditorialQuestion } from "./studio-editorial";

export type Concept = {
  title: string;
  points: string[];
  page?: number;
  image?: string;
  prompt?: string;
  group?: string;
};

export type StudioMaterials = { language: Language; concepts: Concept[]; questions?: EditorialQuestion[] };

export function recallPrompt(concept: Concept, language: Language): string {
  if (concept.prompt) return concept.prompt;
  if (/^(?:Page|පිටුව) \d+$/u.test(concept.title) && concept.page) {
    return language === "si" ? `${concept.page} වැනි පිටුවේ එක් ප්‍රධාන කරුණක් සඳහන් කරන්න.`
      : `Recall one key point from textbook page ${concept.page}.`;
  }
  return language === "si" ? `«${concept.title}» පිළිබඳ එක් ප්‍රධාන කරුණක් පැහැදිලි කරන්න.`
    : `How would you explain one key idea about “${concept.title}”?`;
}

export function studyPoints(text: string[], language: Language, scan = false): string[] {
  const segmenter = new Intl.Segmenter(language, { granularity: "sentence" });
  return [...new Set(text.flatMap(value => {
    const normalized = value.replace(/\s+/gu, " ");
    // Check the entire line when it is a short editorial note. A generic direction
    // should not turn into a card just because it was joined to another sentence.
    const pieces = normalized.length <= 220 ? [normalized] : Array.from(segmenter.segment(normalized), item => item.segment);
    return pieces.flatMap(piece => {
      const point = studyText(piece, language, scan);
      return point && point.length >= 10 && point.length <= 485 && !point.endsWith("?") ? [point] : [];
    });
  }))];
}

export function lessonMaterials(lesson: LessonDetail): StudioMaterials {
  const language = contentLanguage(lesson.title, lesson.language);
  const editorial = editorialLesson(lesson);
  if (editorial) return { language, ...editorial };
  const concepts: Concept[] = [];
  const seen = new Set<string>();
  const pageLabel = (page: number) => `${language === "si" ? "පිටුව" : "Page"} ${page}`;

  function add(title: string | undefined | null, text: string[], page?: number, image?: string, scan = false) {
    const points = studyPoints(text, language, scan).filter(point => !seen.has(point)).slice(0, 3);
    if (!points.length) return;
    points.forEach(point => seen.add(point));
    const heading = title ? studyText(title, language, scan) : undefined;
    concepts.push({ title: heading ?? (page ? pageLabel(page) : lesson.title), points, page, image });
  }

  const content = lesson.content;
  const reference = content.references[0]?.pdf_page;
  content.sections.forEach((section, index) => add(section.title, section.paragraphs,
    section.figure?.pdf_page ?? reference, section.figure ? `/lessons/${lesson.id}/figure/sections/${index}` : undefined, true));
  content.examples.forEach((section, index) => add(section.title, section.paragraphs,
    section.figure?.pdf_page ?? reference, section.figure ? `/lessons/${lesson.id}/figure/examples/${index}` : undefined, true));
  add(undefined, [...content.key_theory, ...Object.values(content.notes).flat()], reference, undefined, true);

  if (content.reader?.length) {
    for (const page of content.reader) {
      if (page.needs_review || concepts.length >= 24) continue;
      const figure = page.items.findIndex(item => item.kind === "figure");
      add(page.title, page.items.flatMap(item => "text" in item && item.kind === "paragraph" ? [item.text] : []),
        page.page, figure < 0 ? undefined : `/lessons/${lesson.id}/figure/notes/${page.page}/${figure}`, page.ocr);
    }
  } else {
    content.blocks?.forEach((block, index) => add(block.title, block.paragraphs, block.page,
      block.figure ? `/lessons/${lesson.id}/figure/blocks/${index}` : undefined, true));
  }
  return { language, concepts: concepts.slice(0, 24) };
}
