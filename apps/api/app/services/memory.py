import logging
from collections.abc import Sequence
from functools import cache
from uuid import UUID

from pydantic import BaseModel, Field, ValidationError
from redis import Redis
from redis.exceptions import RedisError, WatchError

from app.exam.worker import QueueSettings
from app.guardrails.policy import redact
from app.ingest.textbook_chunks import grapheme_boundaries, grapheme_floor
from app.schemas.study import Citation

LOGGER = logging.getLogger("uvicorn.error")
TTL = 3600


class Turn(BaseModel):
    question: str
    answer: str
    citations: list[Citation] = Field(default_factory=list)


class ConversationState(BaseModel):
    summary: str = ""
    turns: list[Turn] = Field(default_factory=list)


def truncate(value: str, size: int) -> str:
    return value[: grapheme_floor(grapheme_boundaries(value), size)]


def key_for(user_id: int, identifier: UUID) -> str:
    return f"examiner:study:{user_id}:{identifier.hex}"


def decode(raw: bytes | None) -> ConversationState:
    try:
        return ConversationState.model_validate_json(raw) if raw else ConversationState()
    except ValidationError:
        return ConversationState()


class ConversationMemory:
    def __init__(self, client: Redis) -> None:
        self.client = client

    def read(self, user_id: int, identifier: UUID) -> ConversationState:
        try:
            return decode(self.client.get(key_for(user_id, identifier)))
        except RedisError:
            return ConversationState()

    def append(
        self, user_id: int, identifier: UUID, question: str, answer: str,
        citations: Sequence[Citation] = (),
    ) -> None:
        key = key_for(user_id, identifier)
        turn = Turn(
            question=truncate(redact(question), 700), answer=truncate(redact(answer), 900),
            citations=list(citations),
        )
        try:
            for _ in range(3):
                try:
                    with self.client.pipeline() as operation:
                        operation.watch(key)
                        state = decode(operation.get(key))
                        state.turns.append(turn)
                        if len(state.turns) > 4:
                            first = state.turns.pop(0)
                            state.summary = truncate(
                                f"{first.question}\n{first.answer}\n{state.summary}", 1200
                            )
                        operation.multi()
                        operation.set(key, state.model_dump_json(), ex=TTL)
                        operation.execute()
                    return
                except WatchError:
                    continue
        except RedisError:
            LOGGER.info("Study conversation storage unavailable.")


@cache
def conversation_memory() -> ConversationMemory:
    settings = QueueSettings()
    if settings.redis_url:
        client = Redis.from_url(
            settings.redis_url.get_secret_value(),
            socket_connect_timeout=0.5,
            socket_timeout=1,
        )
    else:
        client = Redis(
            host=settings.redis_host,
            port=settings.redis_port,
            socket_connect_timeout=0.5,
            socket_timeout=1,
        )
    return ConversationMemory(client)
