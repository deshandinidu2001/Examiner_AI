import json
from unittest.mock import patch

from pydantic import SecretStr

from app.ingest.mcq_gemini import GeminiMcqLLM, GeminiSettings


def test_gemini_copies_sinhala_choices_and_sends_key_in_header() -> None:
    client = GeminiMcqLLM(GeminiSettings(gemini_api_key=SecretStr("offline-test-key")))
    stem = "ජලය ගබඩා කරන්නේ කෙසේද?"
    result = {
        "stem": stem, "options": [
            {"label": str(number), "text": text}
            for number, text in enumerate(("ටැංකිය", "පුටුව", "පොත", "කොඩිය"), 1)
        ],
    }
    with patch("app.ingest.mcq_gemini.HTTPSConnection") as connect:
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
        assert "offline-test-key" not in path + payload
        assert json.loads(payload)["contents"][0]["parts"][0]["text"] == stem
        transport.close.assert_called_once()
