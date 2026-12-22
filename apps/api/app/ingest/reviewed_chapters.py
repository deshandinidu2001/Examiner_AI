"""Publish textbook chapter readers from a locally reviewed table of contents."""

from argparse import ArgumentParser
from pathlib import Path
from types import SimpleNamespace
from typing import Literal

from pydantic import BaseModel, Field, PositiveInt, TypeAdapter, model_validator
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.db.config import DatabaseSettings
from app.ingest.curriculum import Guide
from app.ingest.publish_guides import checks
from app.ingest.studio_build import prepare
from app.ingest.topics import chapter_slug
from app.models import Document, Lesson, LessonQuestion, TextbookChunk, Topic
from app.schemas.learning import LessonContent


class Chapter(BaseModel):
    first: PositiveInt
    last: PositiveInt
    title: str = Field(min_length=1, max_length=150)
    starter: Guide | None = None


class Edition(BaseModel):
    document: PositiveInt
    sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    grade: Literal[10, 11]
    chapters: list[Chapter] = Field(min_length=1)

    @model_validator(mode="after")
    def require_disjoint_chapters(self):
        end = 0
        for row in self.chapters:
            if not end < row.first <= row.last <= row.first + 79:
                raise ValueError("Chapters need ordered, separate page ranges of up to 80 pages.")
            if row.starter and row.starter.start != row.first:
                raise ValueError("A starter exercise must reference the first chapter page.")
            end = row.last
        return self


def install(db: Session, edition: Edition) -> int:
    book = db.get(Document, edition.document, with_for_update=True)
    if not book or book.type != "textbook" or book.status != "extracted":
        raise ValueError(f"Extract textbook {edition.document} before publishing.")
    if book.sha256 != edition.sha256 or f"Grade {edition.grade} " not in book.path:
        raise ValueError("The chapter map belongs to a different textbook edition.")
    existing = set(
        db.scalars(
            select(Lesson.chapter).where(
                Lesson.document_id == book.id, Lesson.source_sha256 == book.sha256
            )
        )
    )
    chunks = list(
        db.scalars(
            select(TextbookChunk)
            .where(TextbookChunk.document_id == book.id, TextbookChunk.source_sha256 == book.sha256)
            .order_by(TextbookChunk.pdf_page, TextbookChunk.position)
        )
    )
    names = set(db.scalars(select(Topic.slug).where(Topic.subject_id == book.subject_id)))
    if not existing:
        for chunk in chunks:
            chunk.chapter = None
    count = 0
    for n, row in enumerate(edition.chapters, 1):
        chapter = str(n)
        if chapter in existing:
            continue
        section_chunks = [c for c in chunks if row.first <= c.pdf_page <= row.last]
        if not section_chunks:
            raise ValueError(f"Index textbook {book.id}, chapter {n} before publishing.")
        for chunk in section_chunks:
            chunk.chapter = chapter
        slug = chapter_slug(book.id, chapter)
        if slug not in names:
            db.add(
                Topic(
                    subject_id=book.subject_id,
                    slug=slug,
                    name=row.title,
                    language=book.language or "mixed",
                )
            )
        language = book.language or "mixed"
        hint = (
            "පාඩම කියවා මුල් පෙළපොතේ අදාළ උදාහරණ හා අභ්‍යාස බලන්න."
            if language == "si"
            else "Read the chapter and use the original textbook for examples and exercises."
        )
        content = (
            row.starter.content(row.last + 1)
            if row.starter
            else LessonContent(
                sections=[{"title": row.title, "paragraphs": [hint]}],
                references=[{"pdf_page": row.first, "label": row.title}],
                reading_pages=list(range(row.first, row.last + 1)),
            )
        )
        lesson = Lesson(
            document_id=book.id,
            grade=edition.grade,
            chapter=chapter,
            source_sha256=book.sha256,
            title=row.title,
            description=row.starter.focus if row.starter else hint,
            language=language,
            position=n,
            published=True,
            content=prepare(
                db,
                SimpleNamespace(document_id=book.id, title=row.title, content=content.model_dump()),
            ),
        )
        db.add(lesson)
        db.flush()
        if row.starter:
            for pos, item in enumerate(
                checks(
                    db,
                    book,
                    row.starter,
                    section_chunks[0].id,
                    language="si"
                    if language == "si"
                    and any("\u0d80" <= c <= "\u0dff" for c in row.starter.prompt)
                    else "en",
                ),
                1,
            ):
                db.add(LessonQuestion(lesson_id=lesson.id, question_id=item.id, position=pos))
        count += 1
    return count


def main() -> None:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    editions = TypeAdapter(list[Edition]).validate_json(args.manifest.read_bytes())
    with Session(create_engine(DatabaseSettings().url())) as db:
        for edition in editions:
            print(edition.document, install(db, edition), flush=True)
        if args.apply:
            db.commit()


if __name__ == "__main__":
    main()
