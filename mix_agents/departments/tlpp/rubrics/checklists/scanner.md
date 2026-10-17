## Scanner checklist (how a scan is run; the tool is `mix_agents/departments/tlpp/scanner.py`; fleet rules)

- Scans run only through the tool, by the operator or the harness, never by a builder (builders have no network) and never by
  hand in the application for fleet work; the tool talks to TLPP on the loopback interface and holds no keys.
- Before a run: `python -m mix_agents.departments.tlpp.scanner status .` shows the caps, this week's and this month's count, the
  next request's clamped limits, and TLPP's admission window. A refusal names the cap; nobody overrides it in the tool (the
  application's owner override exists for the owner, not for the fleet).
- A run: `scanner run . --seed="<market, topic or phrase>" [--platforms=hackernews,stackexchange] [--people=N] [--slug=<name>]`
  creates the scan with the clamped caps, asks the engine for its plan, confirms admission, waits, then writes
  `docs/tlpp/scan-<slug>.json` and records created / started / exported rows in `state/local/tlpp_scans.jsonl`.
- If the run outlasts `--wait-seconds`, the scan keeps running in the application; export it later with
  `scanner export . <scan-id> --slug=<name>`.
- Applying proposals to the pool stays the owner's decision in the application; the department's report lists what it recommends.
- Reddit is not in the allowed platforms until the owner settles its retention rule; adding a platform is a `department.yaml` change.
