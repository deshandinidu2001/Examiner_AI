from typing import Protocol, TypeVar

from pydantic import BaseModel

Response = TypeVar("Response", bound=BaseModel)


class StructuredLLM(Protocol):
    def request(
        self, system: str, text: str, schema: type[Response], *, max_output: int
    ) -> Response | None: ...
