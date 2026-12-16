from hashlib import sha256
from zipfile import ZipFile

import pymupdf

from app.exam import science_2025


def test_science_word_questions_preserve_sinhala_and_markup(tmp_path, monkeypatch):
    word = science_2025.WORD.strip("{}")
    paragraphs = []
    for n in range(1, 41):
        paragraphs.append(
            f"<w:p><w:r><w:t>{n}. ප්‍රශ්නය &lt;script&gt;</w:t></w:r></w:p>"
            "<w:tbl><w:tr><w:tc><w:p><w:r><w:t>(1) H</w:t></w:r>"
            '<w:r><w:rPr><w:vertAlign w:val="subscript"/></w:rPr><w:t>2</w:t></w:r>'
            "<w:r><w:t>O</w:t></w:r></w:p></w:tc></w:tr></w:tbl>"
        )
        paragraphs.extend(f"<w:p><w:r><w:t>({i}) පිළිතුර</w:t></w:r></w:p>" for i in (2, 3, 4))
    paragraphs.append("<w:p><w:r><w:t>* * *</w:t></w:r></w:p>")
    paragraphs.append("<w:p><w:r><w:t>1. Part II</w:t></w:r></w:p>")
    docx = tmp_path / "test.docx"
    with ZipFile(docx, "w") as archive:
        archive.writestr("word/_rels/document.xml.rels", "<Relationships/>")
        archive.writestr(
            "word/document.xml",
            f'<w:document xmlns:w="{word}"><w:body>{"".join(paragraphs)}</w:body></w:document>',
        )
    monkeypatch.setattr(science_2025, "WORD_PATH", docx)
    monkeypatch.setattr(science_2025, "PAPER_PATH", str(tmp_path / "missing-paper.pdf"))
    content = science_2025.question_html(science_2025.PAPER_PATH, 40)
    assert content and "40. ප්‍රශ්නය &lt;script&gt;" in content
    assert "<script>" not in content and "Part II" not in content
    assert "<table>" in content and "H<sub>2</sub>O" in content
    assert science_2025.question_html("History/2025/2025_paper.pdf", 1) is None
    assert science_2025.question_html(science_2025.PAPER_PATH, 41) is None
    assert science_2025.question_html(science_2025.PAPER_PATH, 29) is None

    docx.write_bytes(b"invalid docx")
    assert science_2025.question_html(science_2025.PAPER_PATH, 1) is None


def test_figure_uses_verified_pdf_region(tmp_path, monkeypatch):
    path = tmp_path / "paper.pdf"
    with pymupdf.open() as pdf:
        page = pdf.new_page(width=200, height=200)
        page.draw_rect(pymupdf.Rect(100, 100, 140, 140), fill=(0, 0, 0))
        pdf.save(path)
    monkeypatch.setattr(science_2025, "FIGURES", {29: (1, (400, 400, 800, 800))})
    monkeypatch.setattr(science_2025, "PAPER_SHA", sha256(path.read_bytes()).hexdigest())
    figure = science_2025.source_figures(path)[29]
    assert figure.startswith('<img src="data:image/png;base64,')
    monkeypatch.setattr(science_2025, "PAPER_SHA", "different-edition")
    assert science_2025.source_figures(path) == {}
