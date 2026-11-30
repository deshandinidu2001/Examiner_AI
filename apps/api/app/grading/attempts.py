from dataclasses import dataclass
from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

from app.exam.engine import lock_exam
from app.grading.essay import Criterion, EssayGrader, GradingUnavailable, Location
from app.models import Attempt, Document, Grade, RubricPoint, Subject, TextbookChunk
from app.schemas.exam import ExamResult
from app.services.progress import record_topic

LOCK_NAMESPACE = 417215


@dataclass(frozen=True, slots=True)
class EssayInput:
    answer_id: int
    question: str
    response: str
    cap: Decimal
    subject: str
    rubric: tuple[Criterion, ...]
    model_answer: str | None
    topic_id: int | None
    reference: Location | None


def pending_inputs(stored: Session, session_id: int, user_id: int) -> list[EssayInput]:
    exam = lock_exam(stored, session_id, user_id)
    result = exam.result()
    graded = set(
        stored.scalars(select(Grade.session_answer_id).where(Grade.attempt_id == result.attempt_id))
    )
    inputs = []
    for answer, question in exam.rows:
        if answer.id in graded or question.type == "mcq":
            continue
        points = tuple(
            Criterion(point.position, point.text, point.marks)
            for point in stored.scalars(
                select(RubricPoint)
                .where(RubricPoint.question_id == question.id)
                .order_by(RubricPoint.position)
            )
        )
        if not points or sum(point.marks for point in points) != question.marks:
            raise GradingUnavailable("The marking rubric needs review.")
        slug = stored.scalar(select(Subject.slug).where(Subject.id == question.subject_id))
        reference = None
        if question.reference_chunk_id and question.model_answer:
            source = stored.scalar(
                select(TextbookChunk).join(Document).where(
                    TextbookChunk.id == question.reference_chunk_id,
                    Document.subject_id == question.subject_id,
                    Document.status == "extracted",
                    TextbookChunk.source_sha256 == Document.sha256,
                )
            )
            if source:
                reference = Location(
                    document_id=source.document_id, book=source.book, chapter=source.chapter,
                    section=source.section, pdf_page=source.pdf_page,
                    printed_page=source.printed_page,
                )
        inputs.append(
            EssayInput(
                answer.id,
                question.text,
                answer.answer_text or "",
                question.marks,
                slug or "",
                points,
                question.model_answer,
                question.topic_id,
                reference,
            )
        )
    return inputs


def grade_attempt(
    engine: Engine, session_id: int, user_id: int, service: EssayGrader
) -> ExamResult:
    with engine.connect() as lease:
        acquired = lease.scalar(select(func.pg_try_advisory_lock(LOCK_NAMESPACE, session_id)))
        lease.rollback()
        if not acquired:
            raise HTTPException(409, "This attempt is already being graded.")
        try:
            with Session(engine) as stored, stored.begin():
                items = pending_inputs(stored, session_id, user_id)
            evaluations = [
                (
                    item,
                    service.grade(
                        item.question, item.response, item.rubric, item.cap, item.subject,
                        reference=item.reference,
                    ),
                )
                for item in items
            ]
            with Session(engine) as stored, stored.begin():
                exam = lock_exam(stored, session_id, user_id)
                result = exam.result()
                attempt = stored.get(Attempt, result.attempt_id)
                if attempt is None:
                    raise HTTPException(409, "The attempt is unavailable.")
                for item, grade in evaluations:
                    if item.model_answer:
                        grade.model_answer = item.model_answer
                    stored.add(
                        Grade(
                            attempt_id=attempt.id,
                            session_answer_id=item.answer_id,
                            awarded_marks=grade.awarded,
                            possible_marks=grade.possible,
                            feedback={"essay": grade.model_dump(mode="json")},
                        )
                    )
                    attempt.earned_marks += grade.awarded
                    record_topic(stored, user_id, item.topic_id, grade.awarded, grade.possible)
                stored.flush()
                return exam.result()
        finally:
            lease.execute(select(func.pg_advisory_unlock(LOCK_NAMESPACE, session_id)))
