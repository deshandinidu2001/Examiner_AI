from unittest.mock import MagicMock

from app.guardrails.policy import ScopeCheck
from app.llm.gateway import Gateway, GatewaySettings, llm_actor
from app.llm.local import LocalModelError, token_usage
from scripts.report_latency import report


def test_gateway_retries_falls_back_and_caches_scope_without_prompt() -> None:
    primary = MagicMock(model="first")
    primary.request.side_effect = LocalModelError("offline")
    fallback = MagicMock(model="second")

    def reply(*args: object, **kwargs: object) -> ScopeCheck:
        token_usage.set((20, 4))
        return ScopeCheck.model_validate({"allowed": True})

    fallback.request.side_effect = reply
    redis = MagicMock()
    redis.get.return_value = None
    transaction = redis.pipeline.return_value.__enter__.return_value
    transaction.incr.return_value.expire.return_value.execute.return_value = (1, True)
    records = []
    client = Gateway(primary, GatewaySettings(), redis, fallback, record=records.append)
    with llm_actor(17):
        response = client.request("scope", "ජලය ගැන කියන්න", ScopeCheck, max_output=32)
    assert response is not None
    assert primary.request.call_count == 2
    assert fallback.request.call_count == 1
    assert records[0].user_id == 17
    assert records[0].input_tokens == 20
    assert records[0].cost_usd is None
    key, body = redis.set.call_args.args
    assert "ජලය" not in key + body
    redis.get.return_value = body
    assert client.request("scope", "ජලය ගැන කියන්න", ScopeCheck, max_output=32) == response
    assert fallback.request.call_count == 1


def test_report_uses_observed_samples() -> None:
    rows = [
        f'INFO: {{"event": "latency", "stage": "study.embed", "latency_ms": {time}}}'
        for time in range(1, 21)
    ]
    assert report(["Uvicorn starting", *rows]) == {
        "study.embed": {"count": 20, "p50_ms": 10.5, "p95_ms": 19.0}
    }


def test_scope_conversion_is_not_written_to_the_cache() -> None:
    result = ScopeCheck(allowed=True, sinhala_question="වැසි ජලය යනු කුමක්ද?")
    primary = MagicMock(model="fixture")
    primary.request.return_value = result
    redis = MagicMock()
    redis.get.return_value = None
    transaction = redis.pipeline.return_value.__enter__.return_value
    transaction.incr.return_value.expire.return_value.execute.return_value = (1, True)
    gateway = Gateway(primary, GatewaySettings(), redis)
    example = "wesi jalaya kiyanne mokakda?"
    assert gateway.request("scope", example, ScopeCheck, max_output=50) == result
    redis.set.assert_not_called()
