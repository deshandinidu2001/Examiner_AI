"""Convert stored page text to NFC paragraph blocks. Keep equations and table lines."""

import re
from pathlib import Path
from unicodedata import normalize
from xml.etree.ElementTree import fromstring
from zipfile import ZipFile


def paragraphs(text: str) -> list[str]:
    lines = []
    for raw in normalize("NFC", text).splitlines():
        line = raw.replace("\u200c", "").strip()
        if (
            not line
            or re.fullmatch(r"[\d\s\-–]+", line)
            or "free distribution" in line.lower()
            or "e-thaksalawa" in line.lower()
        ):
            continue
        if len(line) < 4 and not any(c.isalpha() for c in line):
            continue
        if (
            lines
            and len(lines[-1]) < 360
            and not lines[-1].endswith((".", "?", "!", ":"))
            and len(line) > 30
            and "=" not in line
        ):
            lines[-1] += " " + line
        elif not lines or line != lines[-1]:
            lines.append(line)
    return [line[:4000] for line in lines if len(line) >= 5]


def word_blocks(path: Path) -> list[str]:
    with ZipFile(path) as doc:
        if doc.getinfo("word/document.xml").file_size > 20000000:
            raise ValueError("Document too large")
        root = fromstring(doc.read("word/document.xml"))
    return [
        "".join(t.text or "" for t in p.iter() if t.tag.endswith("}t"))
        for p in root.findall(".//{*}p")
    ]


def image_region(page):
    candidates = []
    for image in page.get_image_info():
        x, y, right, bottom = image["bbox"]
        w, h = page.rect.width, page.rect.height
        area = (right - x) * (bottom - y) / (w * h)
        if 0.045 < area < 0.65 and 0 <= x < right <= w and 0 <= y < bottom <= h:
            candidates.append(
                (
                    area,
                    dict(
                        left=int(x / w * 1000),
                        top=int(y / h * 1000),
                        right=int(right / w * 1000),
                        bottom=int(bottom / h * 1000),
                    ),
                )
            )
    return max(candidates, key=lambda item: item[0])[1] if candidates else None
