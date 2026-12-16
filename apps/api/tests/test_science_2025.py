from zipfile import ZipFile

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
    content = science_2025.question_html(science_2025.PAPER_PATH, 40)
    assert content and "40. ප්‍රශ්නය &lt;script&gt;" in content
    assert "<script>" not in content and "Part II" not in content
    assert "<table>" in content and "H<sub>2</sub>O" in content
    assert science_2025.question_html("History/2025/2025_paper.pdf", 1) is None
    assert science_2025.question_html(science_2025.PAPER_PATH, 41) is None

    docx.write_bytes(b"invalid docx")
    assert science_2025.question_html(science_2025.PAPER_PATH, 1) is None
