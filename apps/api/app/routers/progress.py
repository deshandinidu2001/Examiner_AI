from fastapi import APIRouter
from sqlalchemy.orm import Session

from app.routers.exam import Actor, Store
from app.services.progress import Progress, load_progress
from app.services.report import Record, report

router = APIRouter()


@router.get("/progress")
def progress(engine: Store, user: Actor) -> Progress:
    with Session(engine) as session:
        return load_progress(session, user.id)
@router.get("/progress/{subject_id}")
def subject_history(
    subject_id: int, engine: Store, user: Actor, before: int | None = None,
) -> dict[int, Record]:
    with Session(engine) as session:
        return report(session, user.id, subject_id, before)
