from functools import cache
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from app.llm.local import LocalModelError, LocalStructuredLLM
from app.llm.provider import StructuredLLM
from app.routers.exam import Store
from app.routers.study import StudySettings
from app.services.auth import consume_usage
from app.services.practice import (
    DraftRejected,
    GeneratedQuestion,
    GenerationInput,
    generate_question,
)

router = APIRouter()


@cache
def generator() -> StructuredLLM:
    return LocalStructuredLLM(StudySettings().study_ollama_model)


@router.post("/practice/generate", dependencies=[Depends(consume_usage)])
def create_generated_question(
    payload: GenerationInput,
    engine: Store,
    model: Annotated[StructuredLLM, Depends(generator)],
) -> GeneratedQuestion:
    try:
        return generate_question(engine, payload, model)
    except DraftRejected as exc:
        raise HTTPException(422, str(exc)) from exc
    except LocalModelError as exc:
        raise HTTPException(503, "Question generation is unavailable.") from exc
