from decimal import Decimal
from hashlib import file_digest
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.exam.engine import RunningExam, lock_exam
from app.exam.science_2025 import PAPER_SHA
from app.exam.science_essay import EssayQuestion, essay_questions
from app.grading.booklet import review_script
from app.llm.gateway import gemini_gateway, llm_actor
from app.llm.gemini import GeminiModel
from app.llm.local import LocalModelError
from app.models import Attempt, Document, ExamSession, Paper
from app.routers.auth import textbook_file
from app.routers.exam import Actor, Clock, Store
from app.schemas.booklet import Script
from app.schemas.exam import ExamResult

router = APIRouter(prefix="/sessions/{session_id}/booklet")


def metadata(exam: RunningExam, *, submitted: bool = False) -> dict:
    if not exam.record.booklet:
        raise HTTPException(404, "This session has no answer booklet.")
    if submitted and exam.record.status == "active":
        raise HTTPException(409, "Submit your answers before viewing the marking scheme.")
    return exam.record.booklet


def document(exam: RunningExam, kind: Literal["paper", "scheme"]) -> Path:
    info = metadata(exam, submitted=True)
    db = exam.transaction
    paper = db.get(Paper, exam.record.paper_id)
    if not paper:
        raise HTTPException(404, "Paper not found.")
    doc = db.get(Document, info["scheme_id"] if kind == "scheme" else paper.document_id)
    if (
        not doc
        or doc.type != kind
        or doc.subject_id != paper.subject_id
        or (doc.year != paper.year or doc.sha256 != info[kind + "_sha"])
    ):
        raise HTTPException(409, "The registered document changed.")
    path = textbook_file(Path.cwd().resolve(), info["subject"], doc.path)
    with path.open("rb") as stream:
        if file_digest(stream, "sha256").hexdigest() != doc.sha256:
            raise HTTPException(409, "The PDF changed. Check the upload.")
    return path


@router.get("", response_model_exclude_unset=True)
def read_script(session_id: int, engine: Store, actor: Actor) -> Script | None:
    with Session(engine) as db:
        exam = lock_exam(db, session_id, actor.id)
        metadata(exam)
        return Script.model_validate(exam.record.script) if exam.record.script else None


@router.get("/questions")
def transcribed_questions(session_id: int, engine: Store, actor: Actor) -> list[EssayQuestion]:
    with Session(engine) as db:
        exam = lock_exam(db, session_id, actor.id)
        info = metadata(exam)
        if info.get("paper_sha") != PAPER_SHA or not exam.in_booklet:
            return []
    return essay_questions()


@router.put("")
def save_script(
    session_id: int,
    draft: Script,
    engine: Store,
    actor: Actor,
    now: Clock,
) -> dict[str, bool]:
    with Session(engine) as db, db.begin():
        exam = lock_exam(db, session_id, actor.id)
        metadata(exam)
        exam.synchronize(now)
        exam.require_active()
        exam.record.script = draft.model_dump(exclude_unset=True)
    return {"saved": True}


@router.get("/scheme", response_class=FileResponse)
def scheme_pdf(session_id: int, engine: Store, actor: Actor) -> FileResponse:
    with Session(engine) as db:
        exam = lock_exam(db, session_id, actor.id)
        metadata(exam, submitted=True)
        active = db.scalar(select(ExamSession.id).where(
            ExamSession.user_id==actor.id, ExamSession.status=="active",
            ExamSession.paper_id.in_(select(Paper.id).where(Paper.document_id==select(
                Paper.document_id).where(Paper.id==exam.record.paper_id).scalar_subquery()))
        ).limit(1))
        if active:
            raise HTTPException(409,"Finish this paper before opening its marking scheme.")
        path = document(exam, "scheme")
    return FileResponse(
        path,
        media_type="application/pdf",
        headers={"Cache-Control": "private, no-store"},
    )


@router.post("/review")
def review(
    session_id: int,
    engine: Store,
    actor: Actor,
    model: GeminiModel,
    language: Literal["si", "en"] = "en",
) -> ExamResult:
    with Session(engine) as db:
        exam = lock_exam(db, session_id, actor.id)
        info = metadata(exam, submitted=True)
        if info.get("review"):
            return exam.result()
        if not exam.record.script:
            raise HTTPException(422, "There is no answer to review.")
        script = Script.model_validate(exam.record.script)
        paper = document(exam, "paper")
        scheme = document(exam, "scheme")
    try:
        with llm_actor(actor.id):
            report = review_script(gemini_gateway(model), info, script, paper, scheme, language)
    except (LocalModelError, OSError, RuntimeError, ValueError) as exc:
        raise HTTPException(503, "The review service is unavailable. Try again.") from exc
    with Session(engine) as db, db.begin():
        exam = lock_exam(db, session_id, actor.id)
        info = metadata(exam, submitted=True)
        result = exam.result()
        if not info.get("review"):
            attempt = db.get(Attempt, result.attempt_id)
            if not attempt:
                raise HTTPException(409, "Missing attempt.")
            attempt.earned_marks += sum(Decimal(str(p.awarded)) for p in report.questions)
            attempt.possible_marks += sum(Decimal(str(p.possible)) for p in report.questions)
            exam.record.booklet = {**info, "review": report.model_dump(mode="json")}
            db.flush()
            db.refresh(attempt)
        return exam.result()
