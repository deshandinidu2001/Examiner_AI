from dataclasses import dataclass
from decimal import Decimal

from fastapi import HTTPException
from pydantic import BaseModel, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.grading.essay import EssayGrade
from app.models import Attempt, ExamSession, Grade, Question, SessionAnswer, Subject
from app.models.exam import MarkRecovery

LOCK_NAMESPACE = 417216


class RecoveryScore(BaseModel):
    answer: str
    feedback: EssayGrade


class RecoveryView(BaseModel):
    question: str
    original: RecoveryScore
    rewrite: RecoveryScore | None


@dataclass(frozen=True, slots=True)
class Recovery:
    grade_id: int
    subject: str
    view: RecoveryView


def recovery_case(db: Session, session_id: int, question_id: int, owner: int) -> Recovery:
    row = db.execute(
        select(Grade, SessionAnswer.answer_text, Question.text, Subject.slug, MarkRecovery)
        .join_from(Grade, Attempt)
        .join_from(Attempt, ExamSession)
        .join_from(Grade, SessionAnswer)
        .join_from(SessionAnswer, Question)
        .join_from(Question, Subject)
        .outerjoin(MarkRecovery, MarkRecovery.grade_id == Grade.id)
        .where(
            ExamSession.id == session_id,
            ExamSession.user_id == owner,
            ExamSession.status.in_(("submitted", "expired")),
            SessionAnswer.session_id == ExamSession.id,
            Question.id == question_id,
            Question.type.in_(("essay", "structured")),
            Grade.awarded_marks < Grade.possible_marks,
        )
    ).one_or_none()
    if row is None:
        raise HTTPException(404, "No marked written answer is available for recovery.")
    grade, answer, question, subject, rewrite = row
    try:
        original = EssayGrade.model_validate((grade.feedback or {}).get("essay"))
    except ValidationError as exc:
        raise HTTPException(404, "The original marking points are unavailable.") from exc
    if (
        not original.points
        or len({point.position for point in original.points}) != len(original.points)
        or not all(point.possible > 0 for point in original.points)
        or sum((point.possible for point in original.points), Decimal()) != grade.possible_marks
        or sum((point.awarded for point in original.points), Decimal()) != grade.awarded_marks
        or original.possible != grade.possible_marks
        or original.awarded != grade.awarded_marks
    ):
        raise HTTPException(409, "The original marking points cannot be compared.")
    return Recovery(
        grade.id,
        subject,
        RecoveryView(
            question=question,
            original=RecoveryScore(answer=answer or "", feedback=original),
            rewrite=RecoveryScore.model_validate(
                {"answer": rewrite.answer, "feedback": rewrite.feedback}
            )
            if rewrite
            else None,
        ),
    )
