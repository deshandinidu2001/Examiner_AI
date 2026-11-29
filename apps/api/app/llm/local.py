import json
from contextvars import ContextVar
from http.client import HTTPConnection, HTTPException, HTTPResponse
from typing import TypeVar

from pydantic import BaseModel, ValidationError

Response = TypeVar("Response", bound=BaseModel)
token_usage: ContextVar[tuple[int, int] | None] = ContextVar("token_usage", default=None)
stream_transport: ContextVar[bool] = ContextVar("stream_transport", default=False)


def read_stream(response: HTTPResponse) -> dict:
    pieces = []
    received = 0
    while line := response.readline(1_000_001):
        received += len(line)
        if received > 1_000_000:
            raise LocalModelError("Ollama produced too much structured output.")
        item = json.loads(line)
        if not isinstance(item, dict) or item.get("error"):
            raise LocalModelError("Ollama could not finish its stream.")
        message = item.get("message")
        if isinstance(message, dict) and isinstance(message.get("content"), str):
            pieces.append(message["content"])
        if item.get("done") is True:
            return {**item, "message": {"content": "".join(pieces)}}
    raise LocalModelError("Ollama ended its stream early.")


class LocalModelError(Exception):
    """The local structured-output request could not complete."""


class LocalStructuredLLM:
    def __init__(self, model: str, host: str = "127.0.0.1", port: int = 11434) -> None:
        self.model = model
        self.host = host
        self.port = port

    def request(
        self, system: str, text: str, schema: type[Response], *, max_output: int
    ) -> Response | None:
        payload = {
            "model": self.model,
            "stream": stream_transport.get(),
            "think": False,
            "format": schema.model_json_schema(),
            "options": {"temperature": 0, "num_ctx": 4096, "num_predict": max_output},
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": text},
            ],
        }
        connection = HTTPConnection(self.host, self.port, timeout=90)
        try:
            connection.request(
                "POST", "/api/chat", json.dumps(payload), {"Content-Type": "application/json"}
            )
            response = connection.getresponse()
            if response.status != 200:
                raise LocalModelError(f"Local Ollama returned HTTP {response.status}.")
            answer = (
                read_stream(response) if stream_transport.get()
                else json.loads(response.read(1_000_000))
            )
            if not isinstance(answer, dict):
                return None
            tokens = answer.get("prompt_eval_count"), answer.get("eval_count")
            if all(type(count) is int and count >= 0 for count in tokens):
                token_usage.set(tokens)
        except (OSError, HTTPException, ValueError) as exc:
            raise LocalModelError("Could not read a response from local Ollama.") from exc
        finally:
            connection.close()
        try:
            return schema.model_validate_json(answer["message"]["content"])
        except (KeyError, TypeError, ValidationError):
            return None
