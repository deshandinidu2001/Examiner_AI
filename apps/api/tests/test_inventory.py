import json
from pathlib import Path
from shutil import copyfile
from unittest.mock import MagicMock

import pymupdf
import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, select, update
from sqlalchemy.orm import Session

from app.ingest.classify import dominant_script, inspect_pages
from app.ingest.inventory import (
    InventoryError,
    collect_inventory,
    counts,
    duplicates,
    inventory,
    render_manifest,
    render_report,
)
from app.models import Document

ORIGINAL_TEXT = "An original practice exercise about counting and comparing two small samples."
SOURCE_SENTINEL = "SYNTHETIC_HEADER_SENTINEL"


def make_pdf(path: Path, *lines: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with pymupdf.open() as pdf:
        page = pdf.new_page()
        for index, line in enumerate(lines):
            page.insert_text((60, 60 + 18 * index), line)
        pdf.save(path)


def test_inventory_classifies_a_fake_tree_and_publishes_only_metadata(tmp_path: Path) -> None:
    make_pdf(
        tmp_path / "History/2024/unlabelled.PDF",
        "Examination 2024",
        "Marking Scheme",
        "Paper II",
        ORIGINAL_TEXT,
        SOURCE_SENTINEL,
    )
    make_pdf(tmp_path / "Science/පෙළ පොත්/Grade 10 Sinhala Medium.pdf")
    make_pdf(tmp_path / "Science/2025/2025_paper.pdf")
    make_pdf(tmp_path / "Mathematics/2021/2021_question_paper_1.pdf")
    make_pdf(tmp_path / "Unregistered/2025_paper.pdf", ORIGINAL_TEXT)

    records = collect_inventory(tmp_path, ["history", "science", "mathematics"])
    by_path = {record.path: record.classification for record in records}
    scheme = by_path["History/2024/unlabelled.PDF"]
    assert (scheme.type, scheme.year, scheme.paper_number, scheme.language) == (
        "scheme",
        2024,
        2,
        "en",
    )
    assert scheme.issues == ()
    book = by_path["Science/පෙළ පොත්/Grade 10 Sinhala Medium.pdf"]
    assert (book.type, book.year, book.paper_number, book.language) == (
        "textbook",
        None,
        None,
        "si",
    )
    assert "insufficient_text" in book.issues
    scanned = by_path["Science/2025/2025_paper.pdf"]
    assert (scanned.type, scanned.year, scanned.language) == ("paper", 2025, None)
    assert {"unknown_language", "unknown_paper_number"} <= set(scanned.issues)
    assert by_path["Mathematics/2021/2021_question_paper_1.pdf"].paper_number == 1
    assert counts(records) == (
        {"scheme": 1, "textbook": 1, "paper": 2},
        {"en": 1, "si": 1, "unknown": 2},
    )
    report = render_report(records)
    manifest = render_manifest(records)
    assert "පෙළ පොත්/Grade 10 Sinhala Medium.pdf" in report
    for artifact in (manifest, report):
        assert SOURCE_SENTINEL not in artifact
        assert ORIGINAL_TEXT not in artifact
        assert "Unregistered" not in artifact
    assert "sha256" in json.loads(manifest)["documents"][0]
    assert all(record.sha256 not in report for record in records)


def test_conflicting_metadata_and_bad_inputs_are_flagged(tmp_path: Path) -> None:
    make_pdf(
        tmp_path / "History/2023/2024_question_paper_1.pdf",
        "Examination 2022",
        "Marking Scheme",
        "Paper II",
        ORIGINAL_TEXT,
    )
    (tmp_path / "History/2023/invalid.pdf").write_bytes(b"synthetic invalid pdf")
    (tmp_path / "History/2023/notes.txt").write_text(SOURCE_SENTINEL, encoding="utf-8")
    records = {
        Path(record.path).name: record for record in collect_inventory(tmp_path, ["history"])
    }

    conflict = records["2024_question_paper_1.pdf"]
    assert (conflict.classification.type, conflict.classification.year) == ("paper", 2024)
    assert {"type_conflict", "year_conflict", "paper_number_conflict"} <= set(
        conflict.classification.issues
    )
    assert "unreadable_pdf" in records["invalid.pdf"].classification.issues
    assert "unsupported_format" in records["notes.txt"].classification.issues
    assert all(record.status == "needs_review" for record in records.values())
    assert SOURCE_SENTINEL not in render_manifest(list(records.values()))


@pytest.mark.parametrize(
    ("sinhala", "latin", "expected"),
    [(10, 10, None), (300, 10, "si"), (0, 120, "en"), (120, 120, "mixed")],
)
def test_script_counts(sinhala: int, latin: int, expected: str | None) -> None:
    assert dominant_script(sinhala, latin) == expected


def test_legacy_font_latin_output_does_not_override_sinhala_script() -> None:
    pdf = MagicMock(spec=pymupdf.Document)
    pdf.page_count = 1
    spans = [
        {"font": "IskoolaPota", "text": "ශ්‍රී ලංකාවේ ජල සම්පත් " * 12},
        {"font": "FMAbhaya", "text": "Latin-looking legacy text " * 40},
    ]
    pdf.__getitem__.return_value.get_text.return_value = {"blocks": [{"lines": [{"spans": spans}]}]}

    probe = inspect_pages(pdf)

    assert probe.language == "si"
    assert probe.issues == ("legacy_fonts",)


def test_duplicate_contents_keep_each_relative_path(tmp_path: Path) -> None:
    first = tmp_path / "Science/2022/2022_paper.pdf"
    second = tmp_path / "Science/2023/2023_paper.pdf"
    make_pdf(first)
    second.parent.mkdir()
    copyfile(first, second)
    records = collect_inventory(tmp_path, ["science"])

    assert len(records) == 2
    assert records[0].sha256 == records[1].sha256
    assert duplicates(records) == [records]
    assert json.loads(render_manifest(records))["duplicate_paths"] == [
        ["Science/2022/2022_paper.pdf", "Science/2023/2023_paper.pdf"]
    ]
    assert "Verify the year labels" in render_report(records)


def test_unknown_root_reports_missing_subject_folders(tmp_path: Path) -> None:
    with pytest.raises(InventoryError, match="No source folders match registered subjects"):
        collect_inventory(tmp_path, ["history", "science"])


@pytest.mark.integration
def test_registers_changed_hashes_and_preserves_existing_extraction(
    tmp_path: Path, postgres_engine: Engine, migration_config: Config
) -> None:
    with postgres_engine.connect() as connection:
        migration_config.attributes["connection"] = connection
        command.upgrade(migration_config, "head")

    source = tmp_path / "History/2025/2025_paper.pdf"
    make_pdf(source)
    make_pdf(tmp_path / "Science/2025/2025_answer.pdf")
    records, written = inventory(tmp_path, postgres_engine)
    assert written == 2
    first_manifest = (tmp_path / "data/manifest.json").read_bytes()
    first_report = (tmp_path / "docs/data-inventory.md").read_bytes()

    relative = source.relative_to(tmp_path).as_posix()
    with Session(postgres_engine) as session, session.begin():
        first_id = session.scalar(select(Document.id).where(Document.path == relative))
        session.execute(
            update(Document)
            .where(Document.id == first_id)
            .values(status="extracted", language="si")
        )

    assert inventory(tmp_path, postgres_engine) == (records, 0)
    assert (tmp_path / "data/manifest.json").read_bytes() == first_manifest
    assert (tmp_path / "docs/data-inventory.md").read_bytes() == first_report
    with Session(postgres_engine) as session:
        saved = session.get(Document, first_id)
        assert saved is not None
        assert (saved.status, saved.language) == ("extracted", "si")

    make_pdf(source, "Question paper I", ORIGINAL_TEXT, SOURCE_SENTINEL)
    updated, written = inventory(tmp_path, postgres_engine)
    assert written == 1
    assert updated[0].sha256 != records[0].sha256
    with Session(postgres_engine) as session:
        saved = session.get(Document, first_id)
        assert saved is not None
        assert (saved.sha256, saved.status, saved.language) == (updated[0].sha256, "pending", "en")
        assert len(session.scalars(select(Document.id)).all()) == 2
