from io import BytesIO

import pymupdf
from PIL import Image

from app.ingest.reader_assets import page_assets, page_region
from app.schemas.learning import LessonContent, ReaderAsset, ReaderText
from app.services.reader_fidelity import SINHALA_GRADE_TEN, reader_fidelity


def test_extracts_multiple_raster_figures_without_using_scan_as_a_figure():
    image = BytesIO()
    Image.new("RGB", (20, 20), "blue").save(image, format="PNG")
    with pymupdf.open() as pdf:
        page = pdf.new_page(width=400, height=400)
        for bounds in [page.rect, (30, 50, 120, 140), (220, 270, 340, 380)]:
            page.insert_image(bounds, stream=image.getvalue())
        first, second = page_assets(page, native_text=False)
        assert first.kind == second.kind == "figure"
        assert page_region(page, first.bounds).top == 125
        assert page_region(page, second.bounds).right == 850


def test_ruled_tables_keep_selectable_cells_or_crop_for_legacy_text():
    with pymupdf.open() as pdf:
        page = pdf.new_page()
        for x in (40, 100, 160):
            page.draw_line((x, 60), (x, 120))
        for y in (60, 90, 120):
            page.draw_line((40, y), (160, y))
        for x, y, word in [
            (47, 78, "Item"),
            (107, 78, "Total"),
            (47, 108, "Books"),
            (107, 108, "8"),
        ]:
            page.insert_text((x, y), word)
        (table,) = page_assets(page, native_text=True)
        assert table.kind == "table"
        assert table.rows == [["Item", "Total"], ["Books", "8"]]
        (legacy,) = page_assets(page, native_text=False)
        assert legacy.kind == "table" and legacy.rows is None


def test_reader_repairs_apply_only_to_the_verified_edition():
    content = LessonContent.model_validate(
        {
            "sections": [{"title": "Synthetic", "paragraphs": ["Synthetic lesson text."]}],
            "references": [{"pdf_page": 17, "label": "Synthetic page"}],
            "reader": [{"page": 17, "items": [{"kind": "paragraph", "text": "ස්වර 188 ඇත."}]}],
        }
    )
    assert reader_fidelity(content, "a" * 64) == content
    (page,) = reader_fidelity(content, SINHALA_GRADE_TEN).reader
    assert page.title == "සිංහල අක්ෂර මාලාව සහ ස්වර"
    text, arrows, table = page.items
    assert isinstance(text, ReaderText) and text.text == "ස්වර 18 ඇත."
    assert isinstance(arrows, ReaderAsset) and arrows.kind == "figure"
    assert isinstance(table, ReaderAsset) and table.kind == "table"
