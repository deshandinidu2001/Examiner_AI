import json
from http.client import HTTPConnection, HTTPException
from typing import TypeVar

from pydantic import BaseModel, ValidationError

Response = TypeVar("Response", bound=BaseModel)


class LocalModelError(Exception):
    """The local structured-output request could not complete."""


class LocalStructuredLLM:
    def __init__(self, model: str) -> None:
        self.model = model

    def request(
        self, system: str, text: str, schema: type[Response], *, max_output: int
    ) -> Response | None:
        payload = {
            "model": self.model,
            "stream": False,
            "think": False,
            "format": schema.model_json_schema(),
            "options": {"temperature": 0, "num_ctx": 4096, "num_predict": max_output},
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": text},
            ],
        }
        connection = HTTPConnection("127.0.0.1", 11434, timeout=90)
        try:
            connection.request(
                "POST", "/api/chat", json.dumps(payload), {"Content-Type": "application/json"}
            )
            response = connection.getresponse()
            if response.status != 200:
                raise LocalModelError(f"Local Ollama returned HTTP {response.status}.")
            answer = json.loads(response.read(1_000_000))
        except (OSError, HTTPException, ValueError) as exc:
            raise LocalModelError("Could not read a response from local Ollama.") from exc
        finally:
            connection.close()
        try:
            return schema.model_validate_json(answer["message"]["content"])
        except (KeyError, TypeError, ValidationError):
            return None
