"""Render the local 2025 Science Part I transcription without changing its grading key."""

import re
from base64 import b64encode
from functools import lru_cache
from hashlib import sha256
from html import escape
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import BadZipFile, ZipFile

import pymupdf

from app.schemas.exam import PaperRegion

PAPER_PATH = "Science/2025/2025_paper.pdf"
WORD_PATH = Path(PAPER_PATH).with_name("2025_Science_Paper.docx")
PAPER_SHA = "ea08567dddef4b903fad62f6d43ac68d006f02db97f5210459b2c5b6b5ed610c"
# Page number and bounds in thousandths of the page, checked against the source scan.
FIGURES = {
    11: (2, (681, 87, 895, 217)),
    14: (2, (749, 389, 895, 483)),
    18: (2, (739, 774, 894, 834)),
    22: (3, (685, 146, 862, 226)),
    29: (3, (699, 855, 855, 933)),
    36: (4, (86, 555, 900, 636)),
}
WORD = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
EMBED = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}embed"
QUESTION_NUMBER = re.compile(r"^(\d{1,2})\.\s")
CHOICE_NUMBER = re.compile(r"^\(([1-4])\)")
LAYOUT = {"p": "p", "tr": "tr", "tc": "td", "tbl": "table"}
FORMATTING = {"superscript": "sup", "subscript": "sub"}


def paragraphs(block: ET.Element) -> list[str]:
    items = (block,) if block.tag == WORD + "p" else block.iter(WORD + "p")
    return ["".join(t.text or "" for t in p.iter(WORD + "t")).strip() for p in items]


def part_one(body: ET.Element) -> dict[int, list[ET.Element]]:
    groups: dict[int, list[ET.Element]] = {}
    current = 0
    for block in body:
        first = next((line for line in paragraphs(block) if line), "")
        if re.match(r"^OL/\d+\(\d+\)/34/S-II\b", first) or (current == 40 and first == "* * *"):
            break
        if first.startswith("OL/"):
            continue
        match = QUESTION_NUMBER.match(first)
        if match:
            number = int(match[1])
            if number != current + 1:
                raise ValueError("Part I question numbers are out of sequence.")
            current = number
            groups[number] = []
        if current:
            groups[current].append(block)
    if list(groups) != list(range(1, 41)):
        raise ValueError("The Science transcription must have 40 Part I questions.")
    for blocks in groups.values():
        choices = [m[1] for b in blocks for s in paragraphs(b) if (m := CHOICE_NUMBER.match(s))]
        if choices != list("1234"):
            raise ValueError("A Science question does not have four ordered choices.")
    return groups


class QuestionRenderer:
    """Emit only known HTML tags, escaped text, and embedded PNG images."""

    def __init__(self, source: ZipFile, replacements: dict[str, str] | None = None) -> None:
        self.source = source
        self.replacements = replacements or {}
        self.images = {
            rel.attrib["Id"]: "word/" + rel.attrib["Target"]
            for rel in ET.fromstring(source.read("word/_rels/document.xml.rels"))
            if rel.get("TargetMode") != "External"
            and re.fullmatch(r"media/image\d+\.png", rel.get("Target", ""))
        }

    def render(self, node: ET.Element, figure: str | None = None) -> str:
        kind = node.tag.removeprefix(WORD)
        if kind == "t":
            return escape(node.text or "")
        if kind == "tab":
            return "\t"
        if kind == "br":
            return "" if node.get(WORD + "type") == "page" else "<br>"
        if kind == "drawing":
            if figure is not None:
                return figure
            image = node.find(".//{*}blip")
            if image is None or image.get(EMBED) not in self.images:
                raise ValueError("A question diagram is missing its embedded PNG.")
            path = self.images[image.attrib[EMBED]]
            if path in self.replacements:
                return self.replacements[path]
            png = self.source.read(path)
            if not png.startswith(b"\x89PNG\r\n\x1a\n"):
                raise ValueError("Invalid question diagram.")
            extent = node.find(".//{*}extent")
            width = max(1, int(extent.get("cx", "0")) // 9525) if extent is not None else 640
            data = b64encode(png).decode("ascii")
            return f'<img src="data:image/png;base64,{data}" width="{width}" alt="රූපසටහන">'
        if kind != "r" and kind not in LAYOUT:
            return ""
        content = "".join(self.render(child, figure) for child in node)
        if kind == "r":
            vertical = node.find(f"{WORD}rPr/{WORD}vertAlign")
            if vertical is not None and (tag := FORMATTING.get(vertical.get(WORD + "val", ""))):
                content = f"<{tag}>{content}</{tag}>"
            for property_name, tag in (("b", "strong"), ("i", "em")):
                prop = node.find(f"{WORD}rPr/{WORD}{property_name}")
                if prop is not None and prop.get(WORD + "val") not in ("0", "false", "off"):
                    content = f"<{tag}>{content}</{tag}>"
            return content
        attrs = ""
        if kind == "tc":
            span = node.find(f"{WORD}tcPr/{WORD}gridSpan")
            if span is not None:
                attrs = f' colspan="{int(span.attrib[WORD + "val"])}"'
        if kind == "tbl":
            borders = node.findall(f"{WORD}tblPr/{WORD}tblBorders/*")
            if node.find(f"./{WORD}tr/{WORD}tc/{WORD}p/{WORD}r/{WORD}drawing") is not None:
                attrs = ' class="question-with-figure"'
            elif any(edge.get(WORD + "val") not in (None, "nil", "none") for edge in borders):
                attrs = ' class="question-grid"'
            content = "<tbody>" + content + "</tbody>"
        tag = LAYOUT[kind]
        return f"<{tag}{attrs}>{content}</{tag}>"


def source_figures(
    path: Path, regions: dict[int, tuple[int, tuple[int, int, int, int]]] | None = None,
) -> dict[int, str]:
    data = path.read_bytes()
    if sha256(data).hexdigest() != PAPER_SHA:
        return {}
    figures = {}
    with pymupdf.open(stream=data, filetype="pdf") as pdf:
        for number, (page_number, bounds) in (FIGURES if regions is None else regions).items():
            page = pdf[page_number - 1]
            left, top, right, bottom = (point / 1000 for point in bounds)
            clip = pymupdf.Rect(
                left * page.rect.width, top * page.rect.height,
                right * page.rect.width, bottom * page.rect.height,
            )
            pixels = page.get_pixmap(matrix=pymupdf.Matrix(2, 2), clip=clip)
            encoded = b64encode(pixels.tobytes("png")).decode("ascii")
            width = max(155, round(clip.width * 1.5))
            figures[number] = (
                f'<img src="data:image/png;base64,{encoded}" width="{width}" alt="රූපසටහන">'
            )
    return figures


def corrected_question_region(checksum: str, number: int) -> list[PaperRegion] | None:
    if checksum == PAPER_SHA and number == 29:
        return [PaperRegion(left=31, top=835, right=951, bottom=934)]
    return None


@lru_cache(maxsize=1)
def read_questions(
    path: Path, modified_ns: int, size: int, pdf_version: tuple[Path, int, int] | None = None,
) -> dict[int, str]:
    figures = source_figures(pdf_version[0]) if pdf_version else {}
    with ZipFile(path) as source:
        body = ET.fromstring(source.read("word/document.xml")).find(WORD + "body")
        if body is None:
            raise ValueError("The Science transcription has no document body.")
        renderer = QuestionRenderer(source)
        return {
            number: "".join(renderer.render(block, figures.get(number)) for block in blocks)
            for number, blocks in part_one(body).items()
            # The supplied Word image for question 29 is from a different question.
            if number != 29 or number in figures
        }


def question_html(paper_path: str, number: int) -> str | None:
    if paper_path != PAPER_PATH:
        return None
    try:
        stat = WORD_PATH.stat()
        pdf_path = Path(PAPER_PATH).resolve()
        pdf_stat = pdf_path.stat() if pdf_path.is_file() else None
        version = (pdf_path, pdf_stat.st_mtime_ns, pdf_stat.st_size) if pdf_stat else None
        questions = read_questions(WORD_PATH.resolve(), stat.st_mtime_ns, stat.st_size, version)
        return questions.get(number)
    except (OSError, BadZipFile, ET.ParseError, KeyError, ValueError):
        return None
