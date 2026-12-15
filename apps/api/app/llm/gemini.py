import json
import re
from base64 import b64encode
from http.client import HTTPException, HTTPSConnection
from typing import Literal

from pydantic import Field, SecretStr, ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.llm.local import LocalModelError, token_usage
from app.llm.provider import Response

GeminiModel = Literal["gemini-3.1-flash-lite", "gemini-3.5-flash-lite", "gemini-3.8-flash"]
ModelChoice = Literal["local", GeminiModel]
GEMINI_MODELS: dict[GeminiModel, str] = {
    "gemini-3.1-flash-lite": "Gemini 3.1 Flash-Lite",
    "gemini-3.5-flash-lite": "Gemini 3.5 Flash-Lite",
    "gemini-3.8-flash": "Gemini 3.8 Flash",
}


class GeminiError(LocalModelError):
    """A Gemini request could not be completed."""


class GeminiSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", hide_input_in_errors=True)
    gemini_api_key: SecretStr = SecretStr("")
    gemini_mcq_model: str = Field(default="gemini-3.1-flash-lite", pattern=r"^gemini-[a-z0-9.-]+$")
    gemini_study_model: GeminiModel = "gemini-3.5-flash-lite"

    @property
    def configured(self) -> bool:
        return bool(self.gemini_api_key.get_secret_value().strip())


class GeminiStructuredLLM:
    def __init__(self, model: str, key: SecretStr) -> None:
        if not key.get_secret_value().strip():
            raise GeminiError("Set GEMINI_API_KEY in .env before using Gemini.")
        if re.fullmatch(r"gemini-[a-z0-9.-]+", model) is None:
            raise GeminiError("The Gemini model is invalid.")
        self.model = model
        self.key = key

    def request(
        self, system: str, text: str, schema: type[Response], *, max_output: int,
        jpeg: bytes | list[tuple[str, bytes]] | None = None,
    ) -> Response | None:
        config = {
            "responseMimeType": "application/json",
            "responseJsonSchema": schema.model_json_schema(),
            "maxOutputTokens": max(max_output, 128),
        }
        if self.model in GEMINI_MODELS:
            flash_lite = self.model.endswith("-flash-lite")
            config["thinkingConfig"] = {"thinkingLevel": "MINIMAL" if flash_lite else "LOW"}
            if not flash_lite:
                config["maxOutputTokens"] = max_output + 1024
        parts = [{"text": text}]
        attachments = jpeg if isinstance(jpeg, list) else [("", jpeg)] if jpeg else []
        for label, image in attachments:
            if label:
                parts.append({"text": label})
            parts.append({"inlineData": {
                "mimeType": "image/jpeg", "data": b64encode(image).decode("ascii"),
            }})
        payload = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": parts}],
            "generationConfig": config,
        }
        connection = HTTPSConnection("generativelanguage.googleapis.com", timeout=45)
        try:
            connection.request(
                "POST", f"/v1beta/models/{self.model}:generateContent",
                json.dumps(payload, ensure_ascii=False).encode("utf-8"), {
                    "Content-Type": "application/json",
                    "x-goog-api-key": self.key.get_secret_value().strip(),
                },
            )
            reply = connection.getresponse()
            if reply.status != 200:
                raise GeminiError(f"Gemini returned HTTP {reply.status}.")
            response = json.loads(reply.read(1_000_000))
        except (OSError, HTTPException, ValueError) as exc:
            raise GeminiError("Gemini could not reach the provider or read its response.") from exc
        finally:
            connection.close()
        if not isinstance(response, dict):
            return None
        usage = response.get("usageMetadata")
        if isinstance(usage, dict):
            counts = (
                usage.get("promptTokenCount"),
                usage.get("candidatesTokenCount", 0),
                usage.get("thoughtsTokenCount", 0),
            )
            if all(type(count) is int and count >= 0 for count in counts):
                token_usage.set((counts[0], counts[1] + counts[2]))
        try:
            candidate = response["candidates"][0]
            if candidate.get("finishReason", "STOP") != "STOP":
                return None
            parts = candidate["content"]["parts"]
            output = "".join(part.get("text", "") for part in parts if not part.get("thought"))
            return schema.model_validate_json(output)
        except (AttributeError, IndexError, KeyError, TypeError, ValidationError):
            return None
