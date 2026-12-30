from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Path
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models import Subject
from app.models.learning import ReadinessAttempt
from app.routers.exam import Actor, Clock, Store
from app.services.readiness import ReadinessResult, TopicResult, summarize
from app.services.readiness_bank import BANK, VERSION, Topic

router = APIRouter(prefix="/readiness", tags=["readiness"])
SubjectId = Annotated[int, Path(gt=0, le=2147483647)]
Choice = Annotated[int, Field(strict=True, ge=0, le=3)]


class DiagnosticItem(BaseModel):
    stem: str
    choices: tuple[str, str, str, str]


class Diagnostic(BaseModel):
    language: Literal["si", "en"]
    version: int
    items: list[DiagnosticItem]
    result: ReadinessResult | None


class Submission(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: int = Field(strict=True)
    answers: list[Choice] = Field(min_length=6, max_length=6)


def assessment(db: Session, subject_id: int) -> tuple[Subject, tuple[Topic, ...]]:
    subject = db.get(Subject, subject_id)
    if subject is None or subject.slug not in BANK:
        raise HTTPException(404, "Readiness check is unavailable for this subject.")
    return subject, BANK[subject.slug]


@router.get("")
def subjects_with_checks(engine: Store, user: Actor) -> list[int]:
    with Session(engine) as db:
        return list(db.scalars(select(Subject.id).where(Subject.slug.in_(BANK))))


@router.get("/{subject_id}")
def read_check(subject_id: SubjectId, engine: Store, user: Actor) -> Diagnostic:
    with Session(engine) as db:
        subject, bank = assessment(db, subject_id)
        latest = db.get(ReadinessAttempt, (user.id, subject_id))
        result = (
            summarize(
                db,
                subject,
                latest.submitted_at,
                [TopicResult.model_validate(row) for row in latest.topics],
            )
            if latest
            else None
        )
        return Diagnostic(
            language="en" if subject.slug == "english" else "si",
            version=VERSION,
            result=result,
            items=[
                DiagnosticItem(stem=item.stem, choices=item.choices)
                for topic in bank
                for item in topic.items
            ],
        )


@router.post("/{subject_id}")
def submit_check(
    subject_id: SubjectId,
    change: Submission,
    engine: Store,
    user: Actor,
    now: Clock,
) -> ReadinessResult:
    if change.version != VERSION:
        raise HTTPException(409, "The readiness check has changed. Open it again.")
    with Session(engine) as db, db.begin():
        subject, bank = assessment(db, subject_id)
        answers = iter(change.answers)
        scores = [
            TopicResult(
                grade=topic.grade,
                chapter=topic.chapter,
                title=topic.title,
                total=len(topic.items),
                correct=sum(next(answers) == item.correct for item in topic.items),
            )
            for topic in bank
        ]
        values = {
            "submitted_at": now,
            "topics": [score.model_dump(mode="json") for score in scores],
        }
        db.execute(
            insert(ReadinessAttempt)
            .values(user_id=user.id, subject_id=subject_id, **values)
            .on_conflict_do_update(index_elements=["user_id", "subject_id"], set_=values)
        )
        return summarize(db, subject, now, scores)
