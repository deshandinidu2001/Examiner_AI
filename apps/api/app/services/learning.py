from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Document, Lesson
from app.models.content import TextbookChunk


def published_lessons(subject_id: int | None = None):
    current_chapter = (
        select(TextbookChunk.id)
        .where(
            TextbookChunk.document_id == Lesson.document_id,
            TextbookChunk.chapter == Lesson.chapter,
            TextbookChunk.source_sha256 == Lesson.source_sha256,
        )
        .exists()
    )
    query = (
        select(Lesson)
        .join(Document)
        .where(
            Lesson.published.is_(True),
            Document.type == "textbook",
            Document.status == "extracted",
            Document.sha256 == Lesson.source_sha256,
            current_chapter,
        )
    )
    if subject_id is not None:
        query = query.where(Document.subject_id == subject_id)
    return query.order_by(Lesson.grade, Lesson.position, Lesson.id)


def published_lesson(db: Session, lesson_id: int, subject_id: int | None = None) -> Lesson:
    lesson = db.scalar(published_lessons(subject_id).where(Lesson.id == lesson_id))
    if lesson is None:
        raise HTTPException(404, "Lesson not found.")
    return lesson
