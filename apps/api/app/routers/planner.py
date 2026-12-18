from fastapi import APIRouter, HTTPException
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models import StudyPlan, StudyTask, Subject
from app.routers.exam import Actor, Clock, Store
from app.schemas.planner import PlanCalendar, PlanPreferences, PlanSchedule, calendar
from app.services.planner import regenerate, saved_plan

router = APIRouter(prefix="/study-plan", tags=["study plan"])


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
