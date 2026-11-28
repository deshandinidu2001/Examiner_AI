import re
from collections import defaultdict
from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from typing import Literal
from unicodedata import normalize

from app.ingest.mcq import clean

MAIN = re.compile(
    r"(?m)^[ \t]*(?:(?:Question|ප්‍රශ්න\s+අංකය?)[ \t]+)?"
    r"(?P<number>\d{1,2})(?:[ \t]*[.):;][ \t]+(?=\D)|[ \t]+(?=\([A-Hඅආඉඊඋivx]))",
    re.IGNORECASE,
)
ROMAN = re.compile(r"(?im)^[ \t]*\((?P<label>viii|vii|iii|vi|iv|ix|ii|v|x|i)\)[ \t]*")
SECTION = re.compile(r"(?m)^[ \t]*\((?P<label>[A-Hඅආඉඊඋ])\)[ \t]*")
LETTER = re.compile(r"(?m)^[ \t]*\((?P<label>[a-h])\)[ \t]*")
PART_PATTERN = r"^(?:[A-Hඅආඉඊඋ]|(?:[A-Hඅආඉඊඋ]\.)?(?:i|ii|iii|iv|v|vi|vii|viii|ix|x|[a-h]))$"
MARK_VALUE = r"(?P<value>\d{1,2}(?:\.\d{1,2})?|100)"
MARK_SUFFIX = re.compile(
    r"(?i)[\[(]\s*(?:marks?\s*[:=]?\s*|ලකුණු\s*[:=]?\s*)"
    + MARK_VALUE
    + r"(?:\s*(?:යි|ය|කි|සි))?\s*[\])]"
    r"|[\[(]\s*(?P<leading>\d{1,2}(?:\.\d{1,2})?|100)\s*(?:marks?|ලකුණු)\s*[\])]"
)
POINT = re.compile(r"(?im)^[ \t]*(?:[-–•*]|point[ \t]+\d+[.:])[ \t]+(?P<text>\S.+)$")
COPIED_FOOTER = re.compile(
    r"(?im)^[ \t]*(?:\[?downloaded from\b.*|\*{3,}.*|\[?(?:turn over|continued on)\b.*)$"
)

ItemKey = tuple[int, str]


@dataclass(frozen=True, slots=True)
class NumberedBlock:
    number: int
    page: int
    raw: str


@dataclass(frozen=True, slots=True)
class EssayItem:
    number: int
    part: str
    page: int
    text: str
    raw: str
    marks: Decimal
    kind: Literal["structured", "essay"]
    confidence: float

    @property
    def key(self) -> ItemKey:
        return self.number, self.part


@dataclass(frozen=True, slots=True)
class ScoredPoint:
    text: str
    marks: Decimal


@dataclass(frozen=True, slots=True)
class PartBlock:
    label: str
    text: str
    offset: int


def numbered_blocks(
    pages: Mapping[int, str], expected: int, verified_numbers: Mapping[int, list[int]]
) -> dict[int, list[NumberedBlock]]:
    candidates: dict[int, list[NumberedBlock]] = defaultdict(list)
    active_number: int | None = None
    active_page = 1
    pieces: list[str] = []
    for page, text in sorted(pages.items()):
        text = normalize("NFC", text)
        if page - 1 not in pages and active_number is not None:
            candidates[active_number].append(
                NumberedBlock(active_number, active_page, "\n".join(pieces).strip())
            )
            active_number, pieces = None, []
        elif active_number is not None:
            pieces.append("\f")
        previous_end = 0
        allowed = verified_numbers.get(page, list(range(1, expected + 1)))
        for marker in MAIN.finditer(text):
            number = int(marker["number"])
            if number not in allowed:
                continue
            if active_number is not None:
                pieces.append(text[previous_end : marker.start()])
                candidates[active_number].append(
                    NumberedBlock(active_number, active_page, "\n".join(pieces).strip())
                )
            active_number, active_page, pieces = number, page, []
            previous_end = marker.end()
        if active_number is not None:
            pieces.append(text[previous_end:])
    if active_number is not None:
        candidates[active_number].append(
            NumberedBlock(active_number, active_page, "\n".join(pieces).strip())
        )
    return dict(candidates)


def slices(raw: str, pattern: re.Pattern[str]) -> list[PartBlock]:
    markers = list(pattern.finditer(raw))
    return [
        PartBlock(
            marker["label"],
            raw[
                marker.end() : markers[index + 1].start() if index + 1 < len(markers) else len(raw)
            ],
            marker.end(),
        )
        for index, marker in enumerate(markers)
    ]


def parts(raw: str) -> list[PartBlock]:
    sections = slices(raw, SECTION)
    if not sections:
        return [
            PartBlock(part.label.lower(), part.text, part.offset)
            for part in (slices(raw, ROMAN) or slices(raw, LETTER))
        ]
    result = []
    for section in sections:
        children = slices(section.text, ROMAN) or slices(section.text, LETTER)
        if children:
            result.extend(
                PartBlock(
                    f"{section.label}.{part.label.lower()}", part.text, section.offset + part.offset
                )
                for part in children
            )
        else:
            result.append(section)
    return result


def scored_suffix(raw: str) -> tuple[str, Decimal] | None:
    value = COPIED_FOOTER.sub("", raw).strip()
    matches = list(MARK_SUFFIX.finditer(value))
    if len(matches) != 1:
        return None
    matched = matches[0]
    if value[matched.end() :].strip(" .·\t\r\n"):
        return None
    text = clean(value[: matched.start()])
    marks = Decimal(matched["value"] or matched["leading"])
    if marks <= 0 or not any(char.isalpha() for char in text):
        return None
    return text, marks


def parse_items(block: NumberedBlock) -> dict[ItemKey, EssayItem]:
    children = parts(block.raw)
    top_level = scored_suffix(block.raw)
    if children and top_level is not None:
        text, marks = top_level
        item = EssayItem(block.number, "", block.page, text, block.raw, marks, "structured", 0.8)
        return {item.key: item}

    items = {}
    labels = [part.label for part in children]
    if len(set(labels)) != len(labels):
        return {}
    for part in children or [PartBlock("", block.raw, 0)]:
        marked = scored_suffix(part.text)
        if marked is None:
            continue
        text, marks = marked
        page = block.page + block.raw.count("\f", 0, part.offset)
        item = EssayItem(
            block.number,
            part.label,
            page,
            text,
            part.text.strip(),
            marks,
            "structured" if children else "essay",
            0.9,
        )
        if item.key in items:
            return {}
        items[item.key] = item
    return items


def paper_block(candidates: list[NumberedBlock]) -> NumberedBlock | None:
    if len(candidates) == 1:
        return candidates[0]
    with_parts = [candidate for candidate in candidates if parts(candidate.raw)]
    return with_parts[0] if len(with_parts) == 1 else None


def parse_points(block: NumberedBlock) -> dict[ItemKey, tuple[ScoredPoint, ...]]:
    result = {}
    duplicates = set()
    for part in parts(block.raw) or [PartBlock("", block.raw, 0)]:
        points = tuple(
            ScoredPoint(*marked)
            for match in POINT.finditer(part.text)
            if (marked := scored_suffix(match["text"])) is not None
        )
        key = block.number, part.label
        if key in result:
            duplicates.add(key)
        if points and len({point.text.casefold() for point in points}) == len(points):
            result[key] = points
    return {key: points for key, points in result.items() if key not in duplicates}
