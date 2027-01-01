from datetime import date, datetime, timedelta
from typing import Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, BackgroundTasks, HTTPException
from pydantic import BaseModel, ConfigDict
from sqlalchemy import exists, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, aliased

from app.exam.engine import eligibility, lock_exam
from app.models import (
    Attempt,
    ExamSession,
    Grade,
    LessonQuestion,
    Question,
    SessionAnswer,
    StudyPlan,
    StudyTask,
    Subject,
    User,
)
from app.routers.exam import Actor, Clock, Schedule, Store
from app.schemas.exam import ExamView
from app.schemas.planner import (
    DueQuestion,
    PlanCalendar,
    PlannedTask,
    PlanPreferences,
    PlanSchedule,
    WeeklyReview,
    calendar,
)
from app.services.billing import require_plus
from app.services.learning import learning_exam, published_lessons
from app.services.planner import regenerate, saved_plan
from app.services.revision import revision_queue, sync_revision
from app.services.study_report import StudyReport, weekly_report
from app.services.weekly import weekly_content

router = APIRouter(prefix="/study-plan", tags=["study plan"])


@router.get("/report")
def report(engine: Store, user: Actor, now: Clock) -> StudyReport:
    with Session(engine) as db:
        require_plus(db, user.id, now)
        return weekly_report(db, user.id, now)


class SprintRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    days: Literal[30, 60]


class SprintPlan(BaseModel):
    first_day: date
    last_day: date
    exam_date: date
    daily_minutes: int
    minutes: int
    unscheduled: int
    tasks: list[PlannedTask]


@router.post("/sprint")
def exam_sprint(change: SprintRequest, engine: Store, user: Actor, now: Clock) -> SprintPlan:
    with Session(engine) as db, db.begin():
        require_plus(db, user.id, now)
        plan = regenerate(db, user.id, now)
        last = min(plan.today + timedelta(days=change.days - 1), plan.preferences.exam_date)
        tasks = sorted((t for t in plan.tasks if t.scheduled_for
                        and plan.today <= t.scheduled_for <= last),
                       key=lambda t: (t.scheduled_for, t.completed_at is not None, t.key))
        return SprintPlan(first_day=plan.today, last_day=max(last, plan.today),
                          exam_date=plan.preferences.exam_date,
                          daily_minutes=plan.preferences.daily_minutes,
                          minutes=sum(t.minutes for t in tasks if not t.completed_at),
                          unscheduled=sum(not t.scheduled_for and not t.completed_at
                                          for t in plan.tasks), tasks=tasks)


@router.get("")
def read_plan(engine: Store, user: Actor, now: Clock) -> PlanCalendar | None:
    with Session(engine) as db:
        row = db.get(StudyPlan, user.id)
        return calendar(PlanPreferences.model_validate(row), now) if row else None


@router.put("")
def save_plan(
    preferences: PlanPreferences, engine: Store, user: Actor, now: Clock,
) -> PlanCalendar:
    preview = calendar(preferences, now)
    if preview.preferences.exam_date < preview.today:
        raise HTTPException(422, "Choose an exam date today or in the future.")
    with Session(engine) as db, db.begin():
        found = set(db.scalars(select(Subject.id).where(Subject.id.in_(preferences.subject_ids))))
        if found != preferences.subject_ids:
            raise HTTPException(422, "One or more subjects are unavailable.")
        values = preferences.model_dump()
        values["subject_ids"] = sorted(preferences.subject_ids)
        values["weekdays"] = sorted(preferences.weekdays)
        db.execute(insert(StudyPlan).values(user_id=user.id, **values).on_conflict_do_update(
            index_elements=["user_id"], set_=values
        ))
    return preview


@router.post("/schedule")
def rebuild_plan(engine: Store, user: Actor, now: Clock) -> PlanSchedule:
    with Session(engine) as db, db.begin():
        return regenerate(db, user.id, now)


@router.put("/tasks/{key}")
def mark_done(key: str, engine: Store, user: Actor, now: Clock) -> PlanSchedule:
    with Session(engine) as db, db.begin():
        saved_plan(db, user.id)
        task = db.get(StudyTask, (user.id, key))
        if task is None:
            raise HTTPException(404, "Study task not found.")
        if task.completed_at is None:
            task.completed_at = now
            db.flush()
        return regenerate(db, user.id, now)


@router.get("/daily")
def daily_revision(engine: Store, user: Actor, now: Clock) -> list[DueQuestion]:
    with Session(engine) as db, db.begin():
        plan = calendar(PlanPreferences.model_validate(saved_plan(db, user.id)), now)
        sync_revision(db, user.id, plan.preferences)
        lessons = {lesson.id: lesson.title for lesson in db.scalars(published_lessons())}
        return [
            DueQuestion(
                id=question.id, title=lessons.get(item.lesson_id, str(question.number)),
                subject=slug,
                note_path=f"/subjects/{slug}/lessons/{item.lesson_id}"
                if item.lesson_id in lessons else None,
                due_on=item.due_on, streak=item.streak,
            )
            for item, question, slug in revision_queue(db, user.id, plan)[:20]
        ]


@router.post("/daily", status_code=201)
def start_daily(
    engine: Store, user: Actor, now: Clock, background: BackgroundTasks, queue: Schedule,
) -> ExamView:
    with Session(engine) as db, db.begin():
        plan = calendar(PlanPreferences.model_validate(saved_plan(db, user.id)), now)
        sync_revision(db, user.id, plan.preferences)
        due = [
            question for item, question, _ in revision_queue(db, user.id, plan)
            if item.due_on <= plan.today
        ][:5]
        if not due:
            raise HTTPException(409, "No questions are due for revision today.")
        exam = learning_exam(db, user.id, due[0].subject_id, now, due, "daily")
        view = exam.public_view(now)
    background.add_task(queue, view.id, view.deadline_at)
    return view


@router.get("/weekly")
def read_weekly(engine: Store, user: Actor, now: Clock) -> WeeklyReview:
    with Session(engine) as db, db.begin():
        plan = calendar(PlanPreferences.model_validate(saved_plan(db, user.id)), now)
        return weekly_content(db, user.id, plan)[0]


@router.post("/weekly", status_code=201)
def start_weekly(
    engine: Store, user: Actor, now: Clock, background: BackgroundTasks, queue: Schedule,
) -> ExamView:
    with Session(engine) as db, db.begin():
        plan = calendar(PlanPreferences.model_validate(saved_plan(db, user.id)), now)
        _, items = weekly_content(db, user.id, plan)
        if not items:
            raise HTTPException(409, "No reviewed questions are available for this week.")
        exam = learning_exam(db, user.id, items[0].subject_id, now, items, "weekly")
        view = exam.public_view(now)
    background.add_task(queue, view.id, view.deadline_at)
    return view


def unused_questions(owner: int):
    seen = aliased(Question)
    return ~exists(
        select(seen.id).join(SessionAnswer, seen.id == SessionAnswer.question_id)
        .join(ExamSession, ExamSession.id == SessionAnswer.session_id)
        .where(ExamSession.user_id == owner,
               func.lower(func.trim(seen.text)) == func.lower(func.trim(Question.text)))
    )


@router.post("/mock", status_code=201)
def timed_mock(
    engine: Store, user: Actor, now: Clock, background: BackgroundTasks, queue: Schedule,
) -> ExamView:
    with Session(engine) as db, db.begin():
        require_plus(db, user.id, now)
        db.scalar(select(User.id).where(User.id == user.id).with_for_update())
        plan = calendar(PlanPreferences.model_validate(saved_plan(db, user.id)), now)
        monday = plan.today - timedelta(days=plan.today.weekday())
        start = datetime.combine(monday, datetime.min.time(), ZoneInfo(plan.preferences.timezone))
        existing = db.scalar(select(ExamSession.id).where(
            ExamSession.user_id == user.id, ExamSession.activity == "mock",
            ExamSession.started_at >= start,
        ).order_by(ExamSession.id.desc()).limit(1))
        if existing:
            exam = lock_exam(db, existing, user.id)
            exam.synchronize(now)
            return exam.public_view(now)
        _, reviewed = weekly_content(db, user.id, plan)
        seed_ids = {q.id for q in reviewed}
        bank = select(Question).where(
            Question.subject_id.in_(plan.preferences.subject_ids), unused_questions(user.id),
        ).order_by(Question.id.in_(seed_ids).desc(), Question.id)
        items = list(db.scalars(bank.where(eligibility("mcq")).limit(12)))
        written = db.scalar(bank.where(eligibility("essay")).limit(1))
        if written:
            items.append(written)
        if not items:
            raise HTTPException(409, "No unseen reviewed questions are available this week.")
        exam = learning_exam(db, user.id, items[0].subject_id, now, items, "mock")
        view = exam.public_view(now)
    background.add_task(queue, view.id, view.deadline_at)
    return view


@router.post("/retest/{session_id}/{question_id}", status_code=201)
def skill_retest(
    session_id: int, question_id: int, engine: Store, user: Actor, now: Clock,
    background: BackgroundTasks, queue: Schedule,
) -> ExamView:
    with Session(engine) as db, db.begin():
        require_plus(db, user.id, now)
        db.scalar(select(User.id).where(User.id == user.id).with_for_update())
        previous = db.scalar(select(Question).join(SessionAnswer).join(Grade).join(Attempt)
                             .join(ExamSession, Attempt.session_id == ExamSession.id).where(
            ExamSession.id == session_id, SessionAnswer.session_id == session_id,
            ExamSession.user_id == user.id, Question.id == question_id,
            Grade.awarded_marks < Grade.possible_marks,
        ))
        if previous is None:
            raise HTTPException(404, "A missed question could not be found.")
        if previous.topic_id is not None:
            skill = Question.topic_id == previous.topic_id
        else:
            lessons = select(LessonQuestion.lesson_id).where(
                LessonQuestion.question_id == question_id,
            )
            skill = exists().where(LessonQuestion.question_id == Question.id,
                                   LessonQuestion.lesson_id.in_(lessons))
        candidate = db.scalar(select(Question).where(
            Question.subject_id == previous.subject_id, Question.language == previous.language,
            eligibility("mcq"), skill, unused_questions(user.id),
        ).order_by(Question.id).limit(1))
        if candidate is None:
            raise HTTPException(409, "No unseen keyed question is available for this skill yet.")
        exam = learning_exam(db, user.id, previous.subject_id, now, [candidate], "retest")
        view = exam.public_view(now)
    background.add_task(queue, view.id, view.deadline_at)
    return view
