from datetime import datetime, timedelta
from uuid import UUID, uuid4

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field, PositiveInt
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models import McqOption, OfflineAttempt, OfflinePack, StudentSubscription
from app.routers.exam import Actor, Clock, Store
from app.schemas.learning import LessonContent
from app.services.billing import require_plus
from app.services.learning import published_lesson, quick_check_questions

router = APIRouter(prefix="/offline", tags=["offline revision"])


class OfflineQuestion(BaseModel):
    prompt: str
    choices: dict[int, str]
    correct: list[int]


class DownloadPack(BaseModel):
    id: UUID
    lesson_id: int
    title: str
    owner: int
    language: str
    expires_at: datetime
    notes: list[str]
    questions: list[OfflineQuestion]


@router.post("/packs/{lesson_id}", status_code=201)
def prepare_pack(lesson_id: int, engine: Store, user: Actor, now: Clock) -> DownloadPack:
    with Session(engine) as db, db.begin():
        require_plus(db, user.id, now)
        sub = db.get(StudentSubscription, user.id)
        lesson = published_lesson(db, lesson_id)
        content = LessonContent.model_validate(lesson.content)
        items = [q for q in quick_check_questions(db, lesson) if q.type == "mcq" and q.text.strip()]
        options = list(db.scalars(select(McqOption).where(
            McqOption.question_id.in_([q.id for q in items]),
        ).order_by(McqOption.position)))
        questions = []
        for question in items:
            answers = [o for o in options if o.question_id == question.id]
            valid = [o.id for o in answers if o.is_correct]
            if answers and all(o.text.strip() for o in answers) and valid:
                questions.append(OfflineQuestion(prompt=question.text,
                                                 choices={o.id: o.text for o in answers},
                                                 correct=valid))
        notes = content.notes.get("short") or content.key_theory
        if not notes and not questions:
            raise HTTPException(409, "This lesson has no reviewed offline revision material.")
        pack = DownloadPack(id=uuid4(), lesson_id=lesson.id, title=lesson.title, owner=user.id,
                            language=lesson.language, expires_at=min(sub.paid_through,
                                                                     now + timedelta(days=30)),
                            notes=notes, questions=questions)
        db.add(OfflinePack(id=pack.id, user_id=user.id, lesson_id=lesson.id,
                           expires_at=pack.expires_at,
                           key={"items": [{"choices": list(q.choices), "correct": q.correct}
                                          for q in questions]}))
        return pack


class OfflineSubmission(BaseModel):
    model_config = ConfigDict(extra="forbid")
    pack_id: UUID
    attempt_id: UUID
    choices: list[PositiveInt] = Field(min_length=1, max_length=10)


class OfflineScore(BaseModel):
    correct: int
    total: int


@router.post("/sync")
def sync_pack(change: OfflineSubmission, engine: Store, user: Actor, now: Clock) -> OfflineScore:
    with Session(engine) as db, db.begin():
        pack = db.get(OfflinePack, change.pack_id)
        if not pack or pack.user_id != user.id:
            raise HTTPException(404, "Pack unavailable.")
        items = pack.key["items"]
        if len(items) != len(change.choices):
            raise HTTPException(422, "The offline answer count does not match the pack.")
        pairs = list(zip(change.choices, items, strict=True))
        if any(choice not in item["choices"] for choice, item in pairs):
            raise HTTPException(422, "An answer is outside the pack's options.")
        if now > pack.expires_at + timedelta(days=14):
            raise HTTPException(410, "The sync window for this pack expired.")
        values = {"pack_id": pack.id, "attempt_id": change.attempt_id, "total": len(items),
                  "correct": sum(choice in item["correct"] for choice, item in pairs),
                  "submitted_at": now}
        db.execute(insert(OfflineAttempt).values(**values).on_conflict_do_nothing())
        result = db.scalars(select(OfflineAttempt).where(
            OfflineAttempt.pack_id == pack.id, OfflineAttempt.attempt_id == change.attempt_id,
        )).one()
        return OfflineScore(correct=result.correct, total=result.total)
