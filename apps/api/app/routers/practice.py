from functools import cache
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from app.llm.gateway import gateway, llm_actor
from app.llm.local import LocalModelError
from app.llm.provider import StructuredLLM
from app.models import User
from app.routers.exam import Store
from app.routers.study import StudySettings, choose_model
from app.services.auth import consume_usage
from app.services.demo import DemoModel, enabled
from app.services.model_mcqs import Ready, Request, generate
from app.services.practice import (
    DraftRejected,
    GeneratedQuestion,
    GenerationInput,
    generate_question,
)

router = APIRouter()


@cache
def generator() -> StructuredLLM:
    if enabled():
        return DemoModel()
    return gateway(StudySettings().study_ollama_model)


@router.post("/practice/generate")
def create_generated_question(
    payload: GenerationInput,
    engine: Store,
    model: Annotated[StructuredLLM, Depends(generator)],
    user: Annotated[User, Depends(consume_usage)],
) -> GeneratedQuestion:
    try:
        with llm_actor(user.id):
            return generate_question(engine, payload, choose_model(payload.model, model))
    except DraftRejected as exc:
        raise HTTPException(422, str(exc)) from exc
    except LocalModelError as exc:
        raise HTTPException(503, "Question generation is unavailable.") from exc
@router.post("/practice/mcqs")
def model_mcqs(
    payload: Request,
    engine: Store,
    model: Annotated[StructuredLLM, Depends(generator)],
    user: Annotated[User, Depends(consume_usage)],
) -> Ready:
    try:
        with llm_actor(user.id):
            return generate(engine, payload, choose_model(payload.model, model))
    except LocalModelError as exc:
        raise HTTPException(503, "Check Gemini availability and quota.") from exc
