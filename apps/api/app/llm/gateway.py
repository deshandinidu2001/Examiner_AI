import hashlib
import json
import logging
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from decimal import Decimal
from functools import cache
from time import perf_counter, time
from typing import TypeVar

from pydantic import BaseModel, Field, ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict
from redis import Redis
from redis.exceptions import RedisError
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.telemetry import timed
from app.exam.worker import QueueSettings
from app.llm.gemini import GeminiModel, GeminiSettings, GeminiStructuredLLM
from app.llm.local import LocalModelError, LocalStructuredLLM, token_usage
from app.models import LlmUsage
from app.services.auth import auth_engine

Response = TypeVar("Response", bound=BaseModel)
LOGGER = logging.getLogger("uvicorn.error")
ACTOR: ContextVar[int | None] = ContextVar("llm_actor", default=None)


class GatewaySettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    llm_ollama_host: str = "127.0.0.1"
    llm_ollama_port: int = Field(default=11434, ge=1, le=65535)
    llm_fallback_model: str = Field(default="", max_length=128)
    llm_requests_per_minute: int = Field(default=120, ge=1)
    llm_retries: int = Field(default=1, ge=0, le=2)
    llm_input_usd_per_million: Decimal | None = Field(default=None, ge=0)
    llm_output_usd_per_million: Decimal | None = Field(default=None, ge=0)


@contextmanager
def llm_actor(user_id: int | None) -> Iterator[None]:
    token = ACTOR.set(user_id)
    try:
        yield
    finally:
        ACTOR.reset(token)


def save_usage(usage: LlmUsage) -> None:
    try:
        with Session(auth_engine()) as db, db.begin():
            db.add(usage)
    except (SQLAlchemyError, ValidationError):
        LOGGER.warning("Model usage storage unavailable.")


class Gateway:
    def __init__(
        self,
        primary: LocalStructuredLLM | GeminiStructuredLLM,
        settings: GatewaySettings,
        redis: Redis,
        fallback: LocalStructuredLLM | None = None,
        record: Callable[[LlmUsage], None] = save_usage,
        *,
        provider_name: str = "ollama",
    ) -> None:
        self.primary = primary
        self.fallback = fallback
        self.settings = settings
        self.redis = redis
        self.record = record
        self.provider_name = provider_name

    def allow_request(self) -> None:
        key = f"examiner:llm:rate:{int(time()) // 60}"
        try:
            with self.redis.pipeline() as transaction:
                count, _ = transaction.incr(key).expire(key, 120).execute()
        except RedisError:
            LOGGER.warning("Model rate limiter unavailable.")
            raise LocalModelError("Model rate limiter unavailable.") from None
        if count > self.settings.llm_requests_per_minute:
            raise LocalModelError("Model request rate exceeded.")

    def request(
        self, system: str, text: str, schema: type[Response], *, max_output: int,
        jpeg: bytes | list[tuple[str, bytes]] | None = None,
    ) -> Response | None:
        # Cache only the allow/deny decision. Converted questions may include private text.
        key = None
        if jpeg is None and schema.__name__ == "ScopeCheck":
            body = json.dumps([
                self.provider_name, self.primary.model, schema.model_json_schema(),
                system, text, max_output,
            ], sort_keys=True)
            key = "examiner:llm:scope:" + hashlib.sha256(body.encode()).hexdigest()
            try:
                cached = self.redis.get(key)
                if cached:
                    return schema.model_validate_json(cached)
            except (RedisError, ValidationError):
                pass
        providers = [self.primary] * (1 + self.settings.llm_retries)
        if self.fallback:
            providers.append(self.fallback)
        for index, provider in enumerate(providers):
            self.allow_request()
            try:
                result = self.call(provider, system, text, schema, max_output, jpeg)
                break
            except LocalModelError:
                if index == len(providers) - 1:
                    raise
        if key and result is not None and not getattr(result, "sinhala_question", None):
            try:
                self.redis.set(key, result.model_dump_json(), ex=120)
            except RedisError:
                pass
        return result

    def call(
        self, provider: LocalStructuredLLM | GeminiStructuredLLM, system: str, text: str,
        schema: type[Response], max_output: int,
        jpeg: bytes | list[tuple[str, bytes]] | None = None,
    ) -> Response | None:
        marker = token_usage.set(None)
        start = perf_counter()
        try:
            with timed(f"llm.{schema.__name__}"):
                if jpeg is not None:
                    if not isinstance(provider, GeminiStructuredLLM):
                        raise LocalModelError("An image requires a Gemini model.")
                    return provider.request(system, text, schema, max_output=max_output, jpeg=jpeg)
                return provider.request(system, text, schema, max_output=max_output)
        finally:
            counts = token_usage.get()
            token_usage.reset(marker)
            if counts is not None:
                input_rate = self.settings.llm_input_usd_per_million
                output_rate = self.settings.llm_output_usd_per_million
                cost = None
                if provider is self.primary and input_rate is not None and output_rate is not None:
                    cost = (counts[0] * input_rate + counts[1] * output_rate) / 1_000_000
                self.record(LlmUsage(
                    user_id=ACTOR.get(), provider=self.provider_name, model=provider.model,
                    operation=schema.__name__, input_tokens=counts[0], output_tokens=counts[1],
                    latency_ms=round((perf_counter() - start) * 1000), cost_usd=cost,
                ))


@cache
def gateway_redis() -> Redis:
    queue = QueueSettings()
    options = {"socket_connect_timeout": 0.5, "socket_timeout": 1}
    if queue.redis_url:
        return Redis.from_url(queue.redis_url.get_secret_value(), **options)
    return Redis(host=queue.redis_host, port=queue.redis_port, **options)


@cache
def gateway(model: str) -> Gateway:
    settings = GatewaySettings()
    primary = LocalStructuredLLM(model, settings.llm_ollama_host, settings.llm_ollama_port)
    fallback = (
        LocalStructuredLLM(settings.llm_fallback_model, primary.host, primary.port)
        if settings.llm_fallback_model and settings.llm_fallback_model != model else None
    )
    return Gateway(primary, settings, gateway_redis(), fallback)


@cache
def gemini_gateway(model: GeminiModel) -> Gateway:
    provider = GeminiStructuredLLM(model, GeminiSettings().gemini_api_key)
    settings = GatewaySettings(llm_input_usd_per_million=None, llm_output_usd_per_million=None)
    return Gateway(provider, settings, gateway_redis(), provider_name="gemini")
