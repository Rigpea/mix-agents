## DevOps audit checklist (the auditor applies containers.md, ci.md, environments.md, release.md and iac.md to the changed files, the hadolint/actionlint/fmt output and the test run; sources as named in those files)

Report each finding as `path:line - <rule id or short rule> - one line`, grouped by file; `✓ pass` for clean files; no preamble. Then the tool block and the tests block.

Code and configuration (changed files)
- Containers: `FROM` with `latest` or no tag [DL3006/DL3007]; last `USER` root or no `USER` [DL3002]; `sudo` [DL3004]; `ADD` for plain files [DL3020]; unpinned package installs [DL3008/DL3013/DL3016/DL3018]; secret or `.env` copied or set in a layer; no `.dockerignore`; build tools in the final stage; more than one `HEALTHCHECK` [DL3012]; shell-form `CMD`/`ENTRYPOINT` [DL3025].
- Workflows: no `permissions:` or `write-all` on a workflow that deploys; third-party action pinned to a tag or branch instead of a full SHA; `pull_request_target` with a checkout of the PR head; `${{ github.event.* }}` inside `run:`; secret echoed or passed on a command line; missing `timeout-minutes`; deploy job without `concurrency` or without an `environment`; cache restored from an untrusted context into a trusted job.
- Environments: configuration or credentials in committed files; production referenced by a non-production workflow; manual steps documented instead of codified; no environment contract for a new environment.
- Release: a deploy change without a rollback runbook entry; a schema change without the migration assessment; a release that rebuilds instead of promoting an artefact; a change that creates paid resources without an approval reference.
- IaC: variables without type/description; secrets not `sensitive`; local state or a backend without locking; unpinned module/provider versions; an `apply` not fed by a saved plan; a plan that destroys data-holding resources without a named approval; `force-unlock` in scripts.

Tool block (from the harness): hadolint findings by rule and severity; actionlint findings; `fmt`/`validate` results; each tool that was skipped and why.

Tests block (from the harness run): executed / passed / failed; a failed test on code this task wrote is material.

What counts as MATERIAL (the only findings that fail a verdict): a secret in an image, workflow, configuration or state; `write-all` or unset write permissions on a deploying workflow; an unpinned third-party action; a root container; `latest`/untagged base images; a deploy change without a rollback plan; a destructive IaC or migration change without approval; `pull_request_target` with untrusted checkout; script injection from event data; local or unlocked state; any hadolint error or actionlint finding on files this task wrote.

Everything else is MINOR: layer ordering, cache mounts, `--no-install-recommends`, sorting, naming, missing descriptions, `info`/`style` hadolint rules, missing tags on non-billable resources. Never report code the task did not touch except where a changed file depends on it.

End with `VERDICT: PASS` or `VERDICT: FAIL`, then `material: N, minor: M`.
