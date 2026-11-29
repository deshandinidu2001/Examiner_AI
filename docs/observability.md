# Runtime observability

The API logs JSON timing records for textbook embedding, retrieval, reranking, study
generation, and each structured model call. Save the API log to an ignored file such
as `output/api.log` and run `python scripts/report_latency.py output/api.log` for
sample counts, median and nearest-rank p95 in milliseconds. Set
`EXAMINER_TRACE_CONSOLE=1` in the process environment to export OpenTelemetry spans.
[OpenTelemetry instrumentation](https://opentelemetry.io/docs/languages/python/instrumentation/)

`llm_usage` records provider-supplied token counts, model, operation, latency and
the authenticated account when available. Set both `LLM_INPUT_USD_PER_MILLION`
and `LLM_OUTPUT_USD_PER_MILLION` to estimate the primary model cost. Unknown
costs stay SQL NULL. Counts are stored when the provider supplies them. Prompts
and answers stay out of the usage table, traces and logs.

Redis enforces `LLM_REQUESTS_PER_MINUTE` across API replicas and counts retries.
The existing account quota still applies. During a Redis outage the gateway
returns a temporary service error. The two-minute scope cache stores a prompt hash
and a Boolean decision. Other model responses bypass the cache.
`LLM_RETRIES` controls transport retries and `LLM_FALLBACK_MODEL` selects an optional
Ollama model. Schema-invalid results continue through each caller's existing validation.
