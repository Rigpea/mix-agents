# Martin Fowler, "Monolith First" (bliki, 2015) — read, not vendored

- URL: https://martinfowler.com/bliki/MonolithFirst.html (read 2026-10-07).
- Licence: copyright Martin Fowler; no licence displayed. Summary in our own words only.

Summary (our words):
1. Almost every successful microservice system he had seen started as a monolith that was split later; systems built as
   microservices from the start tended to run into serious trouble.
2. Microservices carry a fixed premium (distributed operations, deployment, debugging across services) that only pays off at
   real system complexity.
3. Early on, speed of iteration and learning what the product is matter more than architectural purity; a monolith delivers that.
4. Stable service boundaries are very hard to find before the domain is understood; refactoring across service boundaries is
   far more expensive than refactoring inside a monolith.
5. Teams also need to learn the operational rhythm of running many services; doing that while still discovering the domain
   compounds the risk.
6. Exceptions: replacing an existing system whose boundaries are already known, or a team with solid prior microservice
   experience, can justify services from the start.
7. Build the monolith to be splittable: strong module boundaries, clean APIs between modules, data ownership per module.
8. Two ways to split later: peel services off the edges while the core stays a monolith, or treat the first version as a
   sacrificial architecture to be replaced once the domain is understood.

How the department uses it: the planner's default is one deployable with modular boundaries; a task that introduces a new
service, queue or data store must carry an ADR that argues the premium is worth paying.
