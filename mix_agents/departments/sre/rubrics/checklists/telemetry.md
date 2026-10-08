## Telemetry checklist (distilled from OpenTelemetry semantic conventions: general trace, HTTP spans/metrics, database spans, exceptions (Apache-2.0, vendored at 68e89181); opentelemetry.io Python getting-started / instrumentation / exporters / propagation (CC BY 4.0); Prometheus "Instrumentation" and "Metric and label naming" (Apache-2.0); Twelve-Factor XI. Fleet-only rules are marked [fleet].)

Correlation (the one rule everything else depends on)
- MUST attach one request id to every inbound request (echo `X-Request-Id` or mint a uuid4), carry it into every log line, every span attribute (`mix.request_id` [fleet]) and every downstream call header; the fleet's own task id and objective id travel the same way (`mix.task_id`, `mix.objective_id`) so a log line, a trace and a task row join on one key [fleet].
- MUST propagate W3C `traceparent`/`tracestate` on every outbound HTTP call and accept them on inbound (the FastAPI, httpx and requests instrumentations do this; custom middleware MUST NOT strip them). Baggage is for low-cardinality context only; never secrets.
- MUST log the `trace_id` and `span_id` of the active span in every record (`opentelemetry-instrumentation-logging` injects them); a service whose logs cannot be joined to its traces is not instrumented.

Structured logs (Twelve-Factor XI, Prometheus "Logging")
- MUST emit JSON lines to stdout with at least: timestamp (UTC, RFC 3339), level, logger, message, request_id, trace_id, span_id, route, status, duration_ms; one access-log line per request plus event lines for errors and security events; the process never manages log files or rotation.
- MUST NOT log secrets, tokens, Authorization/Cookie headers, full request bodies, passwords or personal data; truncate and escape user-controlled strings; a log statement that interpolates a secret-looking variable is MATERIAL.
- SHOULD count interesting log events as metrics too (a counter per log line class) so dashboards and alerts do not depend on log search.

Instrumentation packages (opentelemetry.io Python)
- MUST install `opentelemetry-distro` + `opentelemetry-exporter-otlp`, run `opentelemetry-bootstrap -a install`, and either run under `opentelemetry-instrument` (zero-code) or instrument in code: `FastAPIInstrumentor.instrument_app(app)`, `SQLAlchemyInstrumentor().instrument(engine=engine)`, `HTTPXClientInstrumentor().instrument()`, `LoggingInstrumentor().instrument(set_logging_format=True)`.
- MUST configure through the standard environment variables (`OTEL_SERVICE_NAME`, `OTEL_RESOURCE_ATTRIBUTES`, `OTEL_EXPORTER_OTLP_ENDPOINT`, `OTEL_TRACES_EXPORTER`/`OTEL_METRICS_EXPORTER`/`OTEL_LOGS_EXPORTER`, `OTEL_TRACES_SAMPLER`); the exporter defaults to OTLP over gRPC on 4317 (HTTP/protobuf on 4318); the console exporter is for local debugging only.
- Custom spans: `tracer = trace.get_tracer("app.module")`, `with tracer.start_as_current_span("verb object") as span: span.set_attribute(...)`; record exceptions with `span.record_exception(e)` and set status Error only when the operation failed from the caller's point of view.

Semantic conventions (attribute names are not negotiable)
- HTTP server spans MUST be named `{http.request.method} {http.route}` (never the raw path) with `http.request.method`, `url.path`, `url.scheme`, `http.route`, `http.response.status_code`, `server.address`/`server.port`, `error.type` on failure; status Error only for 5xx on the server side; HTTP client spans carry `url.full` (query stripped of credentials), `server.address`, `server.port`, `http.request.resend_count` when retried.
- Database client spans MUST carry `db.system.name`, `db.namespace`, `db.operation.name`, `db.collection.name` when known, and be named `{db.operation.name} {db.collection.name}`; `db.query.text` is opt-in and MUST be parameterised (never literal values); the SQLAlchemy instrumentation does this.
- Exceptions on spans use the `exception` event with `exception.type`, `exception.message`, `exception.stacktrace`; logs use the same attribute names.
- Metrics follow the HTTP metric conventions: `http.server.request.duration` histogram in seconds with buckets 0.005 ... 10, attributes `http.request.method`, `http.route`, `http.response.status_code`, `error.type`; that one histogram is enough to derive availability and latency SLIs.

Metric naming and cardinality (Prometheus practices)
- Names MUST have an application prefix, one unit, base units (seconds, bytes), a unit suffix in plural and `_total` for accumulating counts (`http_requests_total`, `job_duration_seconds`); `sum()` or `avg()` over all label dimensions of one metric must be meaningful.
- Counters only go up (rate them, never read raw); gauges for values that can go down; durations and sizes as histograms (or summaries), never as gauges except collection or batch durations.
- Labels MUST stay low-cardinality (user ids, request ids, free text, full URLs are forbidden as labels; route templates, status classes, operation names are fine); aim under 10 series per metric per instance, review anything over 100.

Sensitive spans and sampling
- MUST NOT put request/response bodies, headers (`http.request.header.*` are opt-in only for an allow-list), query strings with tokens, or personal data in span attributes; redact at the SDK (span processor) and at the collector.
- SHOULD sample with `parentbased_traceratio` in production and keep 100% for errors and for the fleet's own evidence runs [fleet]; sampling never drops the metrics path.

Health probes
- `GET /health` (liveness) and `GET /ready` (readiness: database, backing services, migrations) MUST exist, be unauthenticated and be excluded from SLI counts and from access-log noise (sampled or filtered) [backend operations.md].
