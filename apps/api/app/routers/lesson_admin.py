from fastapi import APIRouter, HTTPException
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.exam.chapters import chapters
from app.exam.engine import eligibility
from app.models import Document, DocumentPage, Lesson, LessonQuestion, Question, RubricPoint
from app.routers.admin import Admin
from app.routers.exam import Store
from app.schemas.learning import EditorialLesson, LessonContent, LessonDraft, Publication

router = APIRouter(prefix="/admin/lessons", tags=["lesson publishing"])


def links(db: Session, lesson: Lesson) -> list[int]:
    return list(db.scalars(select(LessonQuestion.question_id).where(
        LessonQuestion.lesson_id == lesson.id
    ).order_by(LessonQuestion.position)))


def editorial(db: Session, lesson: Lesson) -> EditorialLesson:
    return EditorialLesson(
        id=lesson.id, document_id=lesson.document_id, grade=lesson.grade,
        position=lesson.position, chapter=lesson.chapter, title=lesson.title,
        description=lesson.description, language=lesson.language,
        content=lesson.content, sample=lesson.sample, published=lesson.published,
        question_ids=links(db, lesson),
        mcq_count=db.scalar(select(func.count(Question.id)).join(LessonQuestion).where(
            LessonQuestion.lesson_id==lesson.id,Question.type=="mcq",eligibility("full"))),
    )


def source_for(db: Session, draft: LessonDraft) -> Document:
    book = db.get(Document, draft.document_id, with_for_update=True)
    if book is None or book.type != "textbook" or book.status != "extracted":
        raise HTTPException(422, "Choose an indexed textbook.")
    contents, *_ = chapters(db, book.subject_id)
    if not any(item.document_id == book.id and item.grade == draft.grade
               and item.chapter == draft.chapter for item in contents):
        raise HTTPException(422, "Choose a chapter from the selected grade and textbook.")
    wanted = {reference.pdf_page for reference in draft.content.references}
    wanted.update(draft.content.reading_pages)
    wanted.update(page.page for page in draft.content.reader)
    wanted.update(block.page for block in draft.content.blocks)
    wanted.update(block.figure.pdf_page for block in draft.content.blocks if block.figure)
    wanted.update(
        section.figure.pdf_page for section in draft.content.sections + draft.content.examples
        if section.figure is not None
    )
    indexed = set(db.scalars(select(DocumentPage.page_number).where(
        DocumentPage.document_id == book.id, DocumentPage.source_sha256 == book.sha256,
        DocumentPage.page_number.in_(wanted),
    )))
    if wanted != indexed:
        raise HTTPException(422, "A referenced page is missing from the current textbook.")
    return book


def verify_questions(db: Session, book: Document, ids: list[int]) -> None:
    items = list(db.scalars(select(Question).where(
        Question.id.in_(ids), Question.subject_id == book.subject_id, eligibility("full"),
    )))
    if len(items) != len(ids):
        raise HTTPException(422, "Choose distinct questions with reviewed keys from this subject.")
    writing = [item for item in items if item.type != "mcq"]
    for item in writing:
        marks = db.scalars(select(RubricPoint.marks).where(RubricPoint.question_id == item.id))
        if sum(marks) != item.marks:
            raise HTTPException(422, f"Question {item.id} has incomplete rubric marks.")


def draft_lesson(db: Session, draft: LessonDraft, lesson: Lesson | None) -> EditorialLesson:
    book = source_for(db, draft)
    verify_questions(db, book, draft.question_ids)
    if lesson is None:
        lesson = Lesson()
        db.add(lesson)
    for field, value in draft.model_dump(exclude={"question_ids"}).items():
        setattr(lesson, field, value)
    lesson.source_sha256 = book.sha256
    db.flush()
    db.execute(delete(LessonQuestion).where(LessonQuestion.lesson_id == lesson.id))
    db.add_all([
        LessonQuestion(lesson_id=lesson.id, question_id=key, position=position)
        for position, key in enumerate(draft.question_ids, 1)
    ])
    db.flush()
    return editorial(db, lesson)


def locked_lesson(db: Session, lesson_id: int) -> Lesson:
    row = db.get(Lesson, lesson_id, with_for_update=True)
    if row is None:
        raise HTTPException(404, "Lesson not found.")
    return row


@router.get("")
def list_lessons(engine: Store, user: Admin, subject_id: int) -> list[EditorialLesson]:
    with Session(engine) as db:
        query = select(Lesson).join(Document).where(Document.subject_id == subject_id)
        rows = db.scalars(query.order_by(Lesson.grade, Lesson.position, Lesson.id))
        return [editorial(db, row) for row in rows]


@router.post("", status_code=201)
def create_lesson(draft: LessonDraft, engine: Store, user: Admin) -> EditorialLesson:
    with Session(engine) as db, db.begin():
        return draft_lesson(db, draft, None)


@router.put("/{lesson_id:int}")
def update_lesson(
    lesson_id: int, draft: LessonDraft, engine: Store, user: Admin,
) -> EditorialLesson:
    with Session(engine) as db, db.begin():
        row = locked_lesson(db, lesson_id)
        if row.published:
            raise HTTPException(409, "Unpublish this lesson before editing.")
        return draft_lesson(db, draft, row)


@router.put("/{lesson_id:int}/publication")
def publish(
    lesson_id: int, change: Publication, engine: Store, user: Admin,
) -> EditorialLesson:
    with Session(engine) as db, db.begin():
        row = locked_lesson(db, lesson_id)
        if change.published:
            draft = editorial(db, row)
            book = source_for(db, draft)
            if row.source_sha256 != book.sha256:
                raise HTTPException(409, "Review the replacement textbook and resave this draft.")
            content = LessonContent.model_validate(row.content)
            if not content.key_theory or "short" not in content.notes:
                raise HTTPException(422, "Add key theory and a short note before publishing.")
            verify_questions(db, book, draft.question_ids)
        row.published = change.published
        return editorial(db, row)
