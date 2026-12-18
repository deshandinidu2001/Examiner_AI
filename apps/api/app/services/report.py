from datetime import datetime

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.exam.engine import chapter_bank
from app.models import (
    Attempt,
    ExamSession,
    Grade,
    Paper,
    Question,
    SessionAnswer,
    TextbookChunk,
    Topic,
)


class Observation(BaseModel):
    id: int
    number: int
    topic: str | None = None
    chapter: int | None = None
    grade: int | None = None
    time: int | None = None
    awarded: float | None
    possible: float
    skipped: bool | None
    source: str


class Record(BaseModel):
    id: int
    paper: int | None
    year: int | None
    mode: str
    date: datetime
    seconds: int
    earned: float
    possible: float
    ai: bool
    pending: bool
    items: list[Observation] = []


def report(db: Session, owner: int, subject: int, before: int | None):
    included = (
        select(1)
        .select_from(SessionAnswer)
        .join(Question)
        .where(SessionAnswer.session_id == ExamSession.id, Question.subject_id == subject)
        .exists()
    )
    query = (
        select(Attempt, ExamSession, Paper.year)
        .join_from(Attempt, ExamSession)
        .outerjoin(Paper, Paper.id == ExamSession.paper_id)
        .where(
            ExamSession.user_id == owner,
            ExamSession.activity.is_(None),
            (Paper.subject_id == subject) | (ExamSession.paper_id.is_(None) & included),
        )
    )
    if before:
        query = query.where(Attempt.id < before)
    records = {}
    for attempt, exam, year in db.execute(query.order_by(Attempt.id.desc()).limit(50)):
        review = (exam.booklet or {}).get("review")
        current = Record(
            id=exam.id,
            paper=exam.paper_id,
            year=year,
            mode=exam.mode,
            date=attempt.created_at,
            seconds=max(
                0,
                int((min(attempt.created_at, exam.deadline_at) - exam.started_at).total_seconds()),
            ),
            earned=attempt.earned_marks,
            possible=attempt.possible_marks,
            ai=bool(review),
            pending=bool(exam.booklet and not review),
        )
        records[attempt.id] = current
        for row in (review or {}).get("questions", []):
            current.items.append(
                Observation(
                    id=-row["number"],
                    number=row["number"],
                    awarded=row["awarded"],
                    possible=row["possible"],
                    skipped=False,
                    source="booklet",
                )
            )
    if not records:
        return {}
    contents, bank = chapter_bank(db, subject)
    lookup = {q: c for c in contents for q in bank.get(c.id, [])}
    by_chapter = {(c.document_id, c.chapter): c for c in contents}
    rows = db.execute(
        select(
            Attempt.id,
            SessionAnswer,
            Question,
            Grade.awarded_marks,
            Topic.name,
            TextbookChunk.document_id,
            TextbookChunk.chapter,
        )
        .join_from(Attempt, SessionAnswer, Attempt.session_id == SessionAnswer.session_id)
        .join(Question, Question.id == SessionAnswer.question_id)
        .outerjoin(TextbookChunk, TextbookChunk.id == Question.reference_chunk_id)
        .outerjoin(Topic, Topic.id == Question.topic_id)
        .outerjoin(
            Grade, (Grade.session_answer_id == SessionAnswer.id) & (Grade.attempt_id == Attempt.id)
        )
        .where(Attempt.id.in_(records))
        .order_by(SessionAnswer.position)
    )
    for aid, answer, q, score, title, doc, chapter_name in rows:
        item = records[aid]
        chapter = lookup.get(q.id) or by_chapter.get((doc, chapter_name))
        item.pending |= score is None
        item.items.append(
            Observation(
                id=q.id,
                number=q.number,
                topic=chapter.name if chapter else title,
                chapter=chapter.id if chapter else None,
                grade=chapter.grade if chapter else None,
                awarded=score,
                possible=q.marks,
                source=q.source,
                time=answer.time_spent,
                skipped=answer.selected_option_id is None
                if q.type == "mcq"
                else not answer.answer_text,
            )
        )
    for item in records.values():
        if not item.paper and item.mode == "mcq":
            item.mode = (
                "single"
                if len(item.items) == 1
                else ("model" if all(q.source == "generated" for q in item.items) else "topic")
            )
    return records
