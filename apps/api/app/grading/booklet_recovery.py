from decimal import Decimal

from fastapi import HTTPException
from pydantic import BaseModel
from sqlalchemy import select

from app.exam.booklet import matched_pair
from app.exam.engine import RunningExam
from app.grading.recovery import RecoveryScore
from app.models import Paper, Question, RubricPoint
from app.models.exam import BookletRecovery
from app.schemas.booklet import Script, ScriptReview


class MarkPoint(BaseModel):
    text: str
    marks: Decimal


class BookletComparison(BaseModel):
    prompt: str
    scheme_page: int
    scanned_pages: int
    rubric: list[MarkPoint]
    original: RecoveryScore | None = None
    rewrite: RecoveryScore | None = None


def scans(exam: RunningExam) -> list[bytes]:
    images: list[bytes] = []
    if exam.record.script:
        Script.model_validate(exam.record.script).render(images)
    return images


def booklet_case(exam: RunningExam, number: int) -> BookletComparison:
    record = exam.record
    info = record.booklet or {}
    if record.status == "active" or not info.get("review"):
        raise HTTPException(404, "Submit the booklet and review it first.")
    point = next((
        item for item in ScriptReview.model_validate(info["review"]).questions
        if item.number == number and item.awarded < item.possible
    ), None)
    if point is None:
        raise HTTPException(404, "There are no missed marks for this question.")
    db = exam.transaction
    if saved := db.get(BookletRecovery, (record.id, number)):
        return BookletComparison.model_validate(saved.data)
    paper = db.get(Paper, record.paper_id)
    pair = matched_pair(db, paper) if paper else None
    if not pair or (pair[0].sha256, pair[1].sha256) != (info["paper_sha"], info["scheme_sha"]):
        raise HTTPException(409, "The original paper and scheme are unavailable.")
    questions = list(db.scalars(
        select(Question).join(Paper).where(
            Paper.document_id == paper.document_id, Paper.type == "essay",
            Paper.scheme_document_id == pair[1].id, Question.number == number,
            Question.type.in_(("essay", "structured")),
        ).order_by(Question.part, Question.id)
    ))
    rubric = []
    cap = Decimal(str(point.possible))
    for question in questions:
        parts = list(db.scalars(select(RubricPoint).where(
            RubricPoint.question_id == question.id,
        ).order_by(RubricPoint.position)))
        if sum(p.marks for p in parts) != question.marks:
            break
        rubric.extend(MarkPoint(text=p.text, marks=p.marks) for p in parts)
    else:
        if rubric and sum(p.marks for p in rubric) == cap and len(rubric) <= 100:
            return BookletComparison(
                prompt="\n".join(q.text for q in questions if q.text),
                scheme_page=point.scheme_page,
                scanned_pages=len(scans(exam)), rubric=rubric,
            )
    raise HTTPException(409, "This question does not have a complete reviewed rubric.")
