from datetime import datetime
from typing import Literal

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Subject
from app.models.learning import ReadinessAttempt
from app.services.learning import published_lessons


class TopicResult(BaseModel):
    grade: int
    chapter: str
    title: str
    correct: int
    total: int


class StudyStep(BaseModel):
    day: int
    kind: Literal["lesson", "practice"]
    title: str | None = None
    href: str


class ReadinessResult(BaseModel):
    submitted_at: datetime
    correct: int
    total: int
    topics: list[TopicResult]
    week: list[StudyStep]


def missed_topics(topics: list[TopicResult]) -> list[TopicResult]:
    return sorted(
        (topic for topic in topics if topic.correct < topic.total),
        key=lambda topic: (topic.correct / topic.total, topic.grade, int(topic.chapter)),
    )


def summarize(
    db: Session,
    subject: Subject,
    submitted_at: datetime,
    topics: list[TopicResult],
) -> ReadinessResult:
    base = f"/subjects/{subject.slug}"
    priority = missed_topics(topics)
    week = []
    if priority:
        lessons: dict[tuple[int, str], int] = {}
        for lesson in db.scalars(published_lessons(subject.id)):
            lessons.setdefault((lesson.grade, lesson.chapter), lesson.id)
        for day, topic in zip((1, 3, 5), priority, strict=False):
            lesson_id = lessons.get((topic.grade, topic.chapter))
            week.append(
                StudyStep(
                    day=day,
                    kind="lesson",
                    title=topic.title,
                    href=f"{base}/lessons/{lesson_id}" if lesson_id else f"{base}/lessons",
                )
            )
    if len(week) < 3:
        week.append(StudyStep(day=5, kind="practice", href=f"{base}/papers"))
    return ReadinessResult(
        submitted_at=submitted_at,
        correct=sum(topic.correct for topic in topics),
        total=sum(topic.total for topic in topics),
        topics=topics,
        week=week,
    )


def readiness_focus(db: Session, owner: int, slugs: set[str]) -> set[tuple[str, int, str]]:
    if not slugs:
        return set()
    rows = db.execute(
        select(Subject.slug, ReadinessAttempt.topics)
        .join_from(ReadinessAttempt, Subject)
        .where(ReadinessAttempt.user_id == owner, Subject.slug.in_(slugs))
    )
    return {
        (slug, topic.grade, topic.chapter)
        for slug, values in rows
        for topic in missed_topics([TopicResult.model_validate(value) for value in values])
    }
