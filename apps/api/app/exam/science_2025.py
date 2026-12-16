"""Render the local 2025 Science Part I transcription without changing its grading key."""

import re
from base64 import b64encode
from functools import lru_cache
from html import escape
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import BadZipFile, ZipFile

PAPER_PATH = "Science/2025/2025_paper.pdf"
WORD_PATH = Path(PAPER_PATH).with_name("2025_Science_Paper.docx")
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

    def __init__(self, source: ZipFile) -> None:
        self.source = source
        self.images = {
            rel.attrib["Id"]: "word/" + rel.attrib["Target"]
            for rel in ET.fromstring(source.read("word/_rels/document.xml.rels"))
            if rel.get("TargetMode") != "External"
            and re.fullmatch(r"media/image\d+\.png", rel.get("Target", ""))
        }

    def render(self, node: ET.Element) -> str:
        kind = node.tag.removeprefix(WORD)
        if kind == "t":
            return escape(node.text or "")
        if kind == "tab":
            return "\t"
        if kind == "br":
            return "" if node.get(WORD + "type") == "page" else "<br>"
        if kind == "drawing":
            image = node.find(".//{*}blip")
            if image is None or image.get(EMBED) not in self.images:
                raise ValueError("A question diagram is missing its embedded PNG.")
            png = self.source.read(self.images[image.attrib[EMBED]])
            if not png.startswith(b"\x89PNG\r\n\x1a\n"):
                raise ValueError("Invalid question diagram.")
            extent = node.find(".//{*}extent")
            width = max(1, int(extent.get("cx", "0")) // 9525) if extent is not None else 640
            data = b64encode(png).decode("ascii")
            return f'<img src="data:image/png;base64,{data}" width="{width}" alt="රූපසටහන">'
        if kind != "r" and kind not in LAYOUT:
            return ""
        content = "".join(self.render(child) for child in node)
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


@lru_cache(maxsize=1)
def read_questions(path: Path, modified_ns: int, size: int) -> dict[int, str]:
    with ZipFile(path) as source:
        body = ET.fromstring(source.read("word/document.xml")).find(WORD + "body")
        if body is None:
            raise ValueError("The Science transcription has no document body.")
        renderer = QuestionRenderer(source)
        return {
            number: "".join(renderer.render(block) for block in blocks)
            for number, blocks in part_one(body).items()
        }


def question_html(paper_path: str, number: int) -> str | None:
    if paper_path != PAPER_PATH:
        return None
    try:
        stat = WORD_PATH.stat()
        return read_questions(WORD_PATH.resolve(), stat.st_mtime_ns, stat.st_size).get(number)
    except (OSError, BadZipFile, ET.ParseError, KeyError, ValueError):
        return None
