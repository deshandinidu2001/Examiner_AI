from collections.abc import Sequence
from unicodedata import is_normalized

import numpy as np
import pytest
from alembic import command
from alembic.config import Config
from numpy.typing import NDArray
from sqlalchemy import Engine, func, select, update

from app.ingest.bge_m3 import EmbeddingError
from app.ingest.index_textbooks import index_textbooks, spot_check
from app.ingest.textbook_chunks import (
    TextbookPage,
    grapheme_boundaries,
    infer_printed_pages,
    make_chunks,
    token_windows,
)
from app.models import Document, DocumentPage, Subject, TextbookChunk
from app.models.content import EMBEDDING_DIMENSIONS

CONJUNCT = "ශ්\u200dරී"
SYNTHETIC_SI = f"{CONJUNCT} ලංකාවේ ජලය පිළිබඳ කෙටි අභ්‍යාසයක්."


def character_offsets(text: str) -> list[tuple[int, int]]:
    return [(i, i + 1) for i, char in enumerate(text) if not char.isspace()]


class FakeEmbedder:
    profile = "synthetic-embedding-v1"

    def __init__(self, fail_after: int | None = None) -> None:
        self.fail_after = fail_after
        self.calls = 0

    def offsets(self, text: str) -> Sequence[tuple[int, int]]:
        return character_offsets(text)

    def embed(self, texts: Sequence[str]) -> NDArray[np.float32]:
        if self.calls == self.fail_after:
            raise EmbeddingError("Synthetic interruption.")
        self.calls += 1
        vectors = np.zeros((len(texts), EMBEDDING_DIMENSIONS), dtype=np.float32)
        for row, text in zip(vectors, texts, strict=True):
            row[sum(ord(char) for char in text) % EMBEDDING_DIMENSIONS] = 1
        return vectors


def test_token_windows_preserve_sinhala_conjuncts_and_overlap() -> None:
    source = CONJUNCT * 185
    assert grapheme_boundaries(CONJUNCT) == [0, len(CONJUNCT)]

    windows = list(token_windows(source, character_offsets))

    assert len(windows) > 1
    for text, tokens in windows:
        assert 300 <= tokens <= 500
        assert text == CONJUNCT * (tokens // len(CONJUNCT))
    overlap = windows[0][0][-50:]
    assert windows[1][0].startswith(overlap)
    assert sum(tokens for _, tokens in windows) > len(source)


def test_headings_carry_forward_and_printed_labels_require_support() -> None:
    pages = [
        TextbookPage(7, f"Chapter 1\n1.1 Water\n{SYNTHETIC_SI} cafe\u0301\n1", "si"),
        TextbookPage(8, f"{SYNTHETIC_SI}\n2", "si"),
        TextbookPage(9, f"1.2 Sources\n{SYNTHETIC_SI}\n3", "si"),
        TextbookPage(10, f"{SYNTHETIC_SI}\n39", "si"),
        TextbookPage(11, "", None),
    ]
    assert infer_printed_pages(pages) == {7: "1", 8: "2", 9: "3"}

    chunks = list(make_chunks(pages, character_offsets, "si"))
    sections = {chunk.pdf_page: chunk.section for chunk in chunks if chunk.section}
    assert sections == {7: "1.1 Water", 8: "1.1 Water", 9: "1.2 Sources", 10: "1.2 Sources"}
    assert all(chunk.chapter == "Chapter 1" for chunk in chunks)
    assert all(is_normalized("NFC", chunk.text) for chunk in chunks)
    assert all(chunk.pdf_page != 11 for chunk in chunks)
    assert any(chunk.printed_page is None for chunk in chunks if chunk.pdf_page == 10)


def test_printed_roman_labels_are_preserved() -> None:
    pages = [
        TextbookPage(number, f"{SYNTHETIC_SI}\n{label}", "si")
        for number, label in zip(range(2, 5), ("i", "ii", "iii"), strict=True)
    ]
    assert infer_printed_pages(pages) == {2: "i", 3: "ii", 4: "iii"}


@pytest.mark.integration
def test_checkpoints_resume_and_source_edits_only_reembed_changed_chunks(
    postgres_engine: Engine, migration_config: Config, capsys: pytest.CaptureFixture[str]
) -> None:
    with postgres_engine.connect() as connection:
        migration_config.attributes["connection"] = connection
        command.upgrade(migration_config, "head")
    with postgres_engine.begin() as connection:
        subject_id = connection.scalar(select(Subject.id).where(Subject.slug == "science"))
        book_id = connection.scalar(
            Document.__table__.insert()
            .values(
                subject_id=subject_id,
                type="textbook",
                language="si",
                status="extracted",
                path="Science/Text Book/Synthetic.pdf",
                sha256="a" * 64,
            )
            .returning(Document.id)
        )
        connection.execute(
            DocumentPage.__table__.insert(),
            [
                {
                    "document_id": book_id,
                    "page_number": number,
                    "source_sha256": "a" * 64,
                    "extraction_profile": "synthetic OCR",
                    "text": f"{SYNTHETIC_SI}\n{number}",
                    "method": "ocr",
                    "language": "si",
                    "quality_score": 0.8,
                }
                for number in range(1, 4)
            ],
        )

    with pytest.raises(EmbeddingError, match="Synthetic interruption"):
        index_textbooks(postgres_engine, FakeEmbedder(fail_after=1), batch_size=1)
    with postgres_engine.connect() as connection:
        assert connection.scalar(select(func.count()).select_from(TextbookChunk)) == 3
        assert connection.scalar(select(func.count(TextbookChunk.embedding))) == 1

    (resumed,) = index_textbooks(postgres_engine, FakeEmbedder(), batch_size=2)
    assert (resumed.chunks, resumed.changed, resumed.embedded, resumed.references) == (3, 0, 2, 3)
    (reused,) = index_textbooks(postgres_engine, FakeEmbedder(fail_after=0), batch_size=2)
    assert (reused.changed, reused.embedded) == (0, 0)
    assert spot_check(postgres_engine, seed=5, show_text=True) == 3
    output = capsys.readouterr().out
    assert SYNTHETIC_SI in output and "PDF p. 2 | printed p. 2" in output

    with postgres_engine.begin() as connection:
        connection.execute(
            update(DocumentPage)
            .where(DocumentPage.document_id == book_id, DocumentPage.page_number == 2)
            .values(text=f"{SYNTHETIC_SI} A revised sample.\n2")
        )
    (edited,) = index_textbooks(postgres_engine, FakeEmbedder(), batch_size=2)
    assert (edited.chunks, edited.changed, edited.embedded) == (3, 1, 1)
