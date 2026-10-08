## Architecture review rubric (distilled from arc42 §1-§4, §9-§11 (CC BY-SA 4.0), MADR (MIT OR CC0-1.0), Monolith First (notes), the C4 review checklist (CC BY 4.0) and the AWS / Google pillars (notes); used by the board when it judges a design, an ADR or a C4 view)

Answer each question with evidence from the documents and the code, not from the author's summary.

1. Does the design win on the stated constraints? List the constraints (nfr.md, the objective, department rules) and show
   that the chosen option meets each one with a number or a mechanism. A constraint the design does not address is a
   MATERIAL finding; a constraint that is missing from nfr.md is one too.
2. What would invalidate the decision? Name the driver whose change would flip the choice (traffic 10x, a second region, a
   compliance obligation, a team split). The ADR MUST say it; the review checks it is plausible.
3. Which doors are one-way? Data formats, public contracts, storage engines, vendor-specific services, service splits.
   Each one-way door needs its own ADR with at least two real options; a one-way door taken without one is MATERIAL.
4. Which decisions are reversible, and how cheaply? Reversible choices may be taken fast with a short ADR; the review
   confirms the rollback path exists (feature flag, adapter, migration contract).
5. Is it the simplest architecture consistent with the requirements? Count the deployables, stores, queues and external
   services; each beyond one needs a driver from nfr.md. Speculative microservices, a second database for convenience, or
   an event bus with one producer and one consumer are MATERIAL findings.
6. Are the failure modes explicit? For every dependency: timeout, retry policy, fallback, user-visible behaviour, blast
   radius; for every data set: consistency model and recovery (RPO/RTO).
7. Are the views consistent with each other and with the code? Context, container and component views agree; every
   container's technology matches the repository; every ADR's chosen option is what the code does.
8. Is it observable and operable? Health/readiness, request ids in logs, traces across containers, the SLOs that matter,
   a runbook per failure mode.
9. Is security designed in? Trust boundaries drawn, authentication and authorisation schemes named, secrets from the
   environment, data classified; hand-off to the Security department recorded.
10. Is the cost and the capacity story told? Cost ceiling, unit economics, first bottleneck and the scaling move.

Verdict: a design passes when every MATERIAL question has evidence; MINOR findings (naming, missing legend colours,
long ADRs) are listed, not blocking. The reviewer writes the three sentences the owner needs: what was decided, what it
costs, what would change it.
