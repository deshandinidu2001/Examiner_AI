import argparse
import sys
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from random import Random

import numpy as np
from pydantic import ValidationError
from sqlalchemy import (
    Connection,
    Engine,
    bindparam,
    case,
    create_engine,
    delete,
    func,
    null,
    or_,
    select,
)
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError

from app.db.config import DatabaseSettings
from app.ingest.bge_m3 import BgeM3, EmbeddingError, TextEmbedder
from app.ingest.classify import Language
from app.ingest.curriculum import EDITIONS, chapter_map
from app.ingest.textbook_chunks import TextbookPage, TextChunk, make_chunks
from app.models import Document, DocumentPage, Lesson, TextbookChunk
from app.models.content import EMBEDDING_DIMENSIONS

UPSERT_BATCH_SIZE = 250


class TextbookIndexError(Exception):
    """The textbook index could not be built from the registered pages."""


@dataclass(frozen=True, slots=True)
class Book:
    id: int
    path: str
    sha256: str
    status: str
    language: Language | None

    @property
    def title(self) -> str:
        return Path(self.path).stem


@dataclass(frozen=True, slots=True)
class IndexResult:
    path: str
    pages: int
    chunks: int
    changed: int
    embedded: int
    references: int


def current_pages(connection: Connection, book: Book) -> tuple[list[TextbookPage], str]:
    rows = connection.execute(
        select(
            DocumentPage.page_number,
            DocumentPage.text,
            DocumentPage.language,
            DocumentPage.extraction_profile,
        )
        .where(DocumentPage.document_id == book.id, DocumentPage.source_sha256 == book.sha256)
        .order_by(DocumentPage.page_number)
    ).all()
    profiles = {row.extraction_profile for row in rows}
    numbers = [row.page_number for row in rows]
    if book.status != "extracted" or len(profiles) != 1 or numbers != list(range(1, len(rows) + 1)):
        raise TextbookIndexError(f"Complete page extraction before indexing {book.path}.")
    return (
        [TextbookPage(row.page_number, row.text, row.language) for row in rows],
        profiles.pop(),
    )


def verify_source(connection: Connection, book: Book) -> None:
    current = connection.execute(
        select(Document.sha256, Document.status).where(Document.id == book.id).with_for_update()
    ).one_or_none()
    if current != (book.sha256, "extracted"):
        raise TextbookIndexError(f"The source changed during indexing. Retry {book.path}.")


def sync_chunks(
    engine: Engine,
    book: Book,
    chunks: Sequence[TextChunk],
    extraction_profile: str,
    embedding_profile: str,
) -> int:
    metadata = {
        "document_id": book.id,
        "book": book.title,
        "source_sha256": book.sha256,
        "extraction_profile": extraction_profile,
        "embedding_profile": embedding_profile,
    }
    table = TextbookChunk.__table__
    wanted = {(chunk.pdf_page, chunk.position) for chunk in chunks}
    with engine.begin() as connection:
        verify_source(connection, book)
        reviewed_pages = (
            chapter_map(book.sha256)
            if book.sha256 in EDITIONS
            else {
                page: chapter
                for chapter, content in connection.execute(
                    select(Lesson.chapter, Lesson.content).where(
                    Lesson.document_id == book.id,
                    Lesson.source_sha256 == book.sha256,
                    Lesson.published.is_(True),
                ))
                for page in content.get("reading_pages", [])
            }
        )
        changed = 0
        for offset in range(0, len(chunks), UPSERT_BATCH_SIZE):
            rows = [
                {**asdict(chunk), **metadata}
                for chunk in chunks[offset : offset + UPSERT_BATCH_SIZE]
            ]
            if reviewed_pages:
                for row in rows:
                    row["chapter"] = reviewed_pages.get(row["pdf_page"])
            statement = insert(table).values(rows)
            fields = {
                key: statement.excluded[key]
                for key in rows[0]
                if key not in ("document_id", "pdf_page", "position")
            }
            differences = [table.c[key].is_distinct_from(value) for key, value in fields.items()]
            reset_embedding = or_(
                table.c.text.is_distinct_from(statement.excluded.text),
                table.c.embedding_profile.is_distinct_from(statement.excluded.embedding_profile),
            )
            upserted = connection.scalars(
                statement.on_conflict_do_update(
                    index_elements=[table.c.document_id, table.c.pdf_page, table.c.position],
                    set_={
                        **fields,
                        "embedding": case((reset_embedding, null()), else_=table.c.embedding),
                    },
                    where=or_(*differences),
                ).returning(table.c.id)
            ).all()
            changed += len(upserted)

        existing = connection.execute(
            select(table.c.id, table.c.pdf_page, table.c.position).where(
                table.c.document_id == book.id
            )
        )
        obsolete = [row.id for row in existing if (row.pdf_page, row.position) not in wanted]
        if obsolete:
            removed = connection.scalars(
                delete(table).where(table.c.id.in_(obsolete)).returning(table.c.id)
            ).all()
            changed += len(removed)
    return changed


def embed_pending(engine: Engine, book: Book, model: TextEmbedder, batch_size: int) -> int:
    table = TextbookChunk.__table__
    pending = (
        select(table.c.id, table.c.text)
        .where(
            table.c.document_id == book.id,
            table.c.embedding_profile == model.profile,
            table.c.embedding.is_(None),
        )
        .order_by(table.c.pdf_page, table.c.position)
        .limit(batch_size)
    )
    store = (
        table.update()
        .where(
            table.c.id == bindparam("chunk_id"),
            table.c.embedding_profile == model.profile,
            table.c.embedding.is_(None),
        )
        .values(embedding=bindparam("vector", type_=table.c.embedding.type))
    )
    count = 0
    while True:
        with engine.connect() as connection:
            batch = connection.execute(pending).all()
        if not batch:
            return count
        vectors = np.asarray(model.embed([row.text for row in batch]), dtype=np.float32)
        if (
            vectors.shape != (len(batch), EMBEDDING_DIMENSIONS)
            or not np.isfinite(vectors).all()
            or not np.allclose(np.linalg.norm(vectors, axis=1), 1.0, rtol=0, atol=1e-4)
        ):
            raise EmbeddingError("Embedding backend returned invalid vectors.")
        with engine.begin() as connection:
            verify_source(connection, book)
            saved = connection.execute(
                store,
                [
                    {"chunk_id": row.id, "vector": vector}
                    for row, vector in zip(batch, vectors, strict=True)
                ],
            ).rowcount
            if saved != len(batch):
                raise TextbookIndexError("The current embedding batch changed during indexing.")
        count += len(batch)
        if count % 128 < len(batch):
            print(f"  Embedded {count} new chunks for this book.", flush=True)


def index_textbooks(
    engine: Engine, model: TextEmbedder, batch_size: int, *, document_id: int | None = None,
) -> list[IndexResult]:
    # Hold the extraction lock while consuming a consistent set of page text.
    lock = func.hashtext("examiner_ai.pdf_extraction")
    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
        if not connection.scalar(select(func.pg_try_advisory_lock(lock))):
            raise TextbookIndexError("PDF extraction or textbook indexing is already active.")
        try:
            books = [
                Book(*row)
                for row in connection.execute(
                    select(
                        Document.id,
                        Document.path,
                        Document.sha256,
                        Document.status,
                        Document.language,
                    )
                    .where(
                        Document.type == "textbook",
                        *([Document.id == document_id] if document_id is not None else []),
                    )
                    .order_by(Document.path)
                )
            ]
            if not books:
                raise TextbookIndexError("Register and extract the textbooks before indexing.")
            results = []
            for book in books:
                pages, extraction_profile = current_pages(connection, book)
                chunks = list(make_chunks(pages, model.offsets, book.language))
                if not chunks:
                    raise TextbookIndexError(f"No indexable text was found for {book.path}.")
                print(f"Indexing {book.path} with {len(chunks)} chunks.", flush=True)
                changed = sync_chunks(engine, book, chunks, extraction_profile, model.profile)
                embedded = embed_pending(engine, book, model, batch_size)
                references = len({chunk.pdf_page for chunk in chunks if chunk.printed_page})
                result = IndexResult(
                    book.path, len(pages), len(chunks), changed, embedded, references
                )
                results.append(result)
                print(
                    f"  {result.pages} PDF pages, {result.references} printed page labels, "
                    f"{changed} chunk changes, {embedded} new vectors.",
                    flush=True,
                )
            return results
        finally:
            connection.execute(select(func.pg_advisory_unlock(lock)))


def spot_check(engine: Engine, seed: int | None, show_text: bool) -> int:
    with engine.connect() as connection:
        rows = connection.execute(
            select(
                TextbookChunk.id,
                Document.path,
                TextbookChunk.pdf_page,
                TextbookChunk.printed_page,
                TextbookChunk.token_count,
            )
            .join(Document, TextbookChunk.document_id == Document.id)
            .where(
                Document.type == "textbook",
                Document.status == "extracted",
                TextbookChunk.source_sha256 == Document.sha256,
                TextbookChunk.embedding.is_not(None),
            )
            .order_by(TextbookChunk.id)
        ).all()
        sample = Random(seed).sample(rows, min(10, len(rows)))
        for row in sample:
            printed = row.printed_page or "unconfirmed"
            print(
                f"Chunk {row.id} | {row.path} | PDF p. {row.pdf_page} | printed p. {printed} "
                f"| {row.token_count} tokens"
            )
            if show_text:
                print(
                    connection.scalar(select(TextbookChunk.text).where(TextbookChunk.id == row.id))
                )
    return len(sample)


def main() -> int:
    parser = argparse.ArgumentParser(description="Index extracted textbooks with local BGE-M3.")
    parser.add_argument("--device", choices=("auto", "cuda", "cpu"), default="auto")
    parser.add_argument("--batch-size", type=int, default=8)
    parser.add_argument("--spot-check", action="store_true")
    parser.add_argument("--seed", type=int)
    parser.add_argument(
        "--show-text", action="store_true", help="Include text in a private spot check."
    )
    args = parser.parse_args()
    if args.batch_size < 1:
        parser.error("--batch-size must be positive.")
    if args.show_text and not args.spot_check:
        parser.error("--show-text requires --spot-check.")
    try:
        engine = create_engine(DatabaseSettings().url(), hide_parameters=True)
        try:
            if args.spot_check:
                count = spot_check(engine, args.seed, args.show_text)
                if not count:
                    raise TextbookIndexError("Index the textbooks before requesting a spot check.")
                print(f"Spot-checked {count} chunks.")
            else:
                model = BgeM3(Path("models/bge-m3"), args.device)
                print(f"Using {model.profile} on {model.device}.", flush=True)
                index_textbooks(engine, model, args.batch_size)
        finally:
            engine.dispose()
    except (EmbeddingError, TextbookIndexError, OSError, ValueError, ValidationError) as exc:
        print(f"Indexing failed. {exc}", file=sys.stderr)
        return 1
    except SQLAlchemyError:
        print(
            "Textbook indexing could not use PostgreSQL. Check Compose and Alembic.",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
