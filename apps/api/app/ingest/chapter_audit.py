"""Report local textbook reader coverage without exporting textbook material."""

from argparse import ArgumentParser
from collections import Counter, defaultdict
from hashlib import file_digest
from pathlib import Path

import pymupdf
from sqlalchemy import Result, create_engine, select
from sqlalchemy.orm import Session

from app.db.config import DatabaseSettings
from app.models import Document, DocumentPage, Subject
from app.models.learning import Lesson
from app.routers.auth import textbook_file
from app.schemas.learning import LessonContent
from app.services.learning import published_lessons


def chapter_pages(content: LessonContent) -> list[int]:
    return sorted(set(content.reading_pages or [b.page for b in content.blocks]))


def verified_textbook(book: Document, subject: Subject) -> Path:
    path = textbook_file(Path.cwd().resolve(), subject.slug, book.path)
    with path.open("rb") as handle:
        if file_digest(handle, "sha256").hexdigest() != book.sha256:
            raise ValueError(f"Textbook {book.id} differs from its indexed edition.")
    return path


def reader_sources(db: Session) -> Result[tuple[Lesson, Document, Subject]]:
    return db.execute(
        published_lessons()
        .add_columns(Document, Subject)
        .join(Subject, Subject.id == Document.subject_id)
    )


def audit(db: Session, measure_layout: bool) -> dict[tuple[str, int], Counter]:
    totals = defaultdict(Counter)
    books: dict[int, tuple[Document, Subject]] = {}
    editions: dict[tuple[int, int], set[int]] = defaultdict(set)
    for lesson, book, subject in reader_sources(db):
        content = LessonContent.model_validate(lesson.content)
        summary = totals[subject.slug, lesson.grade]
        summary["lessons"] += 1
        summary["legacy_figures"] += sum(block.figure is not None for block in content.blocks)
        summary["structured_lessons"] += bool(lesson.content.get("reader"))
        for page in lesson.content.get("reader", []):
            summary["reader_pages"] += 1
            for item in page["items"]:
                summary[f"reader_{item['kind']}"] += 1
        pages = chapter_pages(content)
        if not pages:
            summary["editorial_lessons"] += 1
            continue
        editions[book.id, lesson.grade].update(pages)
        books[book.id] = book, subject

    for (book_id, grade), pages in editions.items():
        book, subject = books[book_id]
        summary = totals[subject.slug, grade]
        summary["books"] += 1
        summary["source_pages"] += len(pages)
        extracted = db.execute(
            select(DocumentPage.text, DocumentPage.method, DocumentPage.quality_score).where(
                DocumentPage.document_id == book_id,
                DocumentPage.source_sha256 == book.sha256,
                DocumentPage.page_number.in_(pages),
            )
        )
        for text, method, quality in extracted:
            summary["extracted_pages"] += 1
            summary["pages_with_text"] += bool(text.strip())
            summary["ocr_pages"] += method == "ocr"
            summary["low_confidence"] += quality < 0.55
        if measure_layout:
            with pymupdf.open(verified_textbook(book, subject)) as pdf:
                for number in sorted(pages):
                    page = pdf[number - 1]
                    images = [pymupdf.Rect(image["bbox"]) for image in page.get_image_info()]
                    summary["pages_with_raster_candidates"] += any(
                        0.008 < (bounds & page.rect).get_area() / page.rect.get_area() < 0.82
                        for bounds in images
                    )
                    summary["pages_with_drawing_clusters"] += any(
                        bounds.get_area() > 150 for bounds in page.cluster_drawings()
                    )
    return dict(totals)


def main() -> None:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument(
        "--layout", action="store_true", help="Inspect original PDF image and drawing geometry."
    )
    args = parser.parse_args()
    with Session(create_engine(DatabaseSettings().url())) as db:
        for (slug, grade), counts in sorted(audit(db, args.layout).items()):
            print(
                slug, grade, " ".join(f"{key}={value}" for key, value in counts.items()), flush=True
            )


if __name__ == "__main__":
    main()
