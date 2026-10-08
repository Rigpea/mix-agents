## Trade-off checklist (distilled from Fowler's Monolith First (notes), the System Design Primer trade-off sections (CC BY 4.0, vendored by the backend department), Patterns of Distributed Systems (names only, notes), arc42 §4 solution strategy and §11 risks (CC BY-SA 4.0), and the AWS / Google pillar design principles (notes))

Default shape
- MUST start as one deployable with clear internal modules (domain packages with their own routers, services, tables);
  MUST NOT split into services until the module boundaries have stabilised in use AND a concrete force demands it
  (independent scaling, release cadence, team ownership) AND the operational prerequisites exist (deployment automation,
  tracing, on-call). A speculative service split is a MATERIAL finding.
- MUST prefer boring, replaceable technology the team already runs; a new store, queue or runtime needs an ADR with the
  driver that the existing one cannot meet.

Name the trade-off the design makes (each with the chosen side and why)
- Performance vs scalability: a slow single request is performance; getting slower per added user is scalability. Say which
  the design addresses and the number from nfr.md.
- Latency vs throughput: aim for maximal throughput with acceptable latency; state the latency target that bounds batching.
- Consistency vs availability under partition (CAP): CP for money, inventory, identity; AP for feeds, read-mostly data,
  analytics; name the choice per data set, matching the NFR table.
- Sync vs async: synchronous for request/response the user waits on; asynchronous (queue, outbox, background job) for work
  that may be delayed or retried; every async path has an idempotent consumer and a dead-letter path.
- Caching: cache-aside (stale until TTL or explicit invalidation), write-through (fresh reads, slower writes), write-behind
  (fast writes, loss risk). Every cache names its invalidation rule; "we will invalidate later" is a MATERIAL finding.
- Events: an outbox written in the same transaction as the domain change, a relay that publishes, consumers idempotent by
  event id; never dual-write to a database and a broker.
- Distributed coordination: only when a single node cannot do it; then name the pattern (leader and followers, majority
  quorum, lease, write-ahead log, idempotent receiver, versioned value ...) and the failure it tolerates.
- Failure modes and blast radius: for each dependency say what happens when it is slow, down or returns garbage; timeouts,
  retries with jitter, circuit breaking or load shedding, and what the user sees. A design with no stated failure mode for
  an external dependency is a MATERIAL finding.
- Replaceability: which parts are behind an interface (repository, adapter, gateway) and could be swapped; which are not,
  and why that is acceptable.
- Data ownership: one writer per data set; cross-module reads through an interface, not a shared table.

Pillar questions (ask once per design; answers go in the NFR table or the ADR)
- Operational excellence: small reversible changes, observability for action, runbooks for the failure modes above.
- Security: least privilege, no long-lived static credentials, every layer defended, data classified and protected at rest
  and in transit, people kept away from data.
- Reliability: recover automatically, test the recovery, scale horizontally, do not guess capacity, change through automation.
- Performance: mechanical sympathy (match storage and access patterns), experiment and measure instead of assuming.
- Cost: consumption model, measure efficiency, attribute spend; the cost ceiling from nfr.md.
- Sustainability: utilisation target; idle resources switched off.

Risks (arc42 §11): list the top technical risks with likelihood, impact and the mitigation or the decision to accept them.
