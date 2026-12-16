"""Read the numbered Part II questions from the local 2025 Science Word paper."""

import re
from functools import lru_cache
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import BadZipFile, ZipFile

from pydantic import BaseModel

from app.exam.science_2025 import (
    PAPER_PATH,
    QUESTION_NUMBER,
    WORD,
    WORD_PATH,
    QuestionRenderer,
    paragraphs,
    source_figures,
)

WORD_FORMATTING = re.compile(r"</?[iu]>")
PART = re.compile(r"^\(([A-D]|[ivx]+|[a-h])\)\s*")
PART_TWO = re.compile(r"^OL/2025\(2026\)/34/S-II\b")
FIGURE_CORRECTIONS = {
    11: (6, (569, 715, 892, 948)),
    17: (9, (209, 538, 739, 616)),
}


class EssayQuestion(BaseModel):
    number: int
    labels: list[str]
    html: str


def numbered_parts(number: int, lines: list[str]) -> list[str]:
    labels: list[str] = []
    section = roman = ""
    for line in lines:
        tail = QUESTION_NUMBER.sub("", WORD_FORMATTING.sub("", line)).lstrip()
        while match := PART.match(tail):
            marker = match[1]
            tail = tail[match.end():]
            if marker.isupper():
                section, roman, letter = marker, "", ""
            elif re.fullmatch("[ivx]+", marker):
                roman, letter = marker, ""
            else:
                letter = marker
            label = " ".join([f"{number}.", *(f"({p})" for p in (section, roman, letter) if p)])
            if label not in labels:
                labels.append(label)
    return [
        label for label in labels
        if not any(other.startswith(label + " ") for other in labels)
    ] or [f"{number}."]


def essay_groups(body: ET.Element) -> dict[int, list[ET.Element]]:
    groups: dict[int, list[ET.Element]] = {}
    in_essay = False
    current = 0
    for block in body:
        first = next((line for line in paragraphs(block) if line), "")
        if PART_TWO.match(first):
            in_essay = True
            continue
        if not in_essay or first.startswith(("<u>B කොටස", "●")):
            continue
        if first == "* * *":
            break
        match = QUESTION_NUMBER.match(first)
        if match:
            number = int(match[1])
            if number != current + 1:
                raise ValueError("Part II question numbers are out of sequence.")
            current = number
            groups[number] = []
        if current and not re.fullmatch(r"[* ]+", first):
            groups[current].append(block)
    if list(groups) != list(range(1, 10)):
        raise ValueError("Expected nine Science Part II questions.")
    return groups


@lru_cache(maxsize=1)
def read_essay(
    path: Path, modified_ns: int, pdf_version: tuple[Path, int] | None,
) -> list[EssayQuestion]:
    figures = source_figures(pdf_version[0], FIGURE_CORRECTIONS) if pdf_version else {}
    with ZipFile(path) as source:
        body = ET.fromstring(source.read("word/document.xml")).find(WORD + "body")
        if body is None:
            raise ValueError("Missing Word document body.")
        renderer = QuestionRenderer(
            source, {f"word/media/image{n}.png": html for n, html in figures.items()}
        )
        questions = []
        for number, blocks in essay_groups(body).items():
            html = "".join(renderer.render(block) for block in blocks)
            for tag in ("i", "/i", "u", "/u"):
                html = html.replace(f"&lt;{tag}&gt;", f"<{tag}>")
            lines = [line for block in blocks for line in paragraphs(block)]
            questions.append(EssayQuestion(number=number, labels=numbered_parts(number, lines),
                                           html=html))
        return questions


def essay_questions() -> list[EssayQuestion]:
    try:
        stat = WORD_PATH.stat()
        paper = Path(PAPER_PATH).resolve()
        version = (paper, paper.stat().st_mtime_ns) if paper.is_file() else None
        return read_essay(WORD_PATH.resolve(), stat.st_mtime_ns, version)
    except (OSError, BadZipFile, ET.ParseError, KeyError, ValueError):
        return []
