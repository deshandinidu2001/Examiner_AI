from collections.abc import Iterator
from typing import Annotated

import regex
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from langgraph.errors import GraphRecursionError
from sqlalchemy.exc import SQLAlchemyError

from app.agent.tools import TutoringTools
from app.agent.tutor import Tutor, TutorRequest
from app.grading.essay import GradingUnavailable
from app.guardrails.policy import has_sinhala
from app.ingest.bge_m3 import EmbeddingError
from app.llm.gateway import llm_actor
from app.llm.local import LocalModelError
from app.llm.provider import StructuredLLM
from app.models import User
from app.routers.exam import Store
from app.routers.practice import generator
from app.routers.study import choose_model, event
from app.services.auth import consume_usage
from app.services.practice import DraftRejected

router = APIRouter()


def events(tutor: Tutor, request: TutorRequest, user_id: int | None = None) -> Iterator[str]:
    yield event("status", {"state": "planning"})
    state = None
    count = 0
    try:
        updates = iter(tutor.updates(request))
        while True:
            with llm_actor(user_id):
                update = next(updates, None)
            if update is None:
                break
            state = update
            if len(state["seen"]) > count:
                count = len(state["seen"])
                yield event("tool", {"name": state["seen"][-1]})
    except (
        HTTPException,
        DraftRejected,
        GradingUnavailable,
        LocalModelError,
        EmbeddingError,
        SQLAlchemyError,
        OSError,
        GraphRecursionError,
    ):
        yield event("error", {"message": "The tutor could not complete that request."})
        return
    observations = state["observations"] if state else []
    resolved = state["request"] if state else request
    language = resolved.language or ("si" if has_sinhala(request.question) else "en")
    if observations:
        text = "\n\n".join(item.text for item in observations)
        citations = {
            citation.chunk_id: citation.model_dump(mode="json")
            for item in observations
            for citation in item.citations
        }
    else:
        text = "මම දන්නේ නැහැ." if language == "si" else "I don't know."
        citations = {}
    yield event("citations", {"items": list(citations.values())})
    units = regex.findall(r"\X", text)
    for index in range(0, len(units), 28):
        yield event("delta", {"text": "".join(units[index : index + 28])})
    yield event("done", {"language": language, "refused": not observations})


@router.post("/agent/chat", response_class=StreamingResponse)
def chat(
    request: TutorRequest,
    engine: Store,
    user: Annotated[User, Depends(consume_usage)],
    model: Annotated[StructuredLLM, Depends(generator)],
) -> StreamingResponse:
    model = choose_model(request.model, model)
    return StreamingResponse(
        events(Tutor(model, TutoringTools(engine, user.id, model)), request, user.id),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )
