from functools import cache
from typing import Annotated

from fastapi import APIRouter, Depends, File, HTTPException, Path, UploadFile
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.exam.engine import lock_exam
from app.grading.attempts import grade_attempt
from app.grading.essay import EssayGrader, GradingUnavailable, Location
from app.grading.handwriting import MAX_BYTES, ImageRejected, Transcription, transcribe
from app.ingest.bge_m3 import EmbeddingError
from app.ingest.ocr import OcrEngine, OcrError, Tesseract
from app.llm.gateway import gateway, llm_actor
from app.llm.local import LocalModelError
from app.routers.exam import Actor, Clock, Store
from app.routers.study import StudySettings, study_service
from app.schemas.exam import ExamResult
from app.services.demo import DemoModel, enabled

router = APIRouter()
RecordId = Annotated[int, Path(gt=0, le=2147483647)]


class StudyLocator:
    def locate(self, text: str, subject: str) -> Location | None:
        try:
            service = study_service()
            candidates = service.retriever.search(text, subject)
        except (HTTPException, EmbeddingError, OSError, RuntimeError, SQLAlchemyError, ValueError):
            return None
        if not candidates or candidates[0].score < service.minimum_relevance:
            return None
        entry = candidates[0]
        return Location(
            document_id=entry.document_id,
            book=entry.book,
            chapter=entry.chapter,
            section=entry.section,
            pdf_page=entry.pdf_page,
            printed_page=entry.printed_page,
        )


@cache
def grading_service() -> EssayGrader:
    if enabled():
        return EssayGrader(DemoModel(), StudyLocator())
    settings = StudySettings()
    return EssayGrader(gateway(settings.study_ollama_model), StudyLocator())


@cache
def handwriting_engine() -> OcrEngine:
    try:
        return Tesseract("tesseract")
    except OcrError as exc:
        raise HTTPException(503, "Handwriting recognition is unavailable.") from exc


@router.post("/sessions/{session_id}/grade")
def grade_submission(
    session_id: RecordId,
    engine: Store,
    actor: Actor,
    service: Annotated[EssayGrader, Depends(grading_service)],
) -> ExamResult:
    try:
        with llm_actor(actor.id):
            return grade_attempt(engine, session_id, actor.id, service)
    except (GradingUnavailable, LocalModelError, OSError) as exc:
        raise HTTPException(503, "Essay grading is unavailable. Try again.") from exc


@router.post("/sessions/{session_id}/answers/{question_id}/handwriting")
async def recognize_handwriting(
    session_id: RecordId,
    question_id: RecordId,
    engine: Store,
    actor: Actor,
    now: Clock,
    image: Annotated[UploadFile, File()],
    ocr: Annotated[OcrEngine, Depends(handwriting_engine)],
) -> Transcription:
    def allowed() -> None:
        with Session(engine) as session, session.begin():
            exam = lock_exam(session, session_id, actor.id)
            exam.synchronize(now)
            exam.require_active()
            item = next((row for row in exam.rows if row[1].id == question_id), None)
            if not item or item[1].type == "mcq":
                raise HTTPException(404, "Essay question not found.")
            if item[0].locked_at or (
                exam.record.on_expiry == "lock_and_advance" and exam.current.id != item[0].id
            ):
                raise HTTPException(409, "That question is locked.")

    try:
        await run_in_threadpool(allowed)
        content = await image.read(MAX_BYTES + 1)
        return await run_in_threadpool(transcribe, content, image.content_type or "", ocr)
    except ImageRejected as exc:
        raise HTTPException(422, str(exc)) from exc
    except OcrError as exc:
        raise HTTPException(503, "Handwriting recognition is unavailable.") from exc
    finally:
        await image.close()
