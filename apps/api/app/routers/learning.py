from functools import lru_cache
from hashlib import file_digest
from pathlib import Path
from typing import Annotated

import fitz
from fastapi import APIRouter, BackgroundTasks, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models import (
    Attempt,
    Document,
    ExamSession,
    Grade,
    LessonReading,
    McqOption,
    SavedLessonNote,
    Subject,
)
from app.models.learning import StudioState
from app.routers.auth import textbook_file
from app.routers.exam import Actor, Clock, Schedule, Store
from app.schemas.exam import ExamView
from app.schemas.learning import (
    CheckRecord,
    LessonCard,
    LessonContent,
    LessonDetail,
    LessonProgress,
    NoteVariant,
    PageReference,
    ReaderAsset,
    ReadingChange,
    SavedNote,
    SaveNote,
)
from app.services.learning import (
    learning_exam,
    published_lesson,
    published_lessons,
    quick_check_questions,
)
from app.services.reader_fidelity import reader_fidelity

router = APIRouter(prefix="/lessons", tags=["lessons"])
SubjectId = Annotated[int, Query(gt=0)]


@router.get("")
def catalogue(subject_id: SubjectId, engine: Store, user: Actor) -> list[LessonCard]:
    with Session(engine) as db:
        return [
            LessonCard.model_validate(lesson)
            for lesson in db.scalars(published_lessons(subject_id))
        ]


@router.get("/{lesson_id:int}")
def detail(lesson_id: int, subject_id: SubjectId, engine: Store, user: Actor) -> LessonDetail:
    with Session(engine) as db:
        lesson = published_lesson(db, lesson_id, subject_id)
        items = quick_check_questions(db, lesson)
        mcqs = sum(q.type == "mcq" for q in items)
        detail = LessonDetail.model_validate(lesson)
        content = reader_fidelity(detail.content, lesson.source_sha256)
        return detail.model_copy(
            update={"content": content, "mcqs": mcqs, "written": len(items) - mcqs}
        )


@router.get("/saved")
def saved_notes(subject_id: SubjectId, engine: Store, user: Actor) -> list[SavedNote]:
    with Session(engine) as db:
        query = (
            published_lessons(subject_id)
            .join(SavedLessonNote)
            .where(SavedLessonNote.user_id == user.id)
            .add_columns(SavedLessonNote.variant)
        )
        return [
            SavedNote(**LessonCard.model_validate(lesson).model_dump(), variant=variant)
            for lesson, variant in db.execute(query)
            if variant in LessonContent.model_validate(lesson.content).notes
        ]


@router.put("/{lesson_id:int}/notes/{variant}")
def save_note(
    lesson_id: int,
    variant: NoteVariant,
    change: SaveNote,
    engine: Store,
    user: Actor,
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
    lesson_id: int,
    engine: Store,
    user: Actor,
    now: Clock,
    background: BackgroundTasks,
    queue: Schedule,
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


@router.get("/{lesson_id:int}/progress")
def lesson_progress(lesson_id: int, engine: Store, user: Actor) -> LessonProgress:
    with Session(engine) as db:
        published_lesson(db, lesson_id)
        reading = db.get(LessonReading, (user.id, lesson_id))
        query = (
            select(
                ExamSession.id,
                Attempt.created_at,
                func.coalesce(func.sum(Grade.awarded_marks), 0),
                func.coalesce(func.sum(Grade.possible_marks), 0),
            )
            .join(Attempt, Attempt.session_id == ExamSession.id)
            .outerjoin(Grade, Grade.attempt_id == Attempt.id)
            .where(
                ExamSession.user_id == user.id,
                ExamSession.lesson_id == lesson_id,
                ExamSession.activity == "lesson",
            )
            .group_by(ExamSession.id, Attempt.created_at)
            .order_by(Attempt.created_at.desc(), ExamSession.id.desc())
            .limit(20)
        )
        return LessonProgress(
            reading="completed"
            if reading and reading.completed_at
            else "in_progress"
            if reading
            else "new",
            checks=[
                CheckRecord(
                    session_id=key,
                    submitted_at=date,
                    score=score,
                    total=total,
                    needs_review=score < total,
                )
                for key, date, score, total in db.execute(query)
            ],
        )


@router.put("/{lesson_id:int}/progress")
def update_reading(
    lesson_id: int,
    change: ReadingChange,
    engine: Store,
    user: Actor,
    now: Clock,
) -> ReadingChange:
    with Session(engine) as db, db.begin():
        published_lesson(db, lesson_id)
        statement = insert(LessonReading).values(
            user_id=user.id,
            lesson_id=lesson_id,
            started_at=now,
            completed_at=now if change.complete else None,
        )
        if change.complete:
            statement = statement.on_conflict_do_update(
                index_elements=["user_id", "lesson_id"],
                set_={"completed_at": func.coalesce(LessonReading.completed_at, now)},
            )
        else:
            statement = statement.on_conflict_do_nothing()
        db.execute(statement)
    return change


@lru_cache(maxsize=32)
def textbook_digest(path: Path, modified_at: int, size: int) -> str:
    with path.open("rb") as handle:
        return file_digest(handle, "sha256").hexdigest()


@router.get("/{lesson_id:int}/figure/{group}/{index:int}")
def read_figure(
    lesson_id: int,
    group: str,
    index: int,
    engine: Store,
    user: Actor,
) -> Response:
    return lesson_image(lesson_id, group, index, engine)


@router.get("/{lesson_id:int}/figure/notes/{page:int}/{index:int}")
def read_notes_asset(lesson_id: int, page: int, index: int, engine: Store, user: Actor) -> Response:
    return lesson_image(lesson_id, "notes", index, engine, page)


def lesson_image(
    lesson_id: int, group: str, index: int, engine: Store, notes_page: int | None = None
) -> Response:
    with Session(engine) as db:
        lesson = published_lesson(db, lesson_id)
        book = db.get(Document, lesson.document_id)
        subject = db.get(Subject, book.subject_id)
        path = textbook_file(Path.cwd().resolve(), subject.slug, book.path)
        content = reader_fidelity(
            LessonContent.model_validate(lesson.content), lesson.source_sha256
        )
        sections = {"sections": content.sections, "examples": content.examples}.get(group, [])
        if group == "blocks":
            sections = content.blocks
        figure = sections[index].figure if 0 <= index < len(sections) else None
        if group == "reading" and 0 <= index < len(content.reading_pages):
            figure = PageReference(pdf_page=content.reading_pages[index], label=lesson.title)
        if group == "page" and index in (
            set(content.reading_pages)
            | {page.page for page in content.reader}
            | {block.page for block in content.blocks}
            | {reference.pdf_page for reference in content.references}
        ):
            figure = PageReference(pdf_page=index, label=lesson.title)
        if group == "notes" and notes_page is not None:
            selected = next((page for page in content.reader if page.page == notes_page), None)
            item = selected.items[index] if selected and 0 <= index < len(selected.items) else None
            if isinstance(item, ReaderAsset):
                figure = PageReference(pdf_page=notes_page, label=lesson.title, region=item.region)
        checksum = lesson.source_sha256
    if not figure:
        raise HTTPException(404, "Figure not found.")
    try:
        stat = path.stat()
        if textbook_digest(path, stat.st_mtime_ns, stat.st_size) != checksum:
            raise HTTPException(404, "The reviewed textbook has changed.")
        with fitz.open(path) as pdf:
            page = pdf[figure.pdf_page - 1]
            clip = page.rect
            if region := figure.region:
                clip = fitz.Rect(
                    clip.x0 + clip.width * region.left / 1000,
                    clip.y0 + clip.height * region.top / 1000,
                    clip.x0 + clip.width * region.right / 1000,
                    clip.y0 + clip.height * region.bottom / 1000,
                )
            if clip.width < 1 or clip.height < 1:
                raise HTTPException(404, "The figure bounds are unavailable.")
            scale = min(3, (1800 if group == "page" else 1300) / max(clip.width, clip.height))
            png = page.get_pixmap(matrix=fitz.Matrix(scale, scale), clip=clip).tobytes("png")
    except (OSError, ValueError, IndexError, RuntimeError):
        raise HTTPException(404, "Figure source unavailable.") from None
    return Response(png, media_type="image/png", headers={"Cache-Control": "private, no-store"})


class Review(BaseModel):
    due: int = Field(ge=0, le=10**14)
    interval: int = Field(ge=0, le=365)
    favourite: bool = False


class MaterialState(BaseModel):
    memo: str = Field(default="", max_length=8000)
    saved: list[str] = Field(default_factory=list, max_length=6)
    cards: dict[str, Review] = Field(default_factory=dict, max_length=300)
    slide: int = Field(default=0, ge=0, le=500)
    audio: int = Field(default=0, ge=0, le=500)


@router.get("/{lesson_id:int}/studio")
def studio(lesson_id: int, engine: Store, user: Actor) -> MaterialState:
    with Session(engine) as db:
        published_lesson(db, lesson_id)
        state = db.get(StudioState, (user.id, lesson_id))
        return MaterialState.model_validate(state.data if state else {})


@router.put("/{lesson_id:int}/studio")
def store_studio(
    lesson_id: int, engine: Store, user: Actor, change: MaterialState
) -> MaterialState:
    with Session(engine) as db, db.begin():
        published_lesson(db, lesson_id)
        data = change.model_dump(exclude_unset=True)
        stmt = insert(StudioState).values(user_id=user.id, lesson_id=lesson_id, data=data)
        merged = db.scalar(
            stmt.on_conflict_do_update(
                index_elements=["user_id", "lesson_id"],
                set_={"data": StudioState.data.op("||")(stmt.excluded.data)},
            ).returning(StudioState.data)
        )
        return MaterialState.model_validate(merged)


@router.get("/{lesson_id:int}/drill")
def drill(lesson_id: int, engine: Store, user: Actor) -> list[dict]:
    with Session(engine) as db:
        lesson = published_lesson(db, lesson_id)
        items = [
            q
            for q in quick_check_questions(db, lesson)
            if q.type == "mcq" and q.source == "generated"
        ]
        options = list(
            db.scalars(
                select(McqOption)
                .where(McqOption.question_id.in_([q.id for q in items]))
                .order_by(McqOption.position)
            )
        )
        return [
            dict(
                id=q.id,
                stem=q.text,
                page=q.source_pdf_page,
                why=q.model_answer,
                options=[
                    dict(id=o.id, text=o.text, correct=o.is_correct)
                    for o in options
                    if o.question_id == q.id
                ],
            )
            for q in items
        ]


class Insight(BaseModel):
    id: int
    title: str
    completed: bool
    saved: list[str]
    checks: int


@router.get("/insights")
def insights(subject_id: SubjectId, engine: Store, user: Actor) -> list[Insight]:
    with Session(engine) as db:
        lessons = list(db.scalars(published_lessons(subject_id)))
        ids = [lss.id for lss in lessons]
        finished = set(
            db.scalars(
                select(LessonReading.lesson_id).where(
                    LessonReading.user_id == user.id,
                    LessonReading.completed_at.is_not(None),
                    LessonReading.lesson_id.in_(ids),
                )
            )
        )
        states = dict(
            db.execute(
                select(StudioState.lesson_id, StudioState.data).where(
                    StudioState.user_id == user.id, StudioState.lesson_id.in_(ids)
                )
            ).all()
        )
        checks = dict(
            db.execute(
                select(ExamSession.lesson_id, func.count(Attempt.id))
                .join(Attempt, Attempt.session_id == ExamSession.id)
                .where(
                    ExamSession.user_id == user.id,
                    ExamSession.activity == "lesson",
                    ExamSession.lesson_id.in_(ids),
                )
                .group_by(ExamSession.lesson_id)
            ).all()
        )
        return [
            Insight(
                id=row.id,
                title=row.title,
                completed=row.id in finished,
                saved=states.get(row.id, {}).get("saved", []),
                checks=checks.get(row.id, 0),
            )
            for row in lessons
        ]
