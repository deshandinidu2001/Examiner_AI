import json
from pathlib import Path
from typing import Annotated, Literal
from unicodedata import normalize
from uuid import UUID, uuid4

from arq import create_pool
from arq.jobs import Job
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, ConfigDict, Field, field_validator
from redis.exceptions import RedisError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.exam.worker import QueueSettings, encode_job
from app.ingest.admin_uploads import MAX_PDF_BYTES, UPLOAD_ROOT, UploadError, register_pdf
from app.ingest.mcq_gemini import GeminiMcqLLM
from app.llm.gemini import GeminiError, GeminiSettings
from app.models import Document, Subject, User
from app.routers.auth import EngineDependency
from app.schemas.auth import SubjectInfo
from app.services.auth import administrator

router = APIRouter(prefix="/admin")
Admin = Annotated[User, Depends(administrator)]
Kind = Literal["paper", "scheme", "textbook"]


class NewSubject(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    slug: str = Field(max_length=80, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
    name_en: str = Field(min_length=1, max_length=100)
    name_si: str = Field(min_length=1, max_length=100)

    @field_validator("name_en", "name_si")
    @classmethod
    def normalized(cls, value: str) -> str:
        return normalize("NFC", value)


class AdminUpload(BaseModel):
    id: int
    subject_id: int
    kind: Kind
    year: int | None
    title: str
    status: str


class ImportRequest(BaseModel):
    gemini: bool = False


class ImportStatus(BaseModel):
    stage: Literal["queued", "in_progress", "indexed", "waiting_for_pair", "parsed", "failed"]
    pages: int | None = None
    mcq: int | None = None
    expected: int | None = None
    essays: int | None = None
    detail: str | None = None


class ImportJob(BaseModel):
    id: UUID


def upload_view(document: Document) -> AdminUpload:
    return AdminUpload(
        id=document.id, subject_id=document.subject_id, kind=document.type,
        year=document.year, title=Path(document.path).stem.removeprefix("Upload "),
        status=document.status,
    )


@router.post("/subjects", status_code=201)
def create_subject(payload: NewSubject, engine: EngineDependency, user: Admin) -> SubjectInfo:
    try:
        with Session(engine) as db, db.begin():
            subject = Subject(**payload.model_dump())
            db.add(subject)
            db.flush()
            return SubjectInfo.model_validate(subject)
    except IntegrityError as exc:
        raise HTTPException(409, "That subject slug already exists.") from exc


@router.get("/uploads")
def uploads(engine: EngineDependency, user: Admin) -> list[AdminUpload]:
    with Session(engine) as db:
        return [upload_view(row) for row in db.scalars(
            select(Document).where(Document.path.startswith(UPLOAD_ROOT.as_posix() + "/"))
            .order_by(Document.id.desc())
        )]


@router.post("/uploads", status_code=201)
async def upload_document(
    engine: EngineDependency, user: Admin, file: Annotated[UploadFile, File()],
    subject_id: Annotated[int, Form(gt=0)], kind: Annotated[Kind, Form()],
    year: Annotated[int | None, Form(ge=1900, le=2100)] = None,
    grade: Annotated[int | None, Form(ge=10, le=11)] = None,
    language: Annotated[Literal["si","en","mixed"] | None, Form()] = None,
) -> AdminUpload:
    try:
        if kind != "textbook" and year is None:
            raise HTTPException(422, "Enter the year printed on the paper or marking scheme.")
        content = await file.read(MAX_PDF_BYTES + 1)
        filename = file.filename or "Document.pdf"
        if grade and kind == "textbook":
            filename = f"Grade {grade} " + Path(filename).name
    finally:
        await file.close()

    def save() -> AdminUpload:
        with Session(engine) as db, db.begin():
            subject = db.get(Subject, subject_id)
            if subject is None:
                raise HTTPException(404, "Subject not found.")
            try:
                item = register_pdf(
                    db, Path.cwd().resolve(), subject, kind, year, filename, content,
                )
                if language and item.status=="pending":
                    item.language=language
            except UploadError as exc:
                raise HTTPException(422, str(exc)) from exc
            except OSError as exc:
                raise HTTPException(503, "The local upload directory is unavailable.") from exc
            return upload_view(item)

    return await run_in_threadpool(save)


@router.post("/uploads/{document_id}/process", status_code=202)
async def queue_upload(
    document_id: int, payload: ImportRequest, engine: EngineDependency, user: Admin,
) -> ImportJob:
    def validate() -> None:
        with Session(engine) as db:
            doc = db.get(Document, document_id)
            if doc is None or not doc.path.startswith(UPLOAD_ROOT.as_posix() + "/"):
                raise HTTPException(404, "Uploaded PDF not found.")
        if payload.gemini:
            try:
                GeminiMcqLLM(GeminiSettings())
            except GeminiError as exc:
                raise HTTPException(422, str(exc)) from exc

    await run_in_threadpool(validate)
    identifier = uuid4()
    try:
        pool = await create_pool(
            QueueSettings().connection(), job_serializer=encode_job, job_deserializer=json.loads,
        )
        try:
            await pool.enqueue_job(
                "process_upload", document_id, payload.gemini, _job_id=f"admin-upload:{identifier}",
            )
        finally:
            await pool.aclose()
    except (RedisError, OSError) as exc:
        raise HTTPException(503, "The import queue is unavailable.") from exc
    return ImportJob(id=identifier)


@router.get("/uploads/jobs/{job_id}")
async def upload_status(job_id: UUID, user: Admin) -> ImportStatus:
    try:
        pool = await create_pool(QueueSettings().connection(), job_deserializer=json.loads)
        try:
            job = Job(f"admin-upload:{job_id}", pool, _deserializer=json.loads)
            result = await job.result_info()
            if result and result.success and isinstance(result.result, dict):
                return ImportStatus.model_validate(result.result)
            if result:
                return ImportStatus(stage="failed", detail="The import worker could not finish.")
            state = await job.status()
            if state.value == "not_found":
                raise HTTPException(404, "This import job has expired.")
            return ImportStatus(stage="in_progress" if state.value == "in_progress" else "queued")
        finally:
            await pool.aclose()
    except (RedisError, OSError) as exc:
        raise HTTPException(503, "The import queue is unavailable.") from exc
