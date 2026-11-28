import re
from bisect import bisect_right
from collections import defaultdict
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from unicodedata import normalize

import regex

from app.ingest.classify import Language
from app.ingest.page_text import score_text

MIN_TOKENS = 300
TARGET_TOKENS = 420
MAX_TOKENS = 500
OVERLAP_TOKENS = 60
GRAPHEME = regex.compile(r"\X")
CHAPTER = re.compile(r"^(?:chapter|lesson|unit|පාඩම|පරිච්ඡේදය|ඒකකය)\s+(\d{1,2})(?!\d)", re.IGNORECASE)
SECTION = re.compile(r"^(\d{1,2})(?:\.\d{1,2}){1,3}[.)]?\s+(\D.+)")
PAGE_LABEL = re.compile(
    r"(?:page\s+|පිටුව\s+)?[\[(–-]?\s*(\d{1,3}|[ivxlcdm]{1,6})\s*[\]).–-]?",
    re.IGNORECASE,
)
FOOTER = re.compile(r"නොමිලේ|බෙදාහැරීම")
ROMAN_VALUES = {"i": 1, "v": 5, "x": 10, "l": 50, "c": 100, "d": 500, "m": 1000}
TokenOffsets = Callable[[str], Sequence[tuple[int, int]]]


@dataclass(frozen=True, slots=True)
class TextbookPage:
    number: int
    text: str
    language: Language | None


@dataclass(frozen=True, slots=True)
class TextChunk:
    pdf_page: int
    position: int
    printed_page: str | None
    chapter: str | None
    section: str | None
    language: Language
    text: str
    token_count: int


def page_lines(text: str) -> list[str]:
    return [line.strip() for line in normalize("NFC", text).splitlines() if line.strip()]


def page_candidates(lines: list[str], pdf_number: int) -> dict[tuple[str, int], str]:
    candidates = {}
    for line in [*lines[:2], *lines[-5:]]:
        token = line
        if FOOTER.search(line):
            # Some scanned footers place the printed number beside the distribution notice.
            edges = re.search(r"^(\d{1,3})\s|\s(\d{1,3})$", line)
            if edges:
                token = edges[1] or edges[2]
        match = PAGE_LABEL.fullmatch(token)
        if match is None:
            continue
        label = match[1].lower()
        if label.isdecimal():
            kind, value = "decimal", int(label)
        elif pdf_number <= 30:
            kind = "roman"
            digits = [ROMAN_VALUES[char] for char in label]
            value = sum(
                -digit if digit < following else digit
                for digit, following in zip(digits, [*digits[1:], 0], strict=True)
            )
        else:
            continue
        if 0 < value <= pdf_number + 30:
            candidates[kind, pdf_number - value] = str(value) if kind == "decimal" else label
    return candidates


def infer_printed_pages(pages: Sequence[TextbookPage]) -> dict[int, str]:
    options = {page.number: page_candidates(page_lines(page.text), page.number) for page in pages}
    support: dict[tuple[str, int], set[int]] = defaultdict(set)
    for number, choices in options.items():
        for key in choices:
            support[key].add(number)
    labels = {}
    for number, choices in options.items():
        ranked = sorted(
            (len(support[key]), label)
            for key, label in choices.items()
            if len(support[key]) >= 3
            and any(
                neighbor in support[key]
                for neighbor in range(number - 2, number + 3)
                if neighbor != number
            )
        )
        if ranked and (len(ranked) == 1 or ranked[-1][0] > ranked[-2][0]):
            labels[number] = ranked[-1][1]
    return labels


def grapheme_floor(boundaries: list[int], offset: int) -> int:
    return boundaries[bisect_right(boundaries, offset) - 1]


def grapheme_boundaries(text: str) -> list[int]:
    boundaries = [0]
    for match in GRAPHEME.finditer(text):
        end = match.end()
        # Sinhala hal kirīma plus ZWJ binds the following consonant.
        if (
            end < len(text)
            and text[max(0, end - 2) : end] == "\u0dca\u200d"
            and "\u0d9a" <= text[end] <= "\u0dc6"
        ):
            continue
        boundaries.append(end)
    return boundaries


def token_windows(text: str, offsets: TokenOffsets) -> Iterator[tuple[str, int]]:
    tail = text.strip()
    while tail:
        spans = offsets(tail)
        if len(spans) <= MAX_TOKENS:
            if spans:
                yield tail, len(spans)
            return

        boundaries = grapheme_boundaries(tail)
        target = min(TARGET_TOKENS, max(MIN_TOKENS, (len(spans) + OVERLAP_TOKENS) // 2))
        cut = grapheme_floor(boundaries, spans[target - 1][1])
        # Prefer a word boundary near the target when the chunk still has at least 300 tokens.
        word_end = tail.rfind(" ", spans[MIN_TOKENS - 1][1], cut)
        if word_end > 0:
            cut = grapheme_floor(boundaries, word_end)

        candidate = tail[:cut].rstrip()
        candidate_tokens = offsets(candidate)
        while len(candidate_tokens) > MAX_TOKENS:
            cut = grapheme_floor(boundaries, candidate_tokens[MAX_TOKENS - 16][0])
            candidate = tail[:cut].rstrip()
            candidate_tokens = offsets(candidate)
        if not candidate_tokens:
            raise ValueError("A grapheme exceeds the passage token budget.")
        yield candidate, len(candidate_tokens)

        current_span = candidate_tokens[max(0, len(candidate_tokens) - OVERLAP_TOKENS)]
        overlap_start = grapheme_floor(boundaries, current_span[0])
        tail = tail[overlap_start if 0 < overlap_start < cut else cut :].lstrip()


def make_chunks(
    pages: Sequence[TextbookPage], offsets: TokenOffsets, book_language: Language | None
) -> Iterator[TextChunk]:
    printed_pages = infer_printed_pages(pages)
    chapter = section = chapter_number = None
    for page in pages:
        position = 0
        lines: list[str] = []
        segments = []
        for index, line in enumerate(page_lines(page.text)):
            heading_shaped = len(line) <= 115 and not line.endswith(("?", "!", "…"))
            chapter_match = CHAPTER.match(line) if index < 6 and heading_shaped else None
            section_match = SECTION.match(line) if heading_shaped else None
            if chapter_match or section_match:
                if lines:
                    segments.append((chapter, section, "\n".join(lines)))
                lines.clear()
                number = str(int((chapter_match or section_match)[1]))
                if chapter_match:
                    chapter, chapter_number, section = line, number, None
                else:
                    if chapter_number != number:
                        chapter, chapter_number = number, number
                    section = line
            lines.append(line)
        if lines:
            segments.append((chapter, section, "\n".join(lines)))
        for heading, subheading, segment in segments:
            for text, count in token_windows(segment, offsets):
                language = score_text(text, "embedded").language or page.language or book_language
                if language:
                    position += 1
                    yield TextChunk(
                        page.number,
                        position,
                        printed_pages.get(page.number),
                        heading,
                        subheading,
                        language,
                        text,
                        count,
                    )
