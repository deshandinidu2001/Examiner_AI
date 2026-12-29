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
  named?: false;
};

export type StudioMaterials = { language: Language; concepts: Concept[]; questions?: EditorialQuestion[] };

export function conceptHeading(text: string | undefined | null, language: Language, scan = false): string | undefined {
  const title = text && studyText(text, language, scan);
  if (!title || title.length > 100 || title.split(" ").length > 12
    || /^(?:(?:textbook\s+)?(?:page|chapter|section|exercise|activity|පිටුව|පරිච්ඡේදය|ක්‍රියාකාරකම)\s*[\d.:-]*|[\d.:-]+)$/iu.test(title)
    || /[?!]/u.test(title)) return;
  return title;
}

function definition(point: string, language: Language) {
  const match = language === "si"
    ? /^(.{3,75}?)\s+යනු\s+(.+)/u.exec(point)
    : /^(.{3,75}?)\s+(is|are|means|refers to)\s+(.+)/iu.exec(point);
  const term = conceptHeading(match?.[1], language);
  if (!term || term.split(" ").length > 7
    || /^(?:this|that|these|it|they|there|we|මෙය|එය|ඒවා|එහි)(?:\s|$)/iu.test(term)) return;
  return { term, plural: match?.[2]?.toLowerCase() === "are" };
}

export function recallPrompt(concept: Concept, language: Language): string | undefined {
  if (concept.prompt) return concept.prompt;
  if (concept.named === false || !conceptHeading(concept.title, language)) return;
  const point = concept.points[0];
  const defined = definition(point, language);
  if (defined) {
    if (language === "si") return `${defined.term} යනු කුමක් ද?`;
    const term = defined.term.replace(/^(?:A|An|The)\s/u, article => article.toLowerCase());
    return `What ${defined.plural ? "are" : "is"} ${term}?`;
  }
  const offset = point.toLocaleLowerCase().indexOf(concept.title.toLocaleLowerCase());
  if (offset >= 0 && point.length - concept.title.length >= 18 &&
    !/[\p{L}\p{M}]/u.test(point[offset - 1] ?? "") &&
    !/[\p{L}\p{M}]/u.test(point[offset + concept.title.length] ?? "")) {
    const cloze = point.slice(0, offset) + "____" + point.slice(offset + concept.title.length);
    return language === "si" ? `හිස් තැන පුරවන්න. ${cloze}` : `Fill in the missing term. ${cloze}`;
  }
  return language === "si" ? `${concept.title} පිළිබඳ පාඩමේ දක්වන කරුණක් පැහැදිලි කරන්න.`
    : `What does the lesson explain about ${concept.title}?`;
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
  function add(title: string | undefined | null, text: string[], page?: number, image?: string, scan = false, group?: string) {
    const points = studyPoints(text, language, scan).filter(point => !seen.has(point)).slice(0, 3);
    if (!points.length) return;
    points.forEach(point => seen.add(point));
    const heading = conceptHeading(title, language, scan) ?? definition(points[0], language)?.term;
    concepts.push({ title: heading ?? lesson.title, points, page, image,
      ...(heading ? {} : { named: false as const }), ...(group && group !== heading ? { group } : {}) });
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
      const group = conceptHeading(page.title, language, page.ocr);
      const sections: { title?: string; points: string[]; figure?: number }[] = [{ title: group, points: [] }];
      for (const [index, item] of page.items.entries()) {
        const section = sections[sections.length - 1];
        if (item.kind === "heading") {
          const title = conceptHeading(item.text, language, page.ocr);
          if (title && title !== section.title) {
            if (section.points.length) sections.push({ title, points: [] });
            else section.title = title;
          }
        } else if ("text" in item) section.points.push(item.text);
        else if (item.kind === "figure") section.figure ??= index;
      }
      for (const section of sections) {
        const image = section.figure === undefined ? undefined : `/lessons/${lesson.id}/figure/notes/${page.page}/${section.figure}`;
        add(section.title, section.points, page.page, image, page.ocr, group);
      }
    }
  } else {
    content.blocks?.forEach((block, index) => add(block.title, block.paragraphs, block.page,
      block.figure ? `/lessons/${lesson.id}/figure/blocks/${index}` : undefined, true));
  }
  return { language, concepts: concepts.slice(0, 24) };
}
