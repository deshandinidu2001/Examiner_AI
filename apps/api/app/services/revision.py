from datetime import date, timedelta
from typing import Annotated
from zoneinfo import ZoneInfo

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.exam.engine import eligibility
from app.models import (
    Attempt,
    ExamSession,
    Grade,
    LessonQuestion,
    Question,
    RevisionItem,
    SessionAnswer,
    Subject,
)
from app.schemas.planner import PlanCalendar, PlanPreferences


class RevisionSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    revision_intervals: tuple[
        Annotated[int, Field(ge=2, le=90)], Annotated[int, Field(ge=2, le=90)],
    ] = (3, 7)


def next_review(
    answered: date, streak: int, weekdays: set[int], intervals: tuple[int, int] = (3, 7),
) -> date:
    interval = intervals[min(streak - 1, 1)] if streak else 1
    due = answered + timedelta(days=interval)
    while due.weekday() not in weekdays:
        due += timedelta(days=1)
    return due


def sync_revision(db: Session, owner: int, plan: PlanPreferences) -> None:
    zone = ZoneInfo(plan.timezone)
    intervals = RevisionSettings().revision_intervals
    records = {item.question_id: item for item in db.scalars(
        select(RevisionItem).where(RevisionItem.user_id == owner)
    )}
    linked = (
        select(LessonQuestion.lesson_id)
        .where(LessonQuestion.question_id == Question.id)
        .order_by(LessonQuestion.lesson_id).limit(1).correlate(Question).scalar_subquery()
    )
    rows = db.execute(
        select(Question.id, ExamSession.lesson_id, linked, Attempt.id, Attempt.created_at,
               Grade.awarded_marks, Grade.possible_marks)
        .select_from(Grade)
        .join(Attempt, Grade.attempt_id == Attempt.id)
        .join(ExamSession, Attempt.session_id == ExamSession.id)
        .join(SessionAnswer, Grade.session_answer_id == SessionAnswer.id)
        .join(Question, SessionAnswer.question_id == Question.id)
        .outerjoin(RevisionItem, (RevisionItem.user_id == owner)
                   & (RevisionItem.question_id == Question.id))
        .where(
            ExamSession.user_id == owner, Question.subject_id.in_(plan.subject_ids),
            Question.type == "mcq",
            or_(
                RevisionItem.question_id.is_(None),
                Attempt.id > RevisionItem.last_attempt_id,
            ),
        )
        .order_by(Attempt.id, Question.id)
    )
    for question_id, lesson_id, linked_id, attempt_id, time, earned, possible in rows:
        record = records.get(question_id)
        if record is None:
            if earned >= possible:
                continue
            record = records[question_id] = RevisionItem(user_id=owner, question_id=question_id)
            record.streak = 0
            db.add(record)
        record.streak = min(record.streak + 1, 2) if earned >= possible else 0
        record.last_attempt_id = attempt_id
        record.lesson_id = lesson_id or record.lesson_id or linked_id
        record.due_on = next_review(time.astimezone(zone).date(), record.streak,
                                    plan.weekdays, intervals)
    db.flush()


def revision_queue(db: Session, owner: int, plan: PlanCalendar):
    return db.execute(
        select(RevisionItem, Question, Subject.slug)
        .join(Question, Question.id == RevisionItem.question_id)
        .join_from(Question, Subject, Subject.id == Question.subject_id)
        .where(
            RevisionItem.user_id == owner, Question.subject_id.in_(plan.preferences.subject_ids),
            eligibility("mcq"),
        )
        .order_by(RevisionItem.due_on, RevisionItem.streak, RevisionItem.question_id)
    ).all()
