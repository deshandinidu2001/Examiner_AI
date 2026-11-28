import json
from collections import deque
from pathlib import Path
from unittest.mock import MagicMock

import pymupdf
import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, select

from app.ingest.extract import extract, page_ranges, recognize_page
from app.ingest.inventory import inventory
from app.ingest.ocr import OcrError, OcrText, tsv_text
from app.ingest.page_text import embedded_text, score_text
from app.models import Document, DocumentPage

SYNTHETIC_EN = "Original practice exercise about comparing objects and counting a small sample."
SYNTHETIC_SI = "ශ්\u200dරී ලංකාවේ ජල සම්පත් ගැන විස්තරයක්"


def make_synthetic_pdf(path: Path) -> None:
    path.parent.mkdir(parents=True)
    with pymupdf.open() as pdf:
        first = pdf.new_page()
        first.insert_text((50, 75), SYNTHETIC_EN)
        image = first.get_pixmap().tobytes("png")
        for _ in range(2):
            scanned = pdf.new_page()
            scanned.insert_image(scanned.rect, stream=image)
        pdf.save(path)


class FakeOcr:
    profile = "synthetic OCR v1"

    def __init__(
        self, *responses: OcrText | OcrError, adaptive_result: OcrText | OcrError | None = None
    ) -> None:
        self.responses = deque(responses)
        self.adaptive_result = adaptive_result if adaptive_result is not None else OcrText("", 0)
        self.calls = 0
        self.adaptive_calls = 0

    def recognize(self, image: bytes, *, adaptive: bool = False) -> OcrText:
        assert image.startswith(b"P5")
        if adaptive:
            self.adaptive_calls += 1
            response = self.adaptive_result
        else:
            self.calls += 1
            response = self.responses.popleft()
        if isinstance(response, OcrError):
            raise response
        return response


def test_synthetic_pdf_uses_embedded_text_and_recognizes_scanned_pages(tmp_path: Path) -> None:
    path = tmp_path / "History/2025/2025_paper.pdf"
    make_synthetic_pdf(path)
    with pymupdf.open(path) as pdf:
        first = embedded_text(pdf[0])
        assert first is not None
        assert (first.text, first.method, first.language) == (SYNTHETIC_EN, "embedded", "en")
        assert first.quality_score > 0.8
        assert embedded_text(pdf[1]) is None


@pytest.mark.parametrize(
    ("font", "text"),
    [
        ("ABCDEF+FMAbhaya", SYNTHETIC_EN),
        ("Helvetica", SYNTHETIC_EN + "\ufffd"),
        ("Helvetica", "\ufffd" * 12 + "@#*" * 20),
    ],
)
def test_legacy_fonts_and_garbled_text_require_ocr(font: str, text: str) -> None:
    page = MagicMock(spec=pymupdf.Page)
    page.get_text.return_value = {
        "blocks": [{"lines": [{"spans": [{"text": text, "font": font}]}]}]
    }

    assert embedded_text(page) is None


def test_quality_normalizes_nfc_and_preserves_sinhala_joiner() -> None:
    text = (SYNTHETIC_SI + "\r\ncafe\u0301 and water resources in a synthetic example") * 2
    output = score_text(text, "ocr", 0.9)
    assert "café" in output.text and "\r" not in output.text
    assert "ශ්\u200dරී" in output.text
    assert output.language == "mixed"
    assert 0.6 < output.quality_score <= 0.9
    assert score_text("", "ocr").quality_score == 0.0


def test_tesseract_tsv_preserves_line_boundaries_and_weights_confidence() -> None:
    sample = "\n".join(
        [
            "level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext",
            "4\t1\t1\t1\t1\t0\t0\t0\t20\t10\t-1\t",
            "5\t1\t1\t1\t1\t1\t0\t0\t20\t10\t80\tජලය",
            "5\t1\t1\t1\t1\t2\t20\t0\t20\t10\t100\twater",
            "5\t1\t1\t1\t2\t1\t0\t10\t20\t10\t70\ttext",
        ]
    )
    output = tsv_text(sample)
    assert output.text == "ජලය water\ntext"
    assert output.confidence == pytest.approx((80 * len("ජලය") + 100 * 5 + 70 * 4) / 1200)
    with pytest.raises(OcrError, match="confidence"):
        tsv_text(sample.replace("\t80\t", "\t900\t"))


def test_quality_report_page_ranges_are_one_based() -> None:
    assert page_ranges((1, 2, 3, 5, 7, 8, 10)) == "1–3, 5, 7–8, 10"
    assert page_ranges(()) == "—"


def test_weak_ocr_retries_with_adaptive_thresholding() -> None:
    alternate = OcrText(SYNTHETIC_SI, 0.95)
    ocr = FakeOcr(OcrText("", 0), adaptive_result=alternate)

    assert recognize_page(ocr, b"P5 test").text == SYNTHETIC_SI
    assert (ocr.calls, ocr.adaptive_calls) == (1, 1)


def test_sufficient_ocr_keeps_the_initial_pass() -> None:
    ocr = FakeOcr(OcrText(SYNTHETIC_EN, 0.95))

    assert recognize_page(ocr, b"P5 test").text == SYNTHETIC_EN
    assert (ocr.calls, ocr.adaptive_calls) == (1, 0)


@pytest.mark.integration
def test_extraction_retries_missing_pages_and_exports_private_text(
    tmp_path: Path, postgres_engine: Engine, migration_config: Config
) -> None:
    with postgres_engine.connect() as connection:
        migration_config.attributes["connection"] = connection
        command.upgrade(migration_config, "head")

    path = tmp_path / "History/2025/2025_paper.pdf"
    make_synthetic_pdf(path)
    original = path.read_bytes()
    inventory(tmp_path, postgres_engine)
    first_ocr = FakeOcr(OcrText(SYNTHETIC_SI, 0.95), OcrError("Synthetic timeout."))
    first_run = extract(tmp_path, postgres_engine, first_ocr, workers=1)[0]
    assert first_run.failed_pages == (3,)
    assert (first_run.embedded, first_run.ocr, first_ocr.calls) == (1, 1, 2)
    assert not (tmp_path / "data/extracted").exists()
    with postgres_engine.connect() as connection:
        assert connection.scalars(
            select(DocumentPage.page_number).order_by(DocumentPage.page_number)
        ).all() == [1, 2]
        assert connection.scalar(select(Document.status)) == "failed"

    second_ocr = FakeOcr(OcrText("", 0))
    second_run = extract(tmp_path, postgres_engine, second_ocr, workers=1)[0]
    assert (second_run.cached, second_run.failed_pages, second_ocr.calls) == (2, (), 1)
    assert second_run.low_pages[-1] == 3
    (artifact,) = (tmp_path / "data/extracted").rglob("*.json")
    body = artifact.read_bytes()
    payload = json.loads(body)
    assert payload["pages"][1]["text"] == SYNTHETIC_SI
    assert payload["pages"][1]["method"] == "ocr"
    assert payload["pages"][1]["language"] == "si"
    with postgres_engine.connect() as connection:
        assert connection.scalar(select(Document.status)) == "extracted"
        assert (
            connection.scalar(select(DocumentPage.text).where(DocumentPage.page_number == 2))
            == SYNTHETIC_SI
        )

    report = (tmp_path / "docs/extraction-quality.md").read_bytes()
    assert SYNTHETIC_SI.encode() not in report and SYNTHETIC_EN.encode() not in report
    assert extract(tmp_path, postgres_engine, FakeOcr(), workers=1)[0].cached == 3
    assert artifact.read_bytes() == body
    assert (tmp_path / "docs/extraction-quality.md").read_bytes() == report
    assert path.read_bytes() == original
