from datetime import datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Attempt, ExamSession, Grade, Question, SessionAnswer, StudyTask, Topic


class ReportTopic(BaseModel):
    name: str
    examined: int
    missed: int
    current_percent: int
    previous_percent: int | None = None


class ReportTask(BaseModel):
    title: str
    href: str
    minutes: int


class StudyReport(BaseModel):
    week_of: str
    improved: list[ReportTopic]
    focus: list[ReportTopic]
    next_steps: list[ReportTask]


def weekly_report(db: Session, owner: int, now: datetime) -> StudyReport:
    zone = ZoneInfo("Asia/Colombo")
    today = now.astimezone(zone).date()
    monday = today - timedelta(days=today.weekday())
    start = datetime.combine(monday, datetime.min.time(), zone)
    current = Attempt.created_at >= start
    rows = db.execute(
        select(Topic.id, Topic.name, current.label("is_current"), func.count(Grade.id),
               func.count(Grade.id).filter(Grade.awarded_marks < Grade.possible_marks),
               func.sum(Grade.awarded_marks), func.sum(Grade.possible_marks))
        .select_from(Grade).join(Attempt, Attempt.id == Grade.attempt_id)
        .join(ExamSession, ExamSession.id == Attempt.session_id)
        .join(SessionAnswer, SessionAnswer.id == Grade.session_answer_id)
        .join(Question, Question.id == SessionAnswer.question_id)
        .join(Topic, Topic.id == Question.topic_id)
        .where(ExamSession.user_id == owner, Attempt.created_at >= start - timedelta(days=7))
        .group_by(Topic.id, Topic.name, current),
    ).all()

    def percentage(earned: Decimal, possible: Decimal) -> int:
        return round(100 * earned / possible) if possible else 0

    before = {key: percentage(earned, possible) for key, _, fresh, _, _, earned, possible in rows
              if not fresh}
    topics = [ReportTopic(name=name, examined=count, missed=missed,
                          current_percent=percentage(earned, possible),
                          previous_percent=before.get(key))
              for key, name, fresh, count, missed, earned, possible in rows if fresh]
    improved = sorted((t for t in topics if t.previous_percent is not None
                       and t.current_percent > t.previous_percent),
                      key=lambda t: -t.current_percent)[:5]
    focus = sorted((t for t in topics if t.missed > 0),
                   key=lambda t: (-t.missed, t.current_percent, t.name))[:5]
    tasks = db.scalars(select(StudyTask).where(
        StudyTask.user_id == owner, StudyTask.completed_at.is_(None),
        StudyTask.scheduled_for >= today,
    ).order_by(StudyTask.scheduled_for, StudyTask.key).limit(3))
    return StudyReport(week_of=monday.isoformat(), improved=improved, focus=focus,
                       next_steps=[ReportTask(title=t.title, href=t.href, minutes=t.minutes)
                                   for t in tasks])
