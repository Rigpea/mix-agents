## Operations checklist (distilled, in our own words, from the Google SRE Workbook chapters "Implementing SLOs" and "Alerting on SLOs" (CC BY-NC-ND 4.0: summarised, not vendored); OpenTelemetry docs: Python getting started, instrumentation, HTTP semantic conventions (CC BY 4.0); Twelve-Factor IX and XI)

Health and lifecycle
- MUST expose `GET /health` (liveness: process is up, no dependencies) and `GET /ready` (readiness: database and required backing services reachable, migrations applied); both unauthenticated, both excluded from auth middleware and from SLI counts.
- MUST shut down gracefully on SIGTERM: stop accepting, finish in-flight requests within a deadline, close pools, return queued jobs. MUST start fast (no heavy work at import time).
- Configuration MUST come from the environment with safe defaults (`pydantic-settings`): timeouts, pool sizes, log level, OTLP endpoint; a missing required value fails startup with a clear message.

Timeouts and retries
- Every outbound call (HTTP, database, queue) MUST have an explicit timeout; no library default, no infinite wait.
- Retries only for idempotent operations or with an idempotency key; exponential backoff with jitter and a cap on attempts; MUST NOT retry on 4xx except 429 (honour `Retry-After`).
- Apply back pressure under overload: bounded queues and worker pools; reject with 503 + `Retry-After` rather than queue without bound.

Structured logging
- MUST log JSON lines to stdout with at least: UTC timestamp, level, logger, message, `request_id`, `trace_id`/`span_id` when tracing is on, route, status, duration_ms; one request summary line per request (access log) plus event lines for errors and security events.
- MUST NOT log secrets, tokens, passwords, authorization headers or full request bodies; truncate and escape user-controlled strings.

OpenTelemetry (the packages by name)
- Install `opentelemetry-distro` and `opentelemetry-exporter-otlp`; run `opentelemetry-bootstrap -a install` to pull the instrumentations the environment needs; run with `opentelemetry-instrument uvicorn app.main:app ...` and configure through `OTEL_SERVICE_NAME`, `OTEL_TRACES_EXPORTER`, `OTEL_METRICS_EXPORTER`, `OTEL_LOGS_EXPORTER`, `OTEL_EXPORTER_OTLP_ENDPOINT` (zero-code), or instrument in code with `opentelemetry-instrumentation-fastapi` (`FastAPIInstrumentor.instrument_app(app)`), `opentelemetry-instrumentation-sqlalchemy` (`SQLAlchemyInstrumentor().instrument(engine=engine)`), `opentelemetry-instrumentation-httpx`, `opentelemetry-instrumentation-logging` (injects trace ids into log records).
- Custom spans: `tracer = trace.get_tracer("app.module")`; `with tracer.start_as_current_span("operation") as span: span.set_attribute("order.id", id)`. Metrics: `meter = metrics.get_meter("app.module")`; `counter = meter.create_counter("orders.created")`; `counter.add(1, {"plan": plan})`.
- HTTP server spans MUST follow the semantic conventions: name `"{http.request.method} {http.route}"` (never the raw URL); attributes `http.request.method`, `url.path`, `url.scheme` (required), `http.response.status_code`, `http.route`, `server.address`/`server.port`, `error.type` when applicable; span status set to Error only for 5xx on the server side (4xx leaves it unset). The FastAPI instrumentation does this; custom middleware MUST NOT break it.
- Propagate context: accept and emit W3C `traceparent`; carry the request id as a span attribute and log field so a log line, a trace and an error can be joined.

SLIs, SLOs and error budgets (SRE Workbook, summarised)
- An SLI is a ratio of good events to total events, measured as close to the user as possible (load balancer or server access logs rather than inside the app). For a request/response service expose at least: availability = non-5xx responses / all responses; latency = responses faster than a threshold / all responses (pick one or two thresholds, e.g. 300 ms and 1 s, per endpoint class). Health probes excluded.
- An SLO is a target for an SLI over a window (typically 28 days), set with the product owner and never 100%; start with one service and one SLI, round the target down to a number you can defend.
- Error budget = 1 - SLO over the window (99.9% over 28 days = 40 minutes of total unavailability or 0.1% failed requests). While budget remains, ship; when it is spent, stop feature releases and fix reliability. Compare incidents by budget consumed.
- Alert on burn rate, not raw thresholds: burn rate 1 spends the whole budget exactly at the end of the window. Page on fast burns with two windows (long/short): 14.4x over 1 h with a 5 min confirmation (2% of budget), 6x over 6 h with 30 min (5%); ticket on 1x over 3 days with 6 h (10%). Short windows confirm the burn is still happening and reset quickly. A good alert has high precision (few false pages), high recall (misses no significant burn), short detection time and short reset time.
- Expose the SLI counters as metrics (`http.server.request.duration` histogram from the FastAPI instrumentation is enough to derive both availability and latency SLIs); document the SLO and the alert rules in `docs/operations.md` or the ADR that introduces the service.

Reviewer quick scan (MATERIAL unless noted): outbound call without timeout; retry on non-idempotent POST without a key; blocking startup work; secrets or tokens in a log statement; `print` instead of the logger (minor); health endpoint behind auth; span or log lines without the request id (minor); SLO documented as 100%.
