"""Preserve selectable textbook text and identify headings and list entries."""

import re
from dataclasses import dataclass
from statistics import median
from typing import Literal
from unicodedata import normalize

import pymupdf

from app.ingest.page_text import TEXT_FLAGS

TextKind = Literal["heading", "paragraph", "list_item"]
SECTION_NUMBER = re.compile(r"^\d{1,2}(?:\.\d{1,2})+[.\s]+(?P<title>\D.*)$")
MEASUREMENT = re.compile(r"(?:mm|cm|km|m|mg|kg|g|ml|l|ms|s|hz|mol|v|a|w|j|n|pa)[²³]?", re.I)
LIST_MARKER = re.compile(r"^(?:[•▪●◦✓]|[-–]\s|\(?\d{1,3}[.)]\s|\([a-zivx]{1,5}\)\s)", re.I)


@dataclass(frozen=True, slots=True)
class TextBlock:
    kind: TextKind
    text: str
    bounds: pymupdf.Rect | None = None


def textbook_line(raw: str) -> str:
    return normalize("NFC", " ".join(raw.split()).replace("\x00", ""))


def is_heading(text: str, emphasized: bool = False) -> bool:
    section = SECTION_NUMBER.match(text)
    if section and MEASUREMENT.fullmatch(section["title"].strip(". ")):
        return False
    return 3 <= len(text) <= 135 and (
        section is not None
        or (emphasized and len(text.split()) <= 16 and not text.endswith((".", ",", ";")))
    )


def embedded_blocks(page: pymupdf.Page) -> list[TextBlock]:
    lines = [
        [
            (line["spans"], pymupdf.Rect(line["bbox"]))
            for line in block.get("lines", ())
            if any(span["text"].strip() for span in line["spans"])
        ]
        for block in page.get_text("dict", flags=TEXT_FLAGS, sort=True)["blocks"]
    ]
    sizes = [
        span["size"]
        for block in lines
        for spans, _ in block
        for span in spans
        if span["text"].strip()
    ]
    if not sizes:
        return []
    base_size = median(sizes)
    output: list[TextBlock] = []
    for block in lines:
        prose: list[str] = []
        region = pymupdf.Rect()
        for spans, bounds in block:
            text = textbook_line("".join(span["text"] for span in spans))
            if not text:
                continue
            if text.isdecimal() and (
                bounds.y1 < page.rect.height * 0.08 or bounds.y0 > page.rect.height * 0.92
            ):
                continue
            emphasized = all(
                span["size"] > base_size * 1.12 or span["flags"] & pymupdf.TEXT_FONT_BOLD
                for span in spans
                if span["text"].strip()
            )
            kind = classify_line(text, emphasized)
            if kind == "paragraph":
                prose.append(text)
                region |= bounds
                continue
            if prose:
                output.append(TextBlock("paragraph", "\n".join(prose), region))
                prose = []
                region = pymupdf.Rect()
            output.append(TextBlock(kind, text, bounds))
        if prose:
            output.append(TextBlock("paragraph", "\n".join(prose), region))
    return output


def classify_line(text: str, emphasized: bool = False) -> TextKind:
    if is_heading(text, emphasized):
        return "heading"
    if LIST_MARKER.match(text):
        return "list_item"
    return "paragraph"


def ocr_blocks(text: str) -> list[TextBlock]:
    output: list[TextBlock] = []
    for group in re.split(r"\n\s*\n", text):
        prose: list[str] = []
        for raw in group.splitlines():
            line = textbook_line(raw)
            if not line:
                continue
            kind = classify_line(line)
            if kind == "paragraph":
                prose.append(line)
                continue
            if prose:
                output.append(TextBlock("paragraph", "\n".join(prose)))
                prose = []
            output.append(TextBlock(kind, line))
        if prose:
            output.append(TextBlock("paragraph", "\n".join(prose)))
    return output


def page_text(page: pymupdf.Page, extracted: str, method: str) -> list[TextBlock]:
    if method == "embedded":
        return embedded_blocks(page) or ocr_blocks(extracted)
    return ocr_blocks(extracted)
