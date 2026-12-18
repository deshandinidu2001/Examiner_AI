from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, HTTPException, Query
from sqlalchemy import delete
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models import Document, SavedLessonNote
from app.routers.exam import Actor, Clock, Schedule, Store
from app.schemas.exam import ExamView
from app.schemas.learning import (
    LessonCard,
    LessonContent,
    LessonDetail,
    NoteVariant,
    SavedNote,
    SaveNote,
)
from app.services.learning import (
    learning_exam,
    published_lesson,
    published_lessons,
    quick_check_questions,
)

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
        lesson = published_lesson(db, lesson_id, subject_id)
        items = quick_check_questions(db, lesson)
        mcqs = sum(q.type == "mcq" for q in items)
        return LessonDetail.model_validate(lesson).model_copy(
            update={"mcqs": mcqs, "written": len(items) - mcqs}
        )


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


@router.post("/{lesson_id:int}/quick-check", status_code=201)
def quick_check(
    lesson_id: int, engine: Store, user: Actor, now: Clock,
    background: BackgroundTasks, queue: Schedule,
) -> ExamView:
    with Session(engine) as db, db.begin():
        lesson = published_lesson(db, lesson_id)
        items = quick_check_questions(db, lesson)
        if not items:
            raise HTTPException(409, "No reviewed questions are available.")
        subject = db.get(Document, lesson.document_id).subject_id
        exam = learning_exam(db, user.id, subject, now, items, "lesson", lesson.id)
        view = exam.public_view(now)
    background.add_task(queue, view.id, view.deadline_at)
    return view
