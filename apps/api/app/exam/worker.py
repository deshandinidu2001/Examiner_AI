import json
import logging
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from arq import create_pool, cron
from arq import func as job_function
from arq.connections import RedisSettings
from fastapi import HTTPException
from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from redis.exceptions import RedisError
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.exam.engine import TOTAL_GRACE, lock_exam
from app.models import ExamSession
from app.services.auth import auth_engine

LOGGER = logging.getLogger("uvicorn.error")


class QueueSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    redis_host: str = "127.0.0.1"
    redis_port: int = Field(default=56379, ge=1, le=65535)
    redis_url: SecretStr | None = None

    def connection(self) -> RedisSettings:
        if self.redis_url:
            return RedisSettings.from_dsn(self.redis_url.get_secret_value())
        return RedisSettings(host=self.redis_host, port=self.redis_port, conn_retries=0)


def encode_job(payload: dict[str, Any]) -> bytes:
    return json.dumps(payload).encode("utf-8")


async def enqueue_expiry(session_id: int, deadline: datetime) -> None:
    try:
        pool = await create_pool(
            QueueSettings().connection(),
            job_serializer=encode_job,
            job_deserializer=json.loads,
        )
        try:
            await pool.enqueue_job(
                "expire_exam",
                session_id,
                _defer_until=deadline + TOTAL_GRACE,
                _job_id=f"exam-expiry:{session_id}",
            )
        finally:
            await pool.aclose()
    except (RedisError, OSError):
        LOGGER.warning("Exam expiry enqueue unavailable. The scheduled sweep will retry.")


def expire(session_id: int) -> None:
    with Session(auth_engine()) as session, session.begin():
        try:
            exam = lock_exam(session, session_id)
        except HTTPException as exc:
            if exc.status_code in (404, 409):
                return
            raise
        exam.synchronize(datetime.now(UTC))


async def expire_exam(context: dict[str, Any], session_id: int) -> None:
    await run_in_threadpool(expire, session_id)


def overdue() -> None:
    with Session(auth_engine()) as session:
        ids = list(
            session.scalars(
                select(ExamSession.id)
                .where(
                    ExamSession.status == "active",
                    ExamSession.deadline_at <= datetime.now(UTC) - TOTAL_GRACE,
                )
                .order_by(ExamSession.deadline_at)
                .limit(200)
            )
        )
    for session_id in ids:
        expire(session_id)


async def sweep_exams(context: dict[str, Any]) -> None:
    await run_in_threadpool(overdue)


def import_material(document_id: int, gemini: bool) -> dict[str, Any]:
    from app.ingest.admin_uploads import UploadError, process_material
    from app.ingest.mcq_gemini import GeminiError

    try:
        return process_material(Path.cwd().resolve(), auth_engine(), document_id, gemini)
    except (UploadError, GeminiError) as exc:
        return {"stage": "failed", "detail": str(exc)}
    except Exception:
        LOGGER.warning("Admin material import failed for document %d.", document_id)
        return {"stage": "failed", "detail": (
            "Processing failed. Check OCR, matching PDFs, and local model setup, then retry."
        )}


async def process_upload(context: dict[str, Any], document_id: int, gemini: bool) -> dict:
    return await run_in_threadpool(import_material, document_id, gemini)


class WorkerSettings:
    redis_settings = QueueSettings().connection()
    functions = [expire_exam, job_function(process_upload, timeout=1800, keep_result=3600)]
    cron_jobs = [cron(sweep_exams, second={0, 30}, run_at_startup=True)]
    job_serializer = encode_job
    job_deserializer = json.loads
    timezone = UTC
