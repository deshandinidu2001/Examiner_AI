from typing import Annotated

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import delete
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models import SavedLessonNote
from app.routers.exam import Actor, Store
from app.schemas.learning import (
    LessonCard,
    LessonContent,
    LessonDetail,
    NoteVariant,
    SavedNote,
    SaveNote,
)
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


@router.get("/saved")
def saved_notes(subject_id: SubjectId, engine: Store, user: Actor) -> list[SavedNote]:
    with Session(engine) as db:
        query = published_lessons(subject_id).join(SavedLessonNote).where(
            SavedLessonNote.user_id == user.id
        ).add_columns(SavedLessonNote.variant)
        return [
            SavedNote(**LessonCard.model_validate(lesson).model_dump(), variant=variant)
            for lesson, variant in db.execute(query)
            if variant in LessonContent.model_validate(lesson.content).notes
        ]


@router.put("/{lesson_id:int}/notes/{variant}")
def save_note(
    lesson_id: int, variant: NoteVariant, change: SaveNote, engine: Store, user: Actor,
) -> SaveNote:
    with Session(engine) as db, db.begin():
        lesson = published_lesson(db, lesson_id)
        if variant not in LessonContent.model_validate(lesson.content).notes:
            raise HTTPException(404, "Lesson note not found.")
        key = {"user_id": user.id, "lesson_id": lesson_id, "variant": variant}
        if change.saved:
            db.execute(insert(SavedLessonNote).values(**key).on_conflict_do_nothing())
        else:
            db.execute(delete(SavedLessonNote).filter_by(**key))
    return change
