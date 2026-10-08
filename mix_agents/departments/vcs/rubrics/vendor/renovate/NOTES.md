# Renovate — read, not vendored

- URLs: https://github.com/renovatebot/renovate ; https://docs.renovatebot.com/ (read 2026-10-07).
- Licence: GNU Affero General Public License v3.0 (AGPL-3.0). Copying code into this repository would place the copied parts under
  AGPL (network copyleft); reading the documentation and running the hosted app or the published package are unaffected. Docs are
  cited; no code or docs text is vendored.

Summary (our words):
1. Renovate opens dependency-update pull requests from a configuration file (`renovate.json` or `.renovaterc`, also under `.github/`),
   starting from presets such as `config:recommended`.
2. Updates can be grouped, scheduled (e.g. outside working hours) and limited in concurrency; lockfile maintenance refreshes lock
   files on a schedule.
3. Automerge is opt-in per rule (`automerge`, `automergeType`, often restricted to minor/patch or dev dependencies) and relies on
   the repository's required checks passing.
4. It runs as the Mend-hosted GitHub App or self-hosted; self-hosting is where the AGPL terms matter for modifications.
5. For the fleet (phase "after v1"): dependency PRs are inputs to the normal PR gate; the Git Manager never automerges them.
