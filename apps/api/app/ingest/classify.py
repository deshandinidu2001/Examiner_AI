import re
from dataclasses import dataclass
from pathlib import Path
from typing import Literal
from unicodedata import name, normalize

import pymupdf

DocumentType = Literal["paper", "scheme", "textbook"]
Language = Literal["si", "en", "mixed"]

MIN_SCRIPT_LETTERS = 80
MIXED_SCRIPT_FRACTION = 0.15
YEAR = re.compile(r"(?<![0-9])(?:19|20)[0-9]{2}(?![0-9])")
PAPER_NUMBER = re.compile(
    r"(?:\bpaper(?![a-z])|පත්‍රය)[ \t]*(?:no\.?[ \t]*)?[:.]?[ \t]*"
    r"([1-5]|iii|ii|iv|v|i)(?!\w)"
)
ROMAN_NUMBERS = {"i": 1, "ii": 2, "iii": 3, "iv": 4, "v": 5}
EXAM_HEADING = re.compile(r"\b(?:exam(?:ination)?|question paper|marking scheme)\b|විභාග")
LEGACY_FONT = re.compile(r"^(?:fm|dl|4u|kaputa)")
TYPE_CUES: tuple[tuple[DocumentType, re.Pattern[str]], ...] = (
    ("scheme", re.compile(r"\b(?:marking scheme|mark scheme|answer keys?)\b|පිළිතුරු|ලකුණු දීමේ")),
    ("textbook", re.compile(r"\btext\s*books?\b|පෙළ\s*පො(?:ත|ත්)")),
    ("paper", re.compile(r"\b(?:question papers?|past papers?|examination paper)\b|ප්‍රශ්න පත්‍ර")),
)
NAME_CUES: tuple[tuple[DocumentType, re.Pattern[str]], ...] = (
    ("scheme", re.compile(r"\b(?:answers?|schemes?)\b")),
    ("paper", re.compile(r"\bpapers?\b")),
)


@dataclass(frozen=True, slots=True)
class PdfProbe:
    page_count: int | None = None
    kinds: frozenset[DocumentType] = frozenset()
    years: frozenset[int] = frozenset()
    paper_numbers: frozenset[int] = frozenset()
    language: Language | None = None
    issues: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class Classification:
    type: DocumentType | None
    year: int | None
    paper_number: int | None
    language: Language | None
    page_count: int | None
    issues: tuple[str, ...]


def normalized_label(value: str) -> str:
    return re.sub(r"[_–—-]+", " ", normalize("NFC", value).casefold())


def document_types(label: str, *, filename: bool = False) -> frozenset[DocumentType]:
    cues = TYPE_CUES + NAME_CUES if filename else TYPE_CUES
    found = {kind for kind, pattern in cues if pattern.search(label)}
    if "scheme" in found:
        found.discard("paper")
    return frozenset(found)


def label_years(label: str) -> frozenset[int]:
    return frozenset(int(year) for year in YEAR.findall(label))


def paper_numbers(label: str) -> frozenset[int]:
    return frozenset(
        int(number) if number.isascii() and number.isdigit() else ROMAN_NUMBERS[number]
        for number in PAPER_NUMBER.findall(label)
    )


def dominant_script(sinhala: int, latin: int) -> Language | None:
    total = sinhala + latin
    if total < MIN_SCRIPT_LETTERS:
        return None
    if (
        min(sinhala, latin) >= MIN_SCRIPT_LETTERS
        and min(sinhala, latin) / total >= MIXED_SCRIPT_FRACTION
    ):
        return "mixed"
    return "si" if sinhala > latin else "en"


def probe_pdf(path: Path) -> PdfProbe:
    if path.suffix.casefold() != ".pdf":
        return PdfProbe(issues=("unsupported_format",))
    try:
        with pymupdf.open(path) as pdf:
            if not pdf.is_pdf or not pdf.page_count:
                return PdfProbe(issues=("unreadable_pdf",))
            if pdf.needs_pass:
                return PdfProbe(issues=("encrypted_pdf",))
            return inspect_pages(pdf)
    except (OSError, RuntimeError, ValueError):
        return PdfProbe(issues=("unreadable_pdf",))


def inspect_pages(pdf: pymupdf.Document) -> PdfProbe:
    indexes = {*range(min(3, pdf.page_count)), pdf.page_count // 2}
    headings: list[str] = []
    sinhala = latin = 0
    legacy_fonts = False
    flags = pymupdf.TEXTFLAGS_DICT & ~pymupdf.TEXT_PRESERVE_IMAGES
    for index in sorted(indexes):
        page = pdf[index].get_text("dict", flags=flags)
        lines = []
        for block in page["blocks"]:
            for line in block.get("lines", ()):
                fragments = []
                for span in line["spans"]:
                    value = normalize("NFC", span["text"])
                    sinhala += sum(
                        "\u0d80" <= char <= "\u0dff" and char.isalpha() for char in value
                    )
                    legacy = LEGACY_FONT.match(span["font"].casefold().rsplit("+", 1)[-1])
                    if legacy and value.strip():
                        legacy_fonts = True
                    else:
                        latin += sum(
                            char.isalpha()
                            and (char.isascii() or name(char, "").startswith("LATIN "))
                            for char in value
                        )
                        fragments.append(value)
                if heading := normalized_label("".join(fragments)).strip():
                    lines.append(heading)
        headings.extend(lines[:12])

    heading_text = "\n".join(headings)
    language = dominant_script(sinhala, latin)
    issues = []
    if legacy_fonts:
        issues.append("legacy_fonts")
    if language is None:
        issues.append("insufficient_text")
    return PdfProbe(
        page_count=pdf.page_count,
        kinds=document_types(heading_text),
        years=frozenset(
            year
            for heading in headings
            if EXAM_HEADING.search(heading)
            for year in label_years(heading)
        ),
        paper_numbers=paper_numbers(heading_text),
        language=language,
        issues=tuple(issues),
    )


def classify(path: Path, relative_parts: tuple[str, ...]) -> Classification:
    probe = probe_pdf(path)
    issues = list(probe.issues)
    filename = normalized_label(path.stem)
    folders = normalized_label(" / ".join(relative_parts[1:-1]))
    named_types = document_types(filename, filename=True) or document_types(folders, filename=True)
    kinds = named_types or probe.kinds
    kind = next(iter(kinds)) if len(kinds) == 1 else None
    if kind is None:
        issues.append("unknown_type")
    elif named_types and probe.kinds and kind not in probe.kinds:
        issues.append("type_conflict")

    folder_years = label_years(folders)
    years = label_years(filename) or folder_years or probe.years
    year = next(iter(years)) if len(years) == 1 else None
    folder_numbers = paper_numbers(folders)
    numbers = paper_numbers(filename) or folder_numbers or probe.paper_numbers
    number = next(iter(numbers)) if len(numbers) == 1 else None
    if kind in ("paper", "scheme"):
        issues.extend(exam_issues(year, years, folder_years, probe.years, "year"))
        issues.extend(
            exam_issues(number, numbers, folder_numbers, probe.paper_numbers, "paper_number")
        )
    elif kind == "textbook":
        year = number = None

    medium = language_hint(f"{folders} {filename}")
    language = medium or probe.language
    if language is None:
        issues.append("unknown_language")
    if (
        medium
        and probe.language
        and probe.language != medium
        and "legacy_fonts" not in probe.issues
    ):
        issues.append("language_conflict")

    return Classification(kind, year, number, language, probe.page_count, tuple(issues))


def language_hint(label: str) -> Language | None:
    sinhala = "sinhala medium" in label or "සිංහල මාධ්‍ය" in label
    english = "english medium" in label or "ඉංග්‍රීසි මාධ්‍ය" in label
    if sinhala and english:
        return "mixed"
    if sinhala:
        return "si"
    return "en" if english else None


def exam_issues(
    value: int | None,
    candidates: frozenset[int],
    folders: frozenset[int],
    content: frozenset[int],
    field: str,
) -> list[str]:
    if value is None:
        return [f"multiple_{field}s" if candidates else f"unknown_{field}"]
    if any(labels and value not in labels for labels in (folders, content)):
        return [f"{field}_conflict"]
    return []
