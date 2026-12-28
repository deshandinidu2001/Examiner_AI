"""Build and optionally publish structured notes using the local textbook editions."""

import re
from argparse import ArgumentParser
from collections import defaultdict
from collections.abc import Sequence

import pymupdf
from sqlalchemy import Engine, create_engine, select
from sqlalchemy.orm import Session

from app.db.config import DatabaseSettings
from app.ingest.chapter_audit import chapter_pages, reader_sources, verified_textbook
from app.ingest.page_text import QUALITY_THRESHOLD
from app.ingest.reader_assets import PageAsset, area_overlap, page_assets, page_region
from app.ingest.reader_text import TextBlock, page_text
from app.models import Document, DocumentPage, Lesson, Subject, TextbookChunk
from app.schemas.learning import LessonContent, ReaderAsset, ReaderPage, ReaderText

CAPTION = re.compile(r"^(?:figure\b|fig\.|table\b|රූපය|රූප\s+සටහන|වගුව)", re.I)


def asset_caption(asset: PageAsset, blocks: Sequence[TextBlock]) -> str | None:
    for block in blocks:
        if block.bounds is None or not CAPTION.match(block.text):
            continue
        below = block.bounds.y0 - asset.bounds.y1
        above = asset.bounds.y0 - block.bounds.y1
        if (0 <= below < 27 or 0 <= above < 27) and block.bounds.intersects(
            pymupdf.Rect(asset.bounds.x0, block.bounds.y0, asset.bounds.x1, block.bounds.y1)
        ):
            return block.text.splitlines()[0][:180]
    return None


def extract_page(page: pymupdf.Page, saved: DocumentPage | None, printed: str | None) -> ReaderPage:
    method = saved.method if saved else "missing"
    text = page_text(page, saved.text, method) if saved else []
    assets = page_assets(page, native_text=method == "embedded")
    content: list[tuple[float, float, ReaderText | ReaderAsset]] = []
    for i, row in enumerate(text):
        bounds = row.bounds
        if bounds and any(area_overlap(bounds, asset.bounds) >= 0.87 for asset in assets):
            continue
        content.append(
            (
                bounds.y0 if bounds else i - len(text),
                bounds.x0 if bounds else 0,
                ReaderText(kind=row.kind, text=row.text),
            )
        )
    for asset in assets:
        content.append(
            (
                asset.bounds.y0,
                asset.bounds.x0,
                ReaderAsset(
                    kind=asset.kind,
                    region=page_region(page, asset.bounds),
                    caption=asset_caption(asset, text),
                    rows=asset.rows,
                ),
            )
        )
    items = [item for _, _, item in sorted(content, key=lambda entry: entry[:2])]
    title = next((item.text for item in items if item.kind == "heading"), None)
    return ReaderPage(
        page=page.number + 1,
        title=title,
        printed_page=printed,
        ocr=method == "ocr",
        needs_review=(not text or not saved or saved.quality_score < QUALITY_THRESHOLD),
        items=items,
    )


def update_book(
    db: Session, book: Document, subject: Subject, lessons: Sequence[Lesson]
) -> tuple[int, int]:
    chapters = {
        lesson.id: chapter_pages(LessonContent.model_validate(lesson.content)) for lesson in lessons
    }
    wanted = sorted({page for pages in chapters.values() for page in pages})
    if not wanted:
        return 0, 0
    extracted = {
        row.page_number: row
        for row in db.scalars(
            select(DocumentPage).where(
                DocumentPage.document_id == book.id,
                DocumentPage.source_sha256 == book.sha256,
                DocumentPage.page_number.in_(wanted),
            )
        )
    }
    printed = dict(
        db.execute(
            select(TextbookChunk.pdf_page, TextbookChunk.printed_page).where(
                TextbookChunk.document_id == book.id,
                TextbookChunk.source_sha256 == book.sha256,
                TextbookChunk.printed_page.is_not(None),
            )
        ).all()
    )
    with pymupdf.open(verified_textbook(book, subject)) as pdf:
        if wanted[-1] > len(pdf):
            raise ValueError(f"A chapter references a page outside textbook {book.id}.")
        pages = {
            page: extract_page(pdf[page - 1], extracted.get(page), printed.get(page)).model_dump(
                mode="json"
            )
            for page in wanted
        }
    changes = 0
    for lesson in lessons:
        reader = [pages[page] for page in chapters[lesson.id]]
        if reader and lesson.content.get("reader") != reader:
            lesson.content = {**lesson.content, "reader": reader}
            changes += 1
    return changes, len(wanted)


def rebuild(engine: Engine, subjects: Sequence[str], apply: bool) -> None:
    with Session(engine) as db:
        IDs = defaultdict(list)
        for lesson, book, subject in reader_sources(db):
            if not subjects or subject.slug in subjects:
                IDs[book.id].append(lesson.id)
    if not IDs:
        raise ValueError("No published textbook lessons matched.")
    for book_id, lesson_ids in IDs.items():
        with Session(engine) as db:
            # Lock lesson rows before the book row, as editorial updates do.
            lessons = db.scalars(
                select(Lesson)
                .where(Lesson.id.in_(lesson_ids))
                .order_by(Lesson.id)
                .with_for_update()
            ).all()
            book = db.get(Document, book_id, with_for_update=True)
            subject = db.get(Subject, book.subject_id)
            ready = [row for row in lessons if row.published and row.source_sha256 == book.sha256]
            changes, pages = update_book(db, book, subject, ready)
            if apply:
                db.commit()
            print(
                f"{subject.slug} textbook={book_id} pages={pages} lessons_changed={changes}",
                flush=True,
            )


def main() -> None:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument(
        "--subject", action="append", default=[], help="Build one subject slug; repeat for more."
    )
    parser.add_argument(
        "--apply", action="store_true", help="Save the generated reader for each local edition."
    )
    args = parser.parse_args()
    rebuild(create_engine(DatabaseSettings().url()), args.subject, args.apply)


if __name__ == "__main__":
    main()
