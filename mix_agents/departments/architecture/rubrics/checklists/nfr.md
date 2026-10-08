## Non-functional requirements checklist (distilled from arc42 §1.2 quality goals and §10 quality requirements (CC BY-SA 4.0), the AWS Well-Architected pillars and the Google Cloud Architecture Framework pillars (notes), and the System Design Primer trade-offs via the backend department)

Every design (objective with an architecture-level choice, or a new system) MUST carry an NFR table at
`docs/architecture/nfr.md`. Each line is a number, a named mechanism, or the literal "not applicable, because <reason>".
"TBD", "high", "fast", "secure" and "scalable" are MATERIAL findings: they are not requirements.

| NFR | What the line must say |
|---|---|
| Availability target | a percentage per month or year and the measurement (which endpoint or journey, from where) |
| Latency | p50 and p95 (ms) per important endpoint or journey, and the load at which they must hold |
| Throughput | requests or jobs per second (peak and sustained) the design must sustain, with headroom |
| Data volume and growth | rows/objects, bytes, growth per month, retention period |
| Consistency per data set | strong (read-after-write within one transaction) or eventual (bounded staleness in seconds) for each data set; money and inventory default to strong |
| Durability and recovery | what may be lost (RPO) and how long recovery may take (RTO); backups and the restore test |
| Security boundaries | trust boundaries (who can call what), authentication and authorisation schemes, data classification, secrets handling |
| Privacy and compliance | which obligations apply (or "none, because"), data residency, retention and deletion; hand to the Compliance department when applicable |
| Operability | health/readiness, logs with request ids, traces, metrics and the SLOs that matter; who is paged and with what runbook |
| Cost ceiling | monthly budget and the unit economics (cost per request or per tenant) the design must stay under |
| Capacity and scaling | how the design grows (vertical, horizontal, partitioning) and the first bottleneck expected |
| Sustainability | utilisation target and what is switched off when idle ("not applicable" is acceptable with a reason) |
| Portability and vendor exposure | which choices lock to a vendor and how they would be replaced |
| Change and release | how often it ships, feature flags or not, rollback path, migrations policy |

Rules
- MUST state the source of each number (owner's requirement, measurement, estimate with the assumption) so the board can
  judge it; an estimate is allowed, an unlabelled guess is not.
- MUST tie at least one ADR driver to each NFR that influenced a decision.
- SHOULD name the top three quality goals (arc42 §1.2) in priority order; conflicts between them are resolved in an ADR, not
  silently.
- Pillar questions to ask once per design (AWS/Google lenses): can it recover automatically from the failures it will see;
  is identity least-privilege with no long-lived static credentials; is every change small, reversible and automated; is
  spend measured and attributed; is utilisation high and idle capacity switched off.
