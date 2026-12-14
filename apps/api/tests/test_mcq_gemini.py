import json
from unittest.mock import patch

from pydantic import SecretStr

from app.guardrails.policy import ScopeCheck
from app.ingest.mcq_gemini import GeminiMcqLLM
from app.llm.gemini import GeminiSettings, GeminiStructuredLLM


def test_gemini_copies_sinhala_choices_and_sends_key_in_header() -> None:
    client = GeminiMcqLLM(GeminiSettings(gemini_api_key=SecretStr("offline-test-key")))
    stem = "ජලය ගබඩා කරන්නේ කෙසේද?"
    result = {
        "stem": stem, "options": [
            {"label": str(number), "text": text}
            for number, text in enumerate(("ටැංකිය", "පුටුව", "පොත", "කොඩිය"), 1)
        ],
    }
    with patch("app.llm.gemini.HTTPSConnection") as connect:
        transport = connect.return_value
        reply = transport.getresponse.return_value
        reply.status = 200
        reply.read.return_value = json.dumps({
            "candidates": [{"content": {"parts": [{"text": json.dumps(result)}]}}],
        }).encode()
        parsed = client.parse(stem, 4)
        assert parsed and parsed.stem == stem
        _, path, payload, headers = transport.request.call_args.args
        assert headers["x-goog-api-key"] == "offline-test-key"
        assert "offline-test-key" not in path + payload.decode()
        assert json.loads(payload)["contents"][0]["parts"][0]["text"] == stem
        transport.close.assert_called_once()


def test_study_gemini_uses_the_selected_model_and_checks_structured_responses() -> None:
    model = GeminiStructuredLLM("gemini-3.8-flash", SecretStr("offline-test-key"))
    with patch("app.llm.gemini.HTTPSConnection") as connect:
        transport = connect.return_value
        reply = transport.getresponse.return_value
        reply.status = 200
        candidate = {"content": {"parts": [
            {"thought": True, "text": "ignored"},
            {"text": '{"allowed": true}'},
        ]}, "finishReason": "STOP"}
        reply.read.return_value = json.dumps({"candidates": [candidate]}).encode()
        assert model.request(
            "Check scope", "ජලය", ScopeCheck, max_output=45, jpeg=b"image",
        ) == ScopeCheck(
            allowed=True
        )
        _, path, payload, _ = transport.request.call_args.args
        assert path == "/v1beta/models/gemini-3.8-flash:generateContent"
        config = json.loads(payload)["generationConfig"]
        assert config["responseJsonSchema"]["properties"]["allowed"]["type"] == "boolean"
        assert config["thinkingConfig"]["thinkingLevel"] == "LOW"
        assert json.loads(payload)["contents"][0]["parts"][1]["inlineData"] == {
            "mimeType": "image/jpeg", "data": "aW1hZ2U=",
        }
        candidate["finishReason"] = "MAX_TOKENS"
        reply.read.return_value = json.dumps({"candidates": [candidate]}).encode()
        assert model.request("Check scope", "ජලය", ScopeCheck, max_output=45) is None
