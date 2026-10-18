"""The TLPP department's scanner tool: drives the TLPP application's scan engine over its local API, under the department's global
caps, and writes the scan's results into the project as a JSON export the report and the checks are built from.

The fleet never holds TLPP's keys: the application runs on the owner's machine with its own .env, and this tool talks to it on
the loopback interface only (TLPP_BASE_URL, default http://127.0.0.1:8000). Builders have no network, so the operator or the
harness runs this tool; the builder then writes docs/tlpp/scan-<slug>.md from the export.

    python -m mix_agents.departments.tlpp.scanner status [root]                      # caps, ledger, admission window
    python -m mix_agents.departments.tlpp.scanner run [root] --seed="..." [--platforms=hackernews,stackexchange]
                                                     [--people=N] [--slug=...] [--wait-seconds=N] [--scan-id=<id to continue>] [--resume]
                                                     # --resume: a PARTIAL job (interrupted attempt, state check) or a QUARANTINED job whose
                                                     # cluster or needs output failed validation is resumed, up to three times per run
    python -m mix_agents.departments.tlpp.scanner export [root] <scan-id> [--slug=...]   # an existing finished scan
    python -m mix_agents.departments.tlpp.scanner ledger [root]                      # the scans this fleet has run
    python -m mix_agents.departments.tlpp.scanner render [root] [<slug>]            # rebuild the split files and market view from export.json

Storage layout (the "proper places"): every scan gets its own folder docs/tlpp/scans/<slug>/ with export.json (everything the
engine returned), people.json / personas.json / needs.json (the same records split so each kind has one place), the CSV twins for
spreadsheets, market.html (a self-contained interactive market view generated from the export) and report.md (the department's
written findings). docs/tlpp/scans/index.md lists every scan; docs/tlpp/README.md states the layout and the export guidelines.
Products built on the findings live under docs/tlpp/products/<slug>/ (the seven pyramid steps).

Caps come from department.yaml `limits` (max scans per week and per month, people per scan, posts, cost, time, API calls,
platforms). The ledger (state/local/tlpp_scans.jsonl) counts every scan this tool started; a run that would exceed a cap is
refused before anything is created, and the request's own caps are clamped to the department's.
"""
from __future__ import annotations

import datetime as dt
import json
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
DEFAULT_BASE = "http://127.0.0.1:8000"
TERMINAL = {"COMPLETED", "PARTIAL", "FAILED", "CANCELLED", "APPLIED"}
# the application resumes a PARTIAL job unless a cap ended it, and (since objective 33, 2026-10-17) a QUARANTINED job whose
# cluster or needs output failed validation: nothing was dispatched to a paid provider for those phases, so a resume after a
# code fix replays the stored attempt. Since TLPP objective 37 (2026-10-17) a rejected judge batch at the judge phase resumes
# too: the engine re-decides the stored attempts under its current rules and runs the remaining batches. A quarantine for
# malformed gateway output stays for the owner.
NOT_RESUMABLE_PARTIAL = ("scan_time_cap", "scan_fetch_cap", "scan_attempt_uncertain")  # the last one the owner reconciles
RESUMABLE_QUARANTINE = ("invalid_cluster", "invalid_synthesis", "judge_rejected")


def resumable(scan: dict) -> bool:
    status, code = scan.get("status"), scan.get("failure_code")
    if status == "PARTIAL":
        if code == "scan_time_cap":
            # TLPP objective 38 (2026-10-17): an explicit resume at cluster or needs extends the time allowance once
            return scan.get("phase") in ("cluster", "needs") and not (scan.get("limits") or {}).get("time_allowance_extended")
        return code not in NOT_RESUMABLE_PARTIAL
    if status == "QUARANTINED":
        if code == "invalid_gateway_output":
            # TLPP objective 39 (2026-10-17): a malformed merge or synthesis answer resumes; stored attempts replay
            return scan.get("phase") in ("cluster", "needs")
        return code in RESUMABLE_QUARANTINE
    if status == "PAUSED":
        # 2026-10-18 (daily scan 2ba6a56a): an application restart pauses the running job; its interrupted subscription
        # attempts are already marked failed, so the job resumes in place. An uncertain (metered) attempt stays the owner's.
        return code in ("scan_attempt_failed", "explicit_resume_required", None)
    return False


def limits() -> dict:
    spec = yaml.safe_load((HERE / "department.yaml").read_text(encoding="utf-8")) or {}
    return dict(spec.get("limits") or {})


def admitted_limits(scan_limits: dict | None) -> dict:
    """The limits a scan was admitted under. TLPP objective 38 (2026-10-17): an explicit resume of a time-capped job at
    cluster or needs doubles time_cap_seconds once and sets time_allowance_extended; the department's cap applies to the
    admitted allowance, so the extension is folded back out before any cap comparison."""
    lim = dict(scan_limits or {})
    if lim.get("time_allowance_extended") and lim.get("time_cap_seconds") is not None:
        lim["time_cap_seconds"] = float(lim["time_cap_seconds"]) / 2
    return lim


def ledger_path() -> Path:
    try:
        from mix_agents import settings
        return settings.STATE_DIR / "tlpp_scans.jsonl"
    except Exception:  # pragma: no cover
        return Path("state/local/tlpp_scans.jsonl")


def read_ledger(path: Path | None = None) -> list[dict]:
    p = path or ledger_path()
    if not p.exists():
        return []
    return [json.loads(line) for line in p.read_text(encoding="utf-8").splitlines() if line.strip()]


def append_ledger(row: dict, path: Path | None = None) -> None:
    p = path or ledger_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def iso_week(when: dt.datetime) -> str:
    y, w, _ = when.isocalendar()
    return f"{y}-W{w:02d}"


def cap_check(caps: dict, rows: list[dict], *, now: dt.datetime, people: int | None, platforms: list[str]) -> tuple[list[str], dict]:
    """(refusals, clamped request) for a scan request against the department caps and the ledger."""
    refusals: list[str] = []
    week, month = iso_week(now), now.strftime("%Y-%m")
    started = [r for r in rows if r.get("event") == "started"]
    this_week = [r for r in started if r.get("week") == week]
    this_month = [r for r in started if str(r.get("started_at", ""))[:7] == month]
    if len(this_week) >= int(caps.get("max_scans_per_week", 1)):
        refusals.append(f"{len(this_week)} scan(s) already started in {week}; the cap is {caps.get('max_scans_per_week', 1)} per week")
    if len(this_month) >= int(caps.get("max_scans_per_month", 4)):
        refusals.append(f"{len(this_month)} scan(s) already started in {month}; the cap is {caps.get('max_scans_per_month', 4)} per month")
    allowed = [p.lower() for p in caps.get("platforms") or []]
    bad = [p for p in platforms if allowed and p.lower() not in allowed]
    if bad:
        refusals.append(f"platform(s) {', '.join(bad)} are not in the department's allowed list ({', '.join(allowed)})")
    people_cap = int(caps.get("max_people_per_scan", 300))
    want = people_cap if people is None else min(int(people), people_cap)
    posts_cap = min(int(caps.get("max_posts_per_scan", people_cap * 3)), want * int(caps.get("posts_multiplier", 3)))
    request = {"people_target": want, "posts_cap": posts_cap, "cost_cap_usd": str(caps.get("max_cost_usd_per_scan", "3")),
               "time_cap_seconds": int(caps.get("max_time_seconds_per_scan", 1200)), "api_call_cap": int(caps.get("max_api_calls_per_scan", 240))}
    return refusals, request


class Client:
    """Minimal loopback client for the TLPP API (stdlib only). Mutations carry the CSRF token the session endpoint issues."""

    def __init__(self, base: str = DEFAULT_BASE):
        self.base = base.rstrip("/")
        self._csrf: str | None = None
        self._cookie: str | None = None

    def _request(self, method: str, path: str, body: dict | None = None, *, mutate: bool = False, if_match: int | None = None, timeout: float = 60) -> dict:
        headers = {"Accept": "application/json"}
        if if_match is not None:
            headers["If-Match"] = str(if_match)      # commands on a versioned resource carry its current integer revision
        data = None
        if body is not None:
            data = json.dumps(body).encode("utf-8"); headers["Content-Type"] = "application/json"
        if mutate:
            if not self._csrf:
                self.session()
            headers["X-CSRF-Token"] = self._csrf or ""
            headers["Idempotency-Key"] = f"tlpp-dept-{int(time.time() * 1000)}"
        if self._cookie:
            headers["Cookie"] = self._cookie
        req = urllib.request.Request(self.base + path, data=data, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                cookie = r.headers.get("Set-Cookie")
                if cookie:
                    self._cookie = cookie.split(";", 1)[0]
                return json.loads(r.read().decode("utf-8") or "{}")
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", errors="replace")[:600]
            raise RuntimeError(f"{method} {path} -> {e.code}: {detail}") from None
        except urllib.error.URLError as e:
            raise RuntimeError(f"{method} {path}: TLPP is not reachable at {self.base} ({e.reason}); start it with the owner's .env") from None
        except (TimeoutError, OSError) as e:
            raise RuntimeError(f"{method} {path}: no answer within {timeout}s ({e}); the command may still be running in the application, continue with --scan-id") from None

    def session(self) -> dict:
        d = self._request("GET", "/api/v1/session")
        self._csrf = d.get("csrf_token")
        return d

    def admission(self) -> dict:
        return self._request("GET", "/api/v1/scans/admission")

    def create(self, seed: str | None, platforms: list[str], request: dict, seedless: bool = False) -> dict:
        body = {"seed": seed, "seedless": seedless, "platforms": platforms, **request}
        return self._request("POST", "/api/v1/scans", body, mutate=True)

    def _revision(self, scan_id: str) -> int:
        return int(self.get(scan_id).get("revision") or 1)

    # planning and admission run the reasoning model inside the request (the application allows up to 900 s): wait for them
    def plan(self, scan_id: str) -> dict:
        return self._request("POST", f"/api/v1/scans/{scan_id}/plans", {}, mutate=True, if_match=self._revision(scan_id), timeout=960)

    def start(self, scan_id: str) -> dict:
        return self._request("POST", f"/api/v1/scans/{scan_id}/starts", {"confirmed": True, "owner_override": False}, mutate=True, if_match=self._revision(scan_id), timeout=300)

    def resume(self, scan_id: str) -> dict:
        return self._request("POST", f"/api/v1/scans/{scan_id}/resumptions", {}, mutate=True, if_match=self._revision(scan_id), timeout=300)

    def cancel(self, scan_id: str) -> dict:
        return self._request("POST", f"/api/v1/scans/{scan_id}/cancellations", {}, mutate=True, if_match=self._revision(scan_id))   # EmptyCommand

    def get(self, scan_id: str) -> dict:
        return self._request("GET", f"/api/v1/scans/{scan_id}")

    def report(self, scan_id: str) -> dict:
        return self._request("GET", f"/api/v1/scans/{scan_id}/report")

    def proposals(self, scan_id: str) -> list[dict]:
        items, cursor = [], None
        while True:
            page = self._request("GET", f"/api/v1/scans/{scan_id}/proposals?limit=100" + (f"&cursor={cursor}" if cursor else ""))
            items += page.get("items", [])
            cursor = page.get("next")
            if not cursor:
                return items


def build_export(scan: dict, report: dict, proposals: list[dict], caps: dict, *, exported_at: str) -> dict:
    """The department's export: everything the report writer and the checks need, in one JSON file beside the report."""
    people = [p["data"] for p in proposals if p.get("kind") == "PERSON"]
    personas = [p["data"] for p in proposals if p.get("kind") == "PERSONA"]
    needs = [p["data"] for p in proposals if p.get("kind") == "NEED"]
    judge = report.get("judge_decisions") or []
    return {
        "exported_at": exported_at,
        "key": scan_key(scan, dt.datetime.fromisoformat(exported_at)),
        "scan": {k: scan.get(k) for k in ("id", "seed", "platforms", "limits", "plan", "phase", "status", "weekly_window", "owner_override",
                                            "override_reason", "elapsed_ms", "cost_usd", "api_calls", "failure_code", "created_at")},
        "caps": caps,
        "report": {"source_counts": report.get("source_counts", {}), "distinct_people": report.get("distinct_people", len(people)),
                   "omissions": report.get("omissions", []), "routes": report.get("routes", {}), "shortfall": report.get("shortfall"),
                   "judge": {"batches": len(judge), "accepted": sum(1 for d in judge if d.get("accepted"))},
                   "costs": report.get("costs", []), "fetch_progress": report.get("fetch_progress", {}), "applied": report.get("applied", False),
                   # since objective 33 (2026-10-17): attributes the merge model added without support are dropped and counted
                   "cluster_attributes_dropped": report.get("cluster_attributes_dropped", 0)},
        "counts": {"people": len(people), "personas": len(personas), "needs": len(needs),
                   "needs_by_kano": {k: sum(1 for n in needs if n.get("kano") == k) for k in sorted({n.get("kano") or "UNSET" for n in needs})}},
        "people": people, "personas": personas, "needs": needs,
    }


MARKET_TEMPLATE = HERE / "market_template.html"
README_TEMPLATE = HERE / "rubrics" / "checklists" / "data_export.md"


def export_hash(export: dict) -> str:
    import hashlib
    core = {k: export.get(k) for k in ("scan", "caps", "report", "counts", "people", "personas", "needs")}
    return hashlib.sha256(json.dumps(core, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


def _csv(path: Path, rows: list[dict], columns: list[str]) -> None:
    import csv
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=columns, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({c: (" | ".join(map(str, r.get(c))) if isinstance(r.get(c), list) else ("" if r.get(c) is None else r.get(c))) for c in columns})


def market_html(export: dict) -> str:
    data = json.dumps({k: export.get(k) for k in ("exported_at", "scan", "caps", "report", "counts", "people", "personas", "needs")}, ensure_ascii=False).replace("</", "<\\/")
    return MARKET_TEMPLATE.read_text(encoding="utf-8").replace("__EXPORT_HASH__", export_hash(export)).replace("/*__EXPORT_JSON__*/null", data)


def scan_dir(root: Path, slug: str) -> Path:
    slug = slug[5:] if slug.startswith("scan-") else slug
    if not re.fullmatch(r"[A-Za-z0-9_.-]+", slug):
        raise ValueError(f"bad slug {slug!r}")
    return root / "docs" / "tlpp" / "scans" / slug


def write_export(root: Path, slug: str, export: dict) -> Path:
    """One folder per scan with the export, the split records, CSV twins and the market view; the index and README beside."""
    d = scan_dir(root, slug)
    d.mkdir(parents=True, exist_ok=True)
    (d / "export.json").write_text(json.dumps(export, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    render_scan_dir(d, export)
    write_index(root)
    readme = root / "docs" / "tlpp" / "README.md"
    if README_TEMPLATE.exists():
        readme.write_text("# TLPP findings: layout and export guidelines\n\nGenerated by the TLPP department's scanner tool from its data_export checklist; edit the checklist, not this file.\n\n"
                          + README_TEMPLATE.read_text(encoding="utf-8"), encoding="utf-8")
    return d / "export.json"


def render_scan_dir(d: Path, export: dict) -> None:
    people, personas, needs = export.get("people", []), export.get("personas", []), export.get("needs", [])
    for name, rows in (("people", people), ("personas", personas), ("needs", needs)):
        (d / f"{name}.json").write_text(json.dumps(rows, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    _csv(d / "people.csv", [{**p, "quotes": p.get("quotes", []), "needs": [n if isinstance(n, str) else n.get("statement", "") for n in p.get("needs", [])],
                             "attributes": [f"{a.get('dimension', '')}:{a.get('key', '')}={a.get('value', '')}" for a in p.get("attributes", [])]} for p in people],
         ["id", "handle", "platform", "role", "context", "quotes", "needs", "attributes", "item_ids"])
    _csv(d / "personas.csv", [{**p, "people": len(p.get("person_ids", [])), "needs": [f"{n.get('statement', '')} ({n.get('population', '')})" for n in p.get("needs", [])],
                               "attributes": [f"{a.get('dimension', '')}:{a.get('key', '')}={a.get('value', '')}" for a in p.get("attributes", [])]} for p in personas],
         ["cluster_id", "label", "people", "person_ids", "needs", "attributes", "context", "role", "reason"])
    _csv(d / "needs.csv", [{**n, "population": len(n.get("person_ids", [])),
                            "importance": next((sg.get("importance") for sg in n.get("signals", []) if sg.get("importance") is not None), ""),
                            "satisfaction": next((sg.get("satisfaction") for sg in n.get("signals", []) if sg.get("satisfaction") is not None), "")} for n in needs],
         ["statement", "kano", "population", "importance", "satisfaction", "kano_reason", "rationale", "person_ids"])
    (d / "market.html").write_text(market_html(export), encoding="utf-8")


def write_index(root: Path) -> Path:
    base = root / "docs" / "tlpp" / "scans"
    rows = []
    for d in sorted(p for p in base.iterdir() if p.is_dir() and (p / "export.json").exists()) if base.exists() else []:
        try:
            ex = json.loads((d / "export.json").read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        sc, c = ex.get("scan", {}), ex.get("counts", {})
        rows.append(f"| {ex.get('key', '')} | [{d.name}]({d.name}/report.md) | {sc.get('seed') or 'seedless'} | {', '.join(sc.get('platforms') or [])} | {sc.get('status', '')} | "
                    f"{c.get('people', 0)} | {c.get('personas', 0)} | {c.get('needs', 0)} | [market]({d.name}/market.html) |")
    base.mkdir(parents=True, exist_ok=True)
    out = base / "index.md"
    out.write_text("# Scans\n\nOne folder per scan: `export.json` (everything the engine returned), `people.json`, `personas.json`, `needs.json` and their CSV "
                   "twins, `market.html` (interactive market view), `report.md` (the department's findings). The scanner generates the data files and "
                   "market view; the department writes the report from the export.\n\n"
                   "Primary key: the scan's creation date-time in UTC (the folder name starts with it).\n\n"
                   "| key (UTC) | scan | seed | platforms | status | people | personas | needs | view |\n|---|---|---|---|---|---|---|---|---|\n" + "\n".join(rows) + "\n\n"
                   # the reading guide the department added on 2026-10-17 (objective 34); kept here so a re-render preserves it
                   "Read a scan\u2019s findings report first for the market interpretation, the strongest needs, the evidence limits and the next "
                   "decision for the owner. The market view is its interactive companion. Counts describe the people and proposals in that "
                   "snapshot; they do not estimate a wider market or establish product demand. Importance and satisfaction estimates must retain "
                   "their labels when reused.\n\n"
                   "The application\u2019s pool remains the record across scans. A completed scan is a set of proposals until the owner decides "
                   "whether to apply it. Compare scans through their evidence and seed scope rather than adding their populations together, "
                   "because the same person may appear in separate snapshots. Use the scanner to refresh generated data and views; keep the "
                   "written report consistent with the export beside it.\n", encoding="utf-8")
    return out


def render(root: Path, slug: str | None = None) -> list[Path]:
    base = root / "docs" / "tlpp" / "scans"
    dirs = [scan_dir(root, slug)] if slug else (sorted(p for p in base.iterdir() if p.is_dir()) if base.exists() else [])
    done = []
    for d in dirs:
        if (d / "export.json").exists():
            render_scan_dir(d, json.loads((d / "export.json").read_text(encoding="utf-8"))); done.append(d)
    write_index(root)
    return done


def scan_key(scan: dict, fallback: dt.datetime) -> str:
    """The primary key of a scan: its creation time in UTC, compact ISO (20261016T220501Z), from the scan record."""
    raw = str(scan.get("created_at") or "")
    try:
        when = dt.datetime.fromisoformat(raw.replace("Z", "+00:00")) if raw else fallback
    except ValueError:
        when = fallback
    if when.tzinfo is None:
        when = when.replace(tzinfo=dt.timezone.utc)
    return when.astimezone(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def slugify(seed: str | None, when: dt.datetime, scan: dict | None = None) -> str:
    """Folder name: the scan's date-time key first (sorts chronologically, unique per scan), then the seed."""
    base = re.sub(r"[^a-z0-9]+", "-", (seed or "seedless").lower()).strip("-")[:40] or "seedless"
    return f"{scan_key(scan or {}, when)}-{base}"


def run(root: Path, *, seed: str | None, platforms: list[str], people: int | None, slug: str | None, wait_seconds: int,
        client: Client | None = None, caps: dict | None = None, ledger: Path | None = None, now: dt.datetime | None = None,
        poll_seconds: float = 5.0, log=print, scan_id: str | None = None, resume: bool = False) -> dict:
    """Create, plan, start and wait for one scan under the caps; export it; record it. Returns {"export": path, "scan_id": ...}.
    With scan_id, continue a scan this tool already created (a DRAFT is planned and started, a PLANNED one started, a running one
    waited for) instead of creating a new one; the caps are checked the same way."""
    caps = caps if caps is not None else limits()
    now = now or dt.datetime.now(dt.timezone.utc)
    rows = read_ledger(ledger)
    if scan_id and any(r.get("event") == "started" and r.get("scan_id") == scan_id for r in rows):
        # continuing a scan this tool already started is not a new start: the weekly and monthly caps do not apply again
        rows = [r for r in rows if r.get("scan_id") != scan_id]
    refusals, request = cap_check(caps, rows, now=now, people=people, platforms=platforms)
    if refusals:
        raise RuntimeError("refused by the department caps: " + "; ".join(refusals))
    c = client or Client()
    adm = c.admission()
    if adm.get("active_scan_id") and adm.get("active_scan_id") != scan_id:
        raise RuntimeError(f"TLPP already has an active scan {adm['active_scan_id']}; wait for it or cancel it in the app")
    if scan_id:
        scan = c.get(scan_id)
        admitted = admitted_limits(scan.get("limits"))
        for key, cap_key in (("people_target", "max_people_per_scan"), ("posts_cap", "max_posts_per_scan"), ("time_cap_seconds", "max_time_seconds_per_scan"), ("api_call_cap", "max_api_calls_per_scan")):
            if admitted.get(key) is not None and float(admitted[key]) > float(caps.get(cap_key, admitted[key])):
                raise RuntimeError(f"scan {scan_id} has {key}={admitted[key]}, above the department cap {cap_key}={caps[cap_key]}")
        seed, platforms = scan.get("seed"), list(scan.get("platforms") or platforms)
        slug = slug or next((r.get("slug") for r in reversed(read_ledger(ledger)) if r.get("scan_id") == scan_id and r.get("slug")), None) or slugify(seed, now, scan)
        log(f"continuing scan {scan_id}: {scan.get('status')}/{scan.get('phase')}")
    else:
        log(f"caps ok: {request['people_target']} people, {request['posts_cap']} posts, ${request['cost_cap_usd']}, {request['time_cap_seconds']}s, platforms {', '.join(platforms)}")
        scan = c.create(seed, platforms, request, seedless=seed is None)
        scan_id = scan["id"]
        slug = slug or slugify(seed, now, scan)
        append_ledger({"event": "created", "scan_id": scan_id, "slug": slug, "seed": seed, "platforms": platforms, "request": request,
                       "created_at": now.isoformat(), "week": iso_week(now)}, ledger)
        log(f"created scan {scan_id}; planning")
    if scan.get("status") == "DRAFT":
        c.plan(scan_id)
        scan = c.get(scan_id)
    if scan.get("status") in ("PLANNED", "DRAFT"):
        c.start(scan_id)
        append_ledger({"event": "started", "scan_id": scan_id, "slug": slug, "started_at": now.isoformat(), "week": iso_week(now)}, ledger)
        log("started; waiting")
    elif scan_id and resume and resumable(scan):
        # a PARTIAL or quarantined job keeps its checkpointed work; the application's resume continues it (completed attempts replay from cache)
        log(f"{scan.get('status')} at {scan.get('phase')} ({scan.get('failure_code')}); resuming")
        c.resume(scan_id)
        append_ledger({"event": "resumed", "scan_id": scan_id, "slug": slug, "phase": scan.get("phase"), "failure_code": scan.get("failure_code"), "at": now.isoformat()}, ledger)
    elif scan.get("status") in TERMINAL:
        log(f"already {scan.get('status')}; exporting")
    else:
        log(f"already {scan.get('status')}/{scan.get('phase')}; waiting")
    deadline = time.monotonic() + wait_seconds
    resumed = 0
    while True:
        scan = c.get(scan_id)
        if resume and resumed < 3 and resumable(scan):
            # an interrupted or state-checked attempt leaves the job PARTIAL, a rejected cluster or needs output leaves it
            # QUARANTINED; both are resumable: try up to three times per run
            resumed += 1
            log(f"{scan.get('status')} at {scan.get('phase')} ({scan.get('failure_code')}); resuming ({resumed}/3)")
            try:
                c.resume(scan_id)
                append_ledger({"event": "resumed", "scan_id": scan_id, "slug": slug, "phase": scan.get("phase"), "failure_code": scan.get("failure_code"), "n": resumed}, ledger)
            except RuntimeError as e:
                log(f"resume refused: {e}"); break
            time.sleep(poll_seconds)
            continue
        if scan.get("status") in TERMINAL:
            break
        if scan.get("status") == "QUARANTINED":
            # the application holds the job for the owner: a rejected judge batch, malformed gateway output, or a resumable
            # quarantine when --resume was not given or its three tries are spent; there is nothing to export yet
            hint = "resume it with --resume" if resumable(scan) else "the owner reviews it in the application"
            log(f"QUARANTINED at {scan.get('phase')} ({scan.get('failure_code')}); {hint}")
            append_ledger({"event": "quarantined", "scan_id": scan_id, "slug": slug, "phase": scan.get("phase"), "failure_code": scan.get("failure_code")}, ledger)
            return {"scan_id": scan_id, "export": None, "status": "QUARANTINED"}
        if time.monotonic() > deadline:
            log(f"still {scan.get('status')}/{scan.get('phase')} after {wait_seconds}s; export it later with: scanner export . {scan_id}")
            append_ledger({"event": "waiting", "scan_id": scan_id, "slug": slug, "status": scan.get("status"), "phase": scan.get("phase")}, ledger)
            return {"scan_id": scan_id, "export": None, "status": scan.get("status")}
        time.sleep(poll_seconds)
    path = _export(root, c, scan, slug, caps, ledger, now)
    log(f"{scan.get('status')}: exported {path.relative_to(root)}")
    return {"scan_id": scan_id, "export": path, "status": scan.get("status")}


def _export(root: Path, c: Client, scan: dict, slug: str, caps: dict, ledger: Path | None, now: dt.datetime) -> Path:
    report = c.report(scan["id"])
    proposals = c.proposals(scan["id"])
    export = build_export(scan, report, proposals, caps, exported_at=now.isoformat())
    path = write_export(root, slug, export)
    append_ledger({"event": "exported", "scan_id": scan["id"], "slug": slug, "status": scan.get("status"), "people": export["counts"]["people"],
                   "personas": export["counts"]["personas"], "needs": export["counts"]["needs"], "cost_usd": scan.get("cost_usd"),
                   "api_calls": scan.get("api_calls"), "exported_at": now.isoformat(), "path": str(path.relative_to(root))}, ledger)
    return path


def export_existing(root: Path, scan_id: str, slug: str | None = None, *, client: Client | None = None, caps: dict | None = None,
                    ledger: Path | None = None, now: dt.datetime | None = None) -> Path:
    c = client or Client()
    now = now or dt.datetime.now(dt.timezone.utc)
    scan = c.get(scan_id)
    if scan.get("status") not in TERMINAL:
        raise RuntimeError(f"scan {scan_id} is {scan.get('status')}/{scan.get('phase')}, not finished")
    return _export(root, c, scan, slug or slugify(scan.get("seed"), now, scan), caps if caps is not None else limits(), ledger, now)


def status(root: Path, *, client: Client | None = None, caps: dict | None = None, ledger: Path | None = None, now: dt.datetime | None = None) -> dict:
    caps = caps if caps is not None else limits()
    now = now or dt.datetime.now(dt.timezone.utc)
    rows = read_ledger(ledger)
    refusals, request = cap_check(caps, rows, now=now, people=None, platforms=list(caps.get("platforms") or []))
    out = {"caps": caps, "week": iso_week(now), "scans_this_week": sum(1 for r in rows if r.get("event") == "started" and r.get("week") == iso_week(now)),
           "scans_this_month": sum(1 for r in rows if r.get("event") == "started" and str(r.get("started_at", ""))[:7] == now.strftime("%Y-%m")),
           "next_request": request, "refusals": refusals}
    try:
        out["admission"] = (client or Client()).admission()
    except RuntimeError as e:
        out["admission"] = {"error": str(e)}
    return out


def main(argv: list[str]) -> int:
    flags = {f.split("=", 1)[0]: (f.split("=", 1)[1] if "=" in f else "") for f in argv[1:] if f.startswith("--")}
    args = [a for a in argv[1:] if not a.startswith("--")]
    mode = args[0] if args and args[0] in ("status", "run", "export", "ledger", "render") else "status"
    if args and args[0] == mode:
        args = args[1:]
    root = Path(args[0]).resolve() if args and Path(args[0]).is_dir() else Path(".").resolve()
    rest = args[1:] if args and Path(args[0]).is_dir() else args
    base = flags.get("--base") or DEFAULT_BASE
    try:
        if mode == "status":
            print(json.dumps(status(root, client=Client(base)), indent=1, ensure_ascii=False)); return 0
        if mode == "ledger":
            for r in read_ledger():
                print(json.dumps(r, ensure_ascii=False))
            return 0
        if mode == "run":
            if rest:
                # 2026-10-17: "--scan-id <id>" (a space, not "=") once left the id as a stray argument and the tool started a
                # new seedless scan instead of resuming; every option takes "=" and run accepts no positional argument.
                print(f"error: unexpected argument {rest[0]!r}; options take the form --scan-id=<id> (and --seed=..., --people=...)")
                return 2
            seed = flags.get("--seed") or None
            platforms = [p for p in (flags.get("--platforms") or ",".join(limits().get("platforms") or [])).split(",") if p]
            people = int(flags["--people"]) if flags.get("--people") else None
            out = run(root, seed=seed, platforms=platforms, people=people, slug=flags.get("--slug"), wait_seconds=int(flags.get("--wait-seconds") or 2400), client=Client(base),
                      scan_id=flags.get("--scan-id") or None, resume="--resume" in flags)
            return 0 if out["export"] else 3
        if mode == "render":
            for d in render(root, rest[0] if rest else None):
                print(f"rendered {d.relative_to(root)}")
            return 0
        if mode == "export":
            if not rest:
                print("usage: scanner export [root] <scan-id> [--slug=...]"); return 2
            path = export_existing(root, rest[0], flags.get("--slug"), client=Client(base))
            print(f"exported {path.relative_to(root)}"); return 0
    except RuntimeError as e:
        print(f"error: {e}"); return 1
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
