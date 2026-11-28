from dataclasses import dataclass
from typing import Literal
from unicodedata import category, name, normalize

import pymupdf

from app.ingest.classify import LEGACY_FONT, Language
from app.ingest.ocr import OcrText

QUALITY_THRESHOLD = 0.55
EMBEDDED_THRESHOLD = 0.62
TEXT_FLAGS = (
    pymupdf.TEXTFLAGS_DICT
    & ~pymupdf.TEXT_PRESERVE_IMAGES
    & ~pymupdf.TEXT_USE_CID_FOR_UNKNOWN_UNICODE
)


@dataclass(frozen=True, slots=True)
class PageText:
    text: str
    method: Literal["embedded", "ocr"]
    language: Language | None
    quality_score: float


def score_text(text: str, method: Literal["embedded", "ocr"], confidence: float = 1.0) -> PageText:
    text = normalize("NFC", text.replace("\r\n", "\n").replace("\r", "\n")).strip()
    sinhala = latin = valid = visible = garbage = 0
    for char in text:
        if char.isspace() or char in ("\u200c", "\u200d"):
            continue
        visible += 1
        if char == "\ufffd" or category(char) in ("Co", "Cc"):
            garbage += 1
        elif "\u0d80" <= char <= "\u0dff":
            valid += 1
            sinhala += char.isalpha()
        elif char.isalpha() and (char.isascii() or name(char, "").startswith("LATIN ")):
            valid += 1
            latin += 1
        elif char.isdecimal():
            valid += 1

    letters = sinhala + latin
    if letters < 12:
        language = None
    elif min(sinhala, latin) >= 12 and min(sinhala, latin) / letters >= 0.15:
        language = "mixed"
    else:
        language = "si" if sinhala > latin else "en"
    quality = (
        (valid / visible) * (1 - garbage / visible) * min(valid / 40, 1) * confidence
        if visible
        else 0.0
    )
    return PageText(text.replace("\x00", ""), method, language, round(quality, 4))


def embedded_text(page: pymupdf.Page) -> PageText | None:
    lines = []
    for block in page.get_text("dict", flags=TEXT_FLAGS, sort=True)["blocks"]:
        for line in block.get("lines", ()):
            spans = line["spans"]
            for span in spans:
                font = span["font"].casefold().rsplit("+", 1)[-1]
                if LEGACY_FONT.match(font) and any(
                    char.isascii() and char.isalpha() for char in span["text"]
                ):
                    return None
            lines.append("".join(span["text"] for span in spans))
    result = score_text("\n".join(lines), "embedded")
    if result.quality_score < EMBEDDED_THRESHOLD or "\ufffd" in result.text:
        return None
    if len(result.text) < 180 and any(
        pymupdf.Rect(image["bbox"]).get_area() >= 0.5 * page.rect.get_area()
        for image in page.get_image_info()
    ):
        return None
    return result


def ocr_page(result: OcrText) -> PageText:
    return score_text(result.text, "ocr", result.confidence)
