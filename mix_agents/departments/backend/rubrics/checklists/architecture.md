## Architecture checklist (distilled from Martin Fowler, "MonolithFirst" (bliki, 2015); donnemartin/system-design-primer README: performance vs scalability, latency vs throughput, availability vs consistency, consistency and availability patterns, cache, asynchronism (CC BY 4.0); adr/madr `template/adr-template.md` (MIT); The Twelve-Factor App, 12factor.net (MIT))

Monolith first [Fowler]
- MUST start a new system as one deployable with clear internal modules (domain packages with their own routers, services and tables) and MUST NOT split into services until the module boundaries have stabilised in use: "almost all the cases where I've heard of a system that was built as a microservice system from scratch, it has ended up in serious trouble".
- A split is justified only when a boundary is stable, the team has the operational prerequisites (deployment automation, monitoring, tracing) and a concrete force (independent scaling or release cadence) demands it; otherwise the plan MUST say "monolith, module X" and an ADR MUST record why.
- MAY start with two coarse services ("duolith") or a deliberately disposable monolith when the product itself is unproven; MUST say so in the ADR.

Trade-offs the plan must name [System Design Primer]
- Performance vs scalability: a slow single request is a performance problem; getting slower per added user is a scalability problem. Say which one a task addresses.
- Latency vs throughput: aim for maximal throughput with acceptable latency; state the latency target an endpoint must meet.
- Consistency vs availability (CAP under partition): choose CP (refuse or block until consistent) for money and inventory, AP (serve possibly stale data) for feeds and read-mostly data; name the choice per data set.
- Consistency patterns: weak (best effort), eventual (async replication, reads may be stale for a bounded window), strong (synchronous, read-after-write). Default to strong within one database transaction; eventual only across services or caches, with the staleness window written down.
- Availability patterns: fail-over (active-passive or active-active) and replication (master-slave or master-master); every failover adds complexity and a window of lost writes; availability targets are expressed in nines and compose (sequential components multiply their unavailability).
- Caching: cache-aside (app loads on miss, sets TTL; stale until TTL or explicit invalidation), write-through (write to cache which writes to store; slower writes, fresh reads), write-behind (async flush; data loss risk), refresh-ahead. MUST state the invalidation rule for every cache (TTL, event, or write-through) and never add a cache without one.
- Asynchronism: move work slower than the response budget to a message or task queue; publish a job, return 202 with a status resource, process in a worker; apply back pressure when queues grow (bounded queues, 503 + `Retry-After`) rather than accepting unbounded work. Consumers MUST be idempotent (messages can be delivered twice).
- Outbox: when a write and a published event must both happen, write the event row in the same transaction and publish from the outbox; never publish before commit.

Twelve-factor rules (checkable) [12factor.net]
- I MUST one codebase per app in version control, many deploys from it. II MUST declare all dependencies explicitly (`pyproject.toml` + lock) and never rely on system packages.
- III MUST keep config in the environment (`pydantic-settings`), with a committed `.env.example` and no secrets in the repo; a deploy differs from another only by its environment.
- IV MUST treat databases, caches, queues and mail as attached resources addressed by URL from config; swapping one MUST NOT need a code change.
- V MUST separate build, release and run; migrations run as a release/admin step, not at import time. VI MUST keep processes stateless and share-nothing: session and job state live in a backing service, never in process memory or local disk.
- VII MUST export the service by binding a port (`uvicorn app.main:app --port $PORT`). VIII SHOULD scale by adding processes, not threads inside one process.
- IX MUST start fast and shut down gracefully on SIGTERM (finish in-flight requests, return jobs to the queue). X MUST keep dev, staging and production alike: same database engine (Postgres via Testcontainers in tests, SQLite only for pure unit tests), same versions.
- XI MUST write logs to stdout as an event stream; the platform routes and stores them. XII MUST run admin tasks (migrations, backfills, one-off scripts) as one-off processes in the same release and environment.

Decision records (MADR) [adr/madr]
- Every architecture-level choice a plan makes (new service or module boundary, data store, cache, queue, auth scheme, API versioning, consistency model, third-party dependency of consequence) MUST produce `docs/adr/NNNN-<title-with-dashes>.md`, numbered sequentially (`0001-...`), and the plan MUST contain the task that writes it before or with the implementing task.
- The record MUST follow the MADR template exactly: optional front matter (`status: proposed | accepted | rejected | deprecated | superseded by ADR-NNNN`, `date`, `decision-makers`, `consulted`, `informed`); `# <short title: solved problem and found solution>`; `## Context and Problem Statement` (two or three sentences or a question, scope made explicit); `## Decision Drivers` (bullets); `## Considered Options` (bullets, at least two real options); `## Decision Outcome` ("Chosen option: "<option>", because <justification>") with `### Consequences` (`* Good, because ...` / `* Bad, because ...`) and optional `### Confirmation` (how compliance is checked: a test, a lint, a review); `## Pros and Cons of the Options` (one subsection per option with `Good / Neutral / Bad, because ...`); optional `## More Information`.
- Rejected alternatives MUST appear with their cons; an ADR with one option is a note, not a decision. Superseding a decision MUST write a new ADR and mark the old one `superseded by ADR-NNNN`, never edit history.
- The reviewer treats an architecture-level change without an ADR, or an ADR that does not match the implemented choice, as MATERIAL.
