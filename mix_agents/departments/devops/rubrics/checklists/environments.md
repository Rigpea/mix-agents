## Environments checklist (distilled from The Twelve-Factor App (MIT, backend/rubrics/vendor/twelve-factor: config, backing-services, build-release-run, processes, dev-prod-parity, logs, disposability), GitHub "Deployment environments" and "Manage environments" (CC BY 4.0), the OIDC page, and the AWS Well-Architected operational-excellence/security notes (architecture department); fleet rules marked [fleet])

Separation and parity
- MUST keep at least three environments with separate resources and credentials: development (local or disposable), staging (production-shaped, disposable data), production; nothing is shared between them except code [Twelve-Factor dev/prod parity; fleet].
- MUST build once and promote the same artefact (image digest or release build) through environments; never rebuild for production [Twelve-Factor build, release, run].
- SHOULD keep the staging stack as close to production as the budget allows (same backing-service types and versions) and SHOULD deploy to a disposable preview or staging environment before production for every change that touches runtime behaviour [Twelve-Factor dev/prod parity; D06 scenario].

Configuration and secrets
- MUST read all environment-specific configuration from environment variables (or a mounted secret), never from files committed to the repository; `.env.example` documents the keys without values [Twelve-Factor config; fleet GIT-006].
- MUST keep secrets in a secret store (GitHub environment secrets, the cloud's secret manager); MUST use short-lived credentials (OIDC-issued cloud tokens, scoped deploy keys) instead of long-lived keys in CI [OIDC page; secure-use; fleet GIT-013].
- MUST treat backing services (databases, queues, caches, mail) as attached resources addressed by URL/credentials in config, swappable without code changes [Twelve-Factor backing services].
- MUST write logs as event streams to stdout/stderr with request/trace ids; the platform collects them; no log files inside containers [Twelve-Factor logs; observability department].

Change control
- MUST NOT change production by hand ("no manual drift"): every change to infrastructure or configuration goes through code review and the IaC plan; a detected drift is reverted or codified, never left [fleet; iac.md].
- MUST protect the production environment with required reviewers (up to six, one approval suffices) and deployment-branch restrictions where the GitHub plan supports it; where it does not (Free private repositories), the Git Manager's approval gate applies and the gap is recorded [Manage environments; fleet GIT-018].
- MUST declare an environment contract per project in `docs/devops/environments.md`: the environments, their URLs, who may deploy, the secrets each needs (names only), the backing services and their sizes, the rollback method, and the owner [fleet].

Processes
- MUST run stateless processes that can be started, stopped and scaled horizontally; graceful shutdown on SIGTERM; fast startup [Twelve-Factor processes, concurrency, disposability].
- SHOULD run admin tasks (migrations, one-off scripts) as one-off processes from the same release artefact, never from a developer laptop against production [Twelve-Factor admin processes].
