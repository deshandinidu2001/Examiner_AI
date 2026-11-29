import asyncio
from contextlib import suppress
from threading import BoundedSemaphore
from time import perf_counter
from typing import Literal

import regex
from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.telemetry import completed, timed
from app.guardrails.policy import redact
from app.ingest.bge_m3 import EmbeddingError
from app.llm.gateway import llm_actor
from app.llm.local import LocalModelError, stream_transport
from app.models import User
from app.routers.study import study_service
from app.schemas.study import AskRequest, StudyAnswer
from app.services.auth import access_subject, auth_engine, auth_settings, consume_usage
from app.voice.audio import (
    FRAME_BYTES,
    Recognizer,
    Segments,
    SileroDetector,
    SpeechLanguage,
    VoiceSettings,
    whisper,
)

router = APIRouter()
CONNECTIONS = asyncio.Semaphore(4)
INFERENCE = BoundedSemaphore(2)


class VoiceStart(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)
    type: Literal["start"]
    token: str = Field(min_length=1, max_length=4096, repr=False)
    language: SpeechLanguage
    subject: str | None = Field(default=None, pattern=r"^[a-z0-9][a-z0-9-]{0,79}$")
    topic_id: int | None = Field(default=None, gt=0)


def authorize(token: str) -> int:
    with Session(auth_engine()) as db:
        account = db.get(User, access_subject(token, auth_settings()))
        if account is None:
            raise HTTPException(401)
        return account.id


def answer(text: str, start: VoiceStart, user_id: int) -> StudyAnswer:
    with Session(auth_engine()) as db:
        account = db.get(User, user_id)
        if account is None:
            raise HTTPException(401)
        consume_usage(account, auth_engine(), auth_settings())
    request = AskRequest(
        question=text, language=start.language, subject=start.subject, topic_id=start.topic_id
    )
    marker = stream_transport.set(True)
    try:
        with llm_actor(user_id), timed("voice.answer"):
            return study_service().answer(request)
    finally:
        stream_transport.reset(marker)


def recognize(audio: bytes, start: VoiceStart, recognition: Recognizer) -> str:
    with timed("voice.stt"):
        return redact(recognition.transcribe(audio, start.language)).strip()[:900]


def limited_answer(text: str, start: VoiceStart, user_id: int) -> StudyAnswer:
    if not INFERENCE.acquire(blocking=False):
        raise LocalModelError("Voice inference is busy.")
    try:
        return answer(text, start, user_id)
    finally:
        INFERENCE.release()


async def reply(
    socket: WebSocket, audio: bytes, start: VoiceStart, user_id: int, end_of_speech: float,
) -> None:
    try:
        recognition = await asyncio.to_thread(whisper)
        text = await asyncio.to_thread(recognize, audio, start, recognition)
        await socket.send_json({"type": "transcript", "text": text})
        if len(text) < 3:
            await socket.send_json({"type": "done"})
            return
        result = await asyncio.to_thread(limited_answer, text, start, user_id)
        await socket.send_json({
            "type": "citations",
            "items": [item.model_dump(mode="json") for item in result.citations],
        })
        completed("voice.first_delta", end_of_speech)
        units = regex.findall(r"\X", result.answer)
        for index in range(0, len(units), 48):
            await socket.send_json({"type": "delta", "text": "".join(units[index:index + 48])})
            await asyncio.sleep(0)
        await socket.send_json({"type": "done"})
    except HTTPException as exc:
        code = "quota" if exc.status_code == 429 else "unavailable"
        await socket.send_json({"type": "error", "code": code})
    except (
        ImportError, LocalModelError, SQLAlchemyError, EmbeddingError, OSError, ValueError,
        RuntimeError,
    ):
        await socket.send_json({"type": "error", "code": "unavailable"})


async def stop(task: asyncio.Task | None) -> None:
    if task is not None:
        task.cancel()
        with suppress(asyncio.CancelledError, WebSocketDisconnect, RuntimeError):
            await task


@router.websocket("/voice")
async def voice(socket: WebSocket) -> None:
    if (
        not VoiceSettings().voice_enabled
        or socket.headers.get("origin") not in socket.app.state.voice_origins
        or CONNECTIONS.locked()
    ):
        await socket.close(code=1008)
        return
    async with CONNECTIONS:
        await socket.accept()
        task = None
        try:
            async with asyncio.timeout(5):
                frame = await socket.receive_text()
                if len(frame) > 5000:
                    raise ValueError("Invalid voice handshake.")
                start = VoiceStart.model_validate_json(frame)
                user_id = await asyncio.to_thread(authorize, start.token)
                if user_id <= 0:
                    raise HTTPException(401)
            detector = await asyncio.to_thread(SileroDetector)
            segments = Segments(detector)
            await socket.send_json({"type": "ready"})
            started = perf_counter()
            async with asyncio.timeout(600):
                frames = 0
                speech_started = started
                while True:
                    async with asyncio.timeout(20):
                        packet = await socket.receive()
                    if packet["type"] == "websocket.disconnect":
                        return
                    pcm = packet.get("bytes")
                    frames += 1
                    if (
                        pcm is None or len(pcm) != FRAME_BYTES
                        or frames > 48 * (perf_counter() - started) + 100
                    ):
                        await socket.close(code=1008)
                        return
                    boundary = await asyncio.to_thread(segments.push, pcm)
                    if boundary.started:
                        await stop(task)
                        speech_started = perf_counter()
                        await socket.send_json({"type": "speech"})
                    if boundary.audio:
                        completed("voice.utterance", speech_started)
                        task = asyncio.create_task(
                            reply(socket, boundary.audio, start, user_id, perf_counter())
                        )
        except WebSocketDisconnect:
            return
        except (ValidationError, HTTPException, TimeoutError, ValueError):
            await socket.close(code=1008)
        except (ImportError, OSError, SQLAlchemyError, RuntimeError):
            await socket.close(code=1011)
        finally:
            await stop(task)
