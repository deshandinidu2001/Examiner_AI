from typing import Annotated

from fastapi import APIRouter, Query
from sqlalchemy.orm import Session

from app.routers.exam import Actor, Store
from app.schemas.learning import LessonCard, LessonDetail
from app.services.learning import published_lesson, published_lessons

router = APIRouter(prefix="/lessons", tags=["lessons"])
SubjectId = Annotated[int, Query(gt=0)]


@router.get("")
def catalogue(subject_id: SubjectId, engine: Store, user: Actor) -> list[LessonCard]:
    with Session(engine) as db:
        return [LessonCard.model_validate(lesson) for lesson in db.scalars(
            published_lessons(subject_id)
        )]


@router.get("/{lesson_id:int}")
def detail(lesson_id: int, subject_id: SubjectId, engine: Store, user: Actor) -> LessonDetail:
    with Session(engine) as db:
        return LessonDetail.model_validate(published_lesson(db, lesson_id, subject_id))
