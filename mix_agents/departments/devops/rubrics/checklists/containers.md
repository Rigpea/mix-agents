## Containers checklist (distilled from Docker "Building best practices", "Multi-stage builds", "Cache: optimize" (Apache-2.0, rubrics/vendor/docker-docs) and the hadolint rule table (GPL-3.0, rubrics/vendor/hadolint); fleet rules marked [fleet])

Image shape
- MUST use multi-stage builds: build tools, compilers and test dependencies live in a builder stage; the final stage copies only the artefacts it needs (`COPY --from=<named stage>`); name every stage (`FROM ... AS build`) [Docker multi-stage; DL3022, DL3024].
- MUST choose a minimal, official base image for the final stage (slim/alpine variants when the runtime allows) and MUST NOT install packages "because they might be useful" [Docker "Choose the right base image", "Don't install unnecessary packages"].
- MUST pin the base image: an explicit version tag at minimum (`FROM python:3.12-slim`), a digest (`@sha256:...`) when reproducibility matters; `latest` and untagged images are rejected [Docker "Pin base image versions"; DL3006, DL3007].
- MUST run the service as a non-root user created in the Dockerfile with an explicit UID/GID; the last `USER` is never root; `sudo` is not installed [Docker USER; DL3002, DL3004].
- MUST set an absolute `WORKDIR` instead of `cd`, use `COPY` not `ADD` for files (ADD only to extract archives), and write `CMD`/`ENTRYPOINT` in JSON array form [DL3000, DL3003, DL3020, DL3010, DL3025].
- SHOULD declare a `HEALTHCHECK` for long-running services (one only) and `EXPOSE` the real port [DL3012; Docker EXPOSE].

Secrets and configuration
- MUST NOT bake secrets, tokens or credentials into any layer (`ENV`, `ARG`, `COPY .env`, build logs); build-time secrets use BuildKit secret mounts, runtime secrets come from the environment or a secret store at start [fleet, GIT-006; Twelve-Factor config].
- MUST ship a `.dockerignore` that excludes `.git`, `.env*`, caches, virtualenvs, `node_modules`, test artefacts and the fleet's evidence folders [Docker ".dockerignore"; fleet GIT-020].
- MUST keep containers ephemeral: no state written to the container filesystem that must survive a restart; data goes to volumes or backing services [Docker "Create ephemeral containers"; Twelve-Factor processes].

Build cache and size
- SHOULD order instructions from least to most frequently changing: base, system packages, dependency manifests + install, then application code, so code changes do not invalidate dependency layers [Docker cache "Order your layers"].
- SHOULD keep the build context small and SHOULD use cache mounts for package managers (`--mount=type=cache`) instead of leaving download caches in the image [Docker cache "Keep the context small", "Use cache mounts"].
- MUST pin package versions in `apt-get`/`apk`/`pip`/`npm` installs, use `--no-install-recommends`, clean package lists in the same `RUN`, and `pip install --no-cache-dir` [DL3008, DL3013, DL3015, DL3009, DL3016, DL3018, DL3042].
- SHOULD sort multi-line package lists and split long `RUN` chains with `\` so diffs stay readable [Docker "Sort multi-line arguments"].

Verification the harness runs
- MUST pass `hadolint Dockerfile` with the department's threshold (errors and warnings are material; `info`/`style` are minor); inline `# hadolint ignore=` pragmas need a reason in the same line and are reported [DL1001; fleet].
- SHOULD build the image in CI (`docker build --pull`) and run the test suite inside it when the project ships a container [Docker "Build and test your images in CI", "Rebuild your images often"].
