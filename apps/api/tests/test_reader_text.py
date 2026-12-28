import pymupdf

from app.ingest.reader_text import ocr_blocks, page_text


def test_keeps_sinhala_joiners_numbered_headings_and_formula_lines():
    source = "2.1 සංඛ්‍යා\nශ්‍රී ලංකාව\n\n• 3 + 5 = 8\n\n200\n350\n\n3.5 cm"
    result = ocr_blocks(source)
    assert [(row.kind, row.text) for row in result] == [
        ("heading", "2.1 සංඛ්‍යා"),
        ("paragraph", "ශ්‍රී ලංකාව"),
        ("list_item", "• 3 + 5 = 8"),
        ("paragraph", "200\n350"),
        ("paragraph", "3.5 cm"),
    ]


def test_extracts_native_headings_and_uses_indexed_ocr_for_legacy_pages():
    with pymupdf.open() as pdf:
        page = pdf.new_page()
        page.insert_text((40, 70), "Worked example", fontsize=15, fontname="hebo")
        page.insert_text((40, 104), "Add the two numbers.", fontsize=10)
        page.insert_text((40, 122), "1. Write the first number.", fontsize=10)
        native = page_text(page, "", "embedded")
        assert [row.kind for row in native] == ["heading", "paragraph", "list_item"]
        assert native[0].bounds.y0 < native[2].bounds.y0
        assert page_text(page, "පළමු උදාහරණය", "ocr")[0].text == "පළමු උදාහරණය"
