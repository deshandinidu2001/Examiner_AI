from fastapi import APIRouter
from sqlalchemy.orm import Session

from app.routers.exam import Actor, Store
from app.services.progress import Progress, load_progress

router = APIRouter()


@router.get("/progress")
def progress(engine: Store, user: Actor) -> Progress:
    with Session(engine) as session:
        return load_progress(session, user.id)
