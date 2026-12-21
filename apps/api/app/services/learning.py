from datetime import datetime

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.exam.engine import RunningExam, eligibility, lock_exam, open_exam
from app.models import Document, ExamSession, Lesson, LessonQuestion, Question, User
from app.models.content import TextbookChunk
from app.schemas.exam import Setup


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
        .join_from(Lesson, Document, Document.id == Lesson.document_id)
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


def lesson_questions(db: Session, lesson_id: int, subject_id: int) -> list[Question]:
    return list(
        db.scalars(
            select(Question)
            .join(LessonQuestion)
            .where(
                LessonQuestion.lesson_id == lesson_id,
                Question.subject_id == subject_id,
                eligibility("full"),
            )
            .order_by(LessonQuestion.position, Question.id)
        )
    )


def quick_check_questions(db: Session, lesson: Lesson) -> list[Question]:
    subject_id = db.get(Document, lesson.document_id).subject_id
    items = lesson_questions(db, lesson.id, subject_id)
    return [q for q in items if q.type == "mcq"][:10] + [q for q in items if q.type != "mcq"][:2]


def learning_exam(
    db: Session,
    owner: int,
    subject: int,
    now: datetime,
    items: list[Question],
    activity: str,
    lesson_id: int | None = None,
) -> RunningExam:
    # Serialize starts for this account and reuse the same active item set.
    db.scalar(select(User.id).where(User.id == owner).with_for_update())
    ids = [q.id for q in items]
    candidates = db.scalars(
        select(ExamSession.id)
        .where(
            ExamSession.user_id == owner,
            ExamSession.activity == activity,
            ExamSession.lesson_id == lesson_id,
            ExamSession.status == "active",
            ExamSession.deadline_at > now,
        )
        .order_by(ExamSession.id.desc())
    ).all()
    for session_id in candidates:
        current = lock_exam(db, session_id, owner)
        current.synchronize(now)
        if current.record.status == "active" and [q.id for _, q in current.rows] == ids:
            return current
    mcqs = sum(q.type == "mcq" for q in items)
    written = len(items) - mcqs
    setup = Setup(
        source="mixed",
        subject_id=subject,
        mode="full" if mcqs and written else "mcq" if mcqs else "essay",
        total_seconds=mcqs * 75 + written * 300,
    )
    return open_exam(db, owner, setup, now, items, activity=activity, lesson_id=lesson_id)
