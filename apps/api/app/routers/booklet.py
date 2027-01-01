from decimal import Decimal
from hashlib import file_digest
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.exam.engine import RunningExam, lock_exam
from app.exam.science_2025 import PAPER_SHA
from app.exam.science_essay import EssayQuestion, essay_questions
from app.grading.booklet import review_script
from app.grading.booklet_recovery import BookletComparison, booklet_case, scans
from app.grading.essay import Criterion, EssayGrader, GradingUnavailable
from app.grading.handwriting import ImageRejected, Transcription, transcribe
from app.grading.recovery import RecoveryScore
from app.guardrails.policy import redact
from app.ingest.ocr import OcrEngine, OcrError
from app.llm.gateway import gemini_gateway, llm_actor
from app.llm.gemini import GeminiModel, ModelChoice
from app.llm.local import LocalModelError
from app.models import Attempt, Document, ExamSession, Paper
from app.models.exam import BookletRecovery
from app.routers.auth import textbook_file
from app.routers.exam import Actor, Clock, Store
from app.routers.grading import RecordId, grading_service, handwriting_engine
from app.routers.study import choose_model
from app.schemas.booklet import Script
from app.schemas.exam import ExamResult
from app.services.billing import charge_credit, grading_credit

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


class BookletRewrite(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    transcript: str = Field(min_length=1, max_length=8000)
    answer: str = Field(min_length=1, max_length=8000)
    model: ModelChoice | None = None


@router.get("/recovery/{number}")
def read_recovery(
    session_id: RecordId, number: RecordId, engine: Store, actor: Actor,
) -> BookletComparison:
    with Session(engine) as db:
        return booklet_case(lock_exam(db, session_id, actor.id), number)


def scan_image(db: Session, session_id: int, actor: int, number: int, page: int) -> bytes:
    exam = lock_exam(db, session_id, actor)
    booklet_case(exam, number)
    images = scans(exam)
    if not 1 <= page <= len(images):
        raise HTTPException(404, "Answer scan not found.")
    return images[page - 1]


@router.get("/recovery/{number}/scan/{page}")
def show_scan(
    session_id: RecordId, number: RecordId, page: RecordId, engine: Store, actor: Actor,
) -> Response:
    with Session(engine) as db:
        image = scan_image(db, session_id, actor.id, number, page)
    return Response(image, media_type="image/jpeg", headers={"Cache-Control": "private, no-store"})


@router.post("/recovery/{number}/scan/{page}")
def scan_text(
    session_id: RecordId, number: RecordId, page: RecordId, engine: Store, actor: Actor,
    ocr: Annotated[OcrEngine, Depends(handwriting_engine)],
) -> Transcription:
    with Session(engine) as db:
        image = scan_image(db, session_id, actor.id, number, page)
    try:
        return transcribe(image, "image/jpeg", ocr)
    except (ImageRejected, OcrError) as exc:
        raise HTTPException(422, "Could not read the scan. Enter your transcription.") from exc


@router.post("/recovery/{number}")
def compare_rewrite(
    session_id: RecordId, number: RecordId, change: BookletRewrite, engine: Store, actor: Actor,
    service: Annotated[EssayGrader, Depends(grading_service)],
) -> BookletComparison:
    with Session(engine) as db:
        exam = lock_exam(db, session_id, actor.id)
        case = booklet_case(exam, number)
        subject = exam.record.booklet["subject"]
    with engine.connect() as lease:
        key = (417300 + number % 100, session_id)
        locked = lease.scalar(select(func.pg_try_advisory_lock(*key)))
        lease.rollback()
        if not locked:
            raise HTTPException(409, "This rewrite is already being marked.")
        try:
            with Session(engine) as db:
                case = booklet_case(lock_exam(db, session_id, actor.id), number)
            rubric = [Criterion(i, p.text, p.marks) for i, p in enumerate(case.rubric, 1)]
            cap = sum((p.marks for p in rubric), Decimal())
            if case.original and case.rewrite and (
                case.original.answer == change.transcript and case.rewrite.answer == change.answer
            ):
                return case
            with grading_credit(engine, actor.id, f"booklet:{session_id}:{number}",
                                change.transcript, change.answer) as credit:
                with llm_actor(actor.id):
                    judge = EssayGrader(choose_model(change.model, service.judge))
                    def grade(answer: str) -> RecoveryScore:
                        return RecoveryScore(
                            answer=answer,
                            feedback=judge.grade(case.prompt, redact(answer), rubric, cap, subject),
                        )
                    case.original = (case.original if case.original and
                                     case.original.answer == change.transcript
                                     else grade(change.transcript))
                    case.rewrite = grade(change.answer)
                values = {"data": case.model_dump(mode="json")}
                with Session(engine) as db, db.begin():
                    db.execute(insert(BookletRecovery).values(
                        session_id=session_id, number=number, **values,
                    ).on_conflict_do_update(index_elements=["session_id", "number"], set_=values))
                    charge_credit(db, actor.id, credit)
            return case
        except (GradingUnavailable, LocalModelError, OSError) as exc:
            raise HTTPException(503, "Rewrite grading is unavailable. Try again.") from exc
        finally:
            lease.execute(select(func.pg_advisory_unlock(*key)))
