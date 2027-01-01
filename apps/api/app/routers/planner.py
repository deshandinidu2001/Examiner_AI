from datetime import date, timedelta
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, HTTPException
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models import StudyPlan, StudyTask, Subject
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
from app.services.weekly import weekly_content

router = APIRouter(prefix="/study-plan", tags=["study plan"])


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
