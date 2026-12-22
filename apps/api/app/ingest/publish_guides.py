"""Install matching chapter guides once. Never replace edited or unpublished rows."""

from argparse import ArgumentParser
from hashlib import file_digest
from pathlib import Path
from random import Random

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.db.config import DatabaseSettings
from app.ingest.curriculum import EDITIONS, Guide, chapter_map, guides
from app.models import (
    Document,
    DocumentPage,
    Lesson,
    LessonQuestion,
    McqOption,
    Question,
    RubricPoint,
    Subject,
    TextbookChunk,
)
from app.routers.auth import textbook_file


def checks(
    db: Session, book: Document, guide: Guide, source: int, *, language: str = "en"
) -> list[Question]:
    common = dict(
        subject_id=book.subject_id,
        language=language,
        source="generated",
        reference_chunk_id=source,
        source_pdf_page=guide.start,
    )
    mcq = Question(
        **common,
        number=1,
        type="mcq",
        marks=1,
        text=guide.sentence("____"),
        model_answer=guide.concept,
    )
    prompt = (
        "මෙම පාඩමේ ප්‍රධාන කරුණක් ඔබේ වචනවලින් පැහැදිලි කරන්න. උදාහරණයක් දෙන්න."
        if language == "si"
        else "Explain one key principle in your own words and give a specific example."
    )
    written = Question(
        **common,
        number=2,
        type="structured",
        marks=2,
        text=f"{guide.focus} · {prompt}",
        model_answer=guide.concept + " " + guide.example,
    )
    db.add_all([mcq, written])
    db.flush()
    choices = guide.choices
    if len(choices) != 4 or len(set(choices)) != 4:
        raise ValueError(guide.focus)
    correct = choices[0]
    Random(guide.focus).shuffle(choices)
    for position, choice in enumerate(choices, 1):
        db.add(
            McqOption(
                question_id=mcq.id,
                position=position,
                label=str(position),
                text=choice,
                is_correct=choice == correct,
            )
        )
    for n, point in enumerate(
        [
            "Explains a relevant principle, such as this one. " + guide.concept,
            "Applies the idea correctly, for example " + guide.example,
        ],
        1,
    ):
        db.add(RubricPoint(question_id=written.id, position=n, text=point, marks=1))
    return [mcq, written]


def install(db: Session, book: Document, slug: str) -> int:
    path = textbook_file(Path.cwd().resolve(), slug, book.path)
    digest = book.sha256
    with path.open("rb") as stream:
        if file_digest(stream, "sha256").hexdigest() != digest:
            raise ValueError("Re-index changed book before publishing")
    name, size = EDITIONS[digest]
    pages = set(
        db.scalars(
            select(DocumentPage.page_number).where(
                DocumentPage.document_id == book.id, DocumentPage.source_sha256 == digest
            )
        )
    )
    if pages != set(range(1, size + 1)):
        raise ValueError(f"Incomplete extraction for {name}")
    mapping = chapter_map(digest)
    sources = {}
    chunks = db.execute(
        select(TextbookChunk.id, TextbookChunk.pdf_page, TextbookChunk.chapter)
        .where(TextbookChunk.document_id == book.id, TextbookChunk.source_sha256 == digest)
        .order_by(TextbookChunk.position)
    )
    changes = []
    for key, page, current in chunks:
        sources.setdefault(page, key)
        if current != mapping[page]:
            changes.append({"id": key, "chapter": mapping[page]})
    if changes:
        db.bulk_update_mappings(TextbookChunk, changes)
    existing = set(
        db.scalars(
            select(Lesson.title).where(
                Lesson.document_id == book.id, Lesson.source_sha256 == digest
            )
        )
    )
    rows = guides(digest)
    count = 0
    for n, guide in enumerate(rows, 1):
        if guide.title in existing:
            continue
        stop = rows[n].start if n < len(rows) else size + 1
        lesson = Lesson(
            document_id=book.id,
            grade=int(name[-2:]),
            chapter=str(n),
            source_sha256=digest,
            title=guide.title,
            description=guide.focus,
            language="mixed",
            position=n,
            published=True,
            content=guide.content(stop).model_dump(),
        )
        db.add(lesson)
        questions = checks(db, book, guide, sources[guide.start])
        for idx, item in enumerate(questions, 1):
            db.add(LessonQuestion(lesson_id=lesson.id, question_id=item.id, position=idx))
        count += 1
    print(f"{name}: {count} new guides, {len(changes)} chapter corrections")
    return count


def main() -> None:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    with Session(create_engine(DatabaseSettings().url())) as db:
        books = db.execute(
            select(Document, Subject.slug)
            .join(Subject)
            .where(
                Document.type == "textbook",
                Document.status == "extracted",
                Document.sha256.in_(EDITIONS),
            )
            .with_for_update(of=Document)
        ).all()
        for book, slug in books:
            install(db, book, slug)
        db.flush()
        if args.apply:
            db.commit()
        else:
            print("Dry run. Use --apply to commit.")


if __name__ == "__main__":
    main()
