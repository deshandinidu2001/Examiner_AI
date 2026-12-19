from collections import deque
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Attempt, Document, ExamSession, Lesson, LessonReading, Question
from app.schemas.planner import PlanCalendar, WeeklyReview
from app.services.learning import published_lessons, quick_check_questions


def mix_questions(banks: list[list[Question]]) -> list[Question]:
    mcqs = [deque(q for q in bank if q.type == "mcq") for bank in banks]
    selected: dict[int, Question] = {}
    while any(mcqs) and len(selected) < 5:
        for bank in mcqs:
            while bank and bank[0].id in selected:
                bank.popleft()
            if bank:
                question = bank.popleft()
                selected[question.id] = question
            if len(selected) == 5:
                break
    written = next((q for bank in banks for q in bank if q.type != "mcq"), None)
    return list(selected.values()) + ([written] if written else [])


def weekly_content(db: Session, owner: int, plan: PlanCalendar):
    today = plan.today
    monday = today - timedelta(days=today.weekday())
    zone = ZoneInfo(plan.preferences.timezone)
    current_from = datetime.combine(monday, datetime.min.time(), zone)
    previous_from = current_from - timedelta(days=7)
    activity = func.greatest(LessonReading.started_at, LessonReading.completed_at)
    lessons = list(db.execute(
        published_lessons().join(LessonReading).where(
            LessonReading.user_id == owner,
            Document.subject_id.in_(plan.preferences.subject_ids),
            activity >= previous_from,
        ).add_columns(activity)
    ))
    practised = dict(db.execute(
        select(ExamSession.lesson_id, func.max(Attempt.created_at))
        .join(Attempt).where(
            ExamSession.user_id == owner, ExamSession.activity == "lesson",
            Attempt.created_at >= previous_from,
        ).group_by(ExamSession.lesson_id)
    ).all())
    recent = {
        lesson.id: (lesson, max(started, practised.get(lesson.id, started)))
        for lesson, started in lessons
    }
    if practised:
        for lesson in db.scalars(published_lessons().where(
            Lesson.id.in_(practised), Document.subject_id.in_(plan.preferences.subject_ids),
        )):
            recent.setdefault(lesson.id, (lesson, practised[lesson.id]))
    active = [lesson for lesson, started in recent.values() if started >= current_from]
    latest = db.scalar(
        select(ExamSession.id).join(Attempt).where(
            ExamSession.user_id == owner, ExamSession.activity == "weekly",
            Attempt.created_at >= current_from,
        ).order_by(Attempt.id.desc()).limit(1)
    )
    review_week = monday
    if not active and not latest:
        active = [lesson for lesson, started in recent.values() if started < current_from]
        review_week -= timedelta(days=7)
    questions = mix_questions([quick_check_questions(db, lesson) for lesson in active])
    written = sum(question.type != "mcq" for question in questions)
    return WeeklyReview(
        week_of=review_week, lessons=[lesson.title for lesson in active],
        mcqs=len(questions) - written, written=written, latest_session=latest,
    ), questions
