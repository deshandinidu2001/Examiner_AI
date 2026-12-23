from collections.abc import Iterator
from functools import cache
from pathlib import Path
from typing import Annotated, Literal
from uuid import UUID

import regex
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import Field, ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import create_engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.telemetry import timed
from app.db.config import DatabaseSettings
from app.guardrails.policy import StudyPolicy
from app.ingest.bge_m3 import BgeM3, EmbeddingError
from app.llm.gateway import gateway, gemini_gateway, llm_actor
from app.llm.gemini import GEMINI_MODELS, GeminiSettings, ModelChoice
from app.llm.local import LocalModelError
from app.llm.provider import StructuredLLM
from app.models import User
from app.retrieval.rerank import BgeReranker
from app.retrieval.search import HybridRetriever
from app.routers.exam import Actor, Store
from app.schemas.study import AskRequest, StudyModelOption, StudyModels
from app.services.auth import consume_usage, current_user
from app.services.demo import DemoModel, DemoSearch, enabled
from app.services.learning import published_lesson
from app.services.memory import ConversationMemory, ConversationState, conversation_memory
from app.services.study import StudyService

router = APIRouter()


class StudySettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", hide_input_in_errors=True)
    study_ollama_model: str = "qwen3:4b"
    study_embedding_device: Literal["auto", "cpu", "cuda"] = "auto"
    study_reranker_device: Literal["auto", "cpu", "cuda"] = "auto"
    study_minimum_relevance: float = Field(default=0.45, ge=0, le=1)
    study_models_dir: Path = Path("models")


@cache
def study_service() -> StudyService:
    if enabled():
        model = DemoModel()
        engine = create_engine(DatabaseSettings().url(), hide_parameters=True)
        return StudyService(DemoSearch(engine), model, policy=StudyPolicy(model))
    try:
        options = StudySettings()
        database = DatabaseSettings()
        embedder = BgeM3(options.study_models_dir / "bge-m3", options.study_embedding_device)
    except (ValidationError, EmbeddingError, OSError) as exc:
        raise HTTPException(503, "Study models or database settings are unavailable.") from exc
    reranker = BgeReranker(
        options.study_models_dir / "bge-reranker-v2-m3", options.study_reranker_device
    )
    retriever = HybridRetriever(
        create_engine(database.url(), hide_parameters=True), embedder, reranker
    )
    client = gateway(options.study_ollama_model)
    return StudyService(
        retriever, client, options.study_minimum_relevance, StudyPolicy(client),
        translate_english=True,
    )


def study_model_choices() -> tuple[GeminiSettings, ModelChoice]:
    settings = GeminiSettings()
    default = settings.gemini_study_model if settings.configured and not enabled() else "local"
    return settings, default


def choose_model(requested: ModelChoice | None, local: StructuredLLM) -> StructuredLLM:
    settings, default = study_model_choices()
    model = requested or default
    if model == "local":
        return local
    if not settings.configured or enabled():
        raise HTTPException(503, "Gemini is unavailable. Configure GEMINI_API_KEY in .env.")
    return gemini_gateway(model)


@router.get("/study/models")
def available_models(user: Actor) -> StudyModels:
    settings, default = study_model_choices()
    available = settings.configured and not enabled()
    return StudyModels(
        default=default,
        models=[
            StudyModelOption(id="local", name="Local (Ollama)", available=True),
            *(StudyModelOption(id=model, name=name, available=available)
              for model, name in GEMINI_MODELS.items()),
        ],
    )


def event(name: str, data: object) -> str:
    import json

    return f"event: {name}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def study_events(
    service: StudyService,
    request: AskRequest,
    memory: ConversationMemory | None = None,
    user_id: int | None = None,
) -> Iterator[str]:
    yield event("status", {"state": "searching"})
    try:
        history = None
        identifier = request.conversation_id
        if memory and identifier and user_id is not None:
            stored = memory.read(user_id, identifier)
            if stored.turns or stored.summary:
                history = stored.model_dump(exclude={"turns": {"__all__": {"citations"}}})
        with llm_actor(user_id), timed("study.answer"):
            result = service.answer(request, history)
        if memory and identifier and user_id is not None and not result.refused:
            memory.append(user_id, identifier, request.question, result.answer, result.citations)
    except (SQLAlchemyError, EmbeddingError, LocalModelError, OSError, ValueError, RuntimeError):
        yield event("error", {"message": "The study service is temporarily unavailable."})
        return
    yield event("citations", {"items": [item.model_dump(mode="json") for item in result.citations]})
    graphemes = regex.findall(r"\X", result.answer)
    for start in range(0, len(graphemes), 28):
        yield event("delta", {"text": "".join(graphemes[start : start + 28])})
    yield event("done", {"language": result.language, "refused": result.refused})


@router.get("/study/history/{conversation_id}")
def study_history(
    conversation_id: UUID,
    user: Annotated[User, Depends(current_user)],
    memory: Annotated[ConversationMemory, Depends(conversation_memory)],
) -> ConversationState:
    return memory.read(user.id, conversation_id)


@router.post("/ask", response_class=StreamingResponse)
def ask(
    request: AskRequest,
    service: Annotated[StudyService, Depends(study_service)],
    user: Annotated[User, Depends(consume_usage)],
    memory: Annotated[ConversationMemory, Depends(conversation_memory)],
    engine: Store,
) -> StreamingResponse:
    if request.lesson_id is not None:
        with Session(engine) as db:
            lesson = published_lesson(db, request.lesson_id)
            request._lesson_scope = lesson.document_id, lesson.chapter, lesson.source_sha256
    requested_model = request.model or ("local" if request.lesson_id else None)
    model = choose_model(requested_model, service.llm)
    if model is not service.llm:
        service = service.with_model(model)
    return StreamingResponse(
        study_events(service, request, memory, user.id),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )
