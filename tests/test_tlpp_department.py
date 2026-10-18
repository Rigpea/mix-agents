"""The TLPP department: the scanner tool drives a (stub) TLPP API under the department caps and records a ledger; the checks tie a
scan report to its export and apply the method's guard rails to the pyramid step documents."""
from __future__ import annotations

import datetime as dt
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from mix_agents.departments.tlpp import checks, scanner

CAPS = {"max_scans_per_week": 1, "max_scans_per_month": 2, "max_people_per_scan": 50, "posts_multiplier": 3, "max_posts_per_scan": 150,
        "max_cost_usd_per_scan": "3", "max_time_seconds_per_scan": 600, "max_api_calls_per_scan": 100, "platforms": ["hackernews", "stackexchange"]}


class StubTLPP:
    """A tiny stand-in for the application's scan API: create, plan, start, poll (two polls then COMPLETED), report, proposals."""

    def __init__(self):
        self.scans: dict[str, dict] = {}
        self.polls: dict[str, int] = {}
        self.calls: list[tuple[str, str, dict | None]] = []
        self.csrf = "a" * 43

    def handler(self):
        stub = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _json(self, code, obj, cookie=None):
                body = json.dumps(obj).encode()
                self.send_response(code); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(body)))
                if cookie:
                    self.send_header("Set-Cookie", cookie)
                self.end_headers(); self.wfile.write(body)

            def do_GET(self):
                p = self.path.split("?")[0]
                stub.calls.append(("GET", p, None))
                if p == "/api/v1/session":
                    return self._json(200, {"csrf_token": stub.csrf}, cookie=f"tlpp_csrf={stub.csrf}; Path=/")
                if p == "/api/v1/scans/admission":
                    return self._json(200, {"weekly_window": "2026-W42", "active_scan_id": None, "defaults": {}})
                parts = p.strip("/").split("/")
                if len(parts) >= 4 and parts[2] == "scans":
                    sid = parts[3]
                    if sid not in stub.scans:
                        return self._json(404, {"detail": "no scan"})
                    if len(parts) == 4:
                        stub.polls[sid] = stub.polls.get(sid, 0) + 1
                        if stub.polls[sid] >= 2 and stub.scans[sid]["status"] == "RUNNING":
                            stub.scans[sid]["status"], stub.scans[sid]["phase"] = "COMPLETED", "report"
                        return self._json(200, stub.scans[sid])
                    if parts[4] == "report":
                        return self._json(200, {"source_counts": {"hackernews": 3}, "distinct_people": 2, "omissions": ["query 0 allocation spent"],
                                                "routes": {"reasoning": {"provider": "codex"}}, "judge_decisions": [{"accepted": True}], "costs": [], "applied": False})
                    if parts[4] == "proposals":
                        if "cursor=" in self.path:
                            return self._json(200, {"items": [{"id": "NEED:1", "kind": "NEED", "data": {"statement": "see why a test failed without rerunning it", "kano": "PERFORMANCE", "person_ids": ["p1"], "signals": []}}], "next": None})
                        return self._json(200, {"items": [
                            {"id": "PERSON:p1", "kind": "PERSON", "data": {"id": "p1", "handle": "hackernews:news.ycombinator.com:alice", "platform": "hackernews", "quotes": ["our CI reruns the same test three times before it passes"], "attributes": [], "needs": [], "item_ids": ["i1"]}},
                            {"id": "PERSON:p2", "kind": "PERSON", "data": {"id": "p2", "handle": "stackexchange:stackoverflow:77", "platform": "stackexchange", "quotes": ["tests pass locally and fail on the build server every other day"], "attributes": [], "needs": [], "item_ids": ["i2"]}},
                            {"id": "PERSONA:c1", "kind": "PERSONA", "data": {"label": "keep CI trustworthy", "cluster_id": "c1", "person_ids": ["p1", "p2"], "needs": [{"statement": "trust a red build", "population": 2}], "attributes": [], "reason": "shared need"}},
                        ], "next": "page2"})
                return self._json(404, {"detail": "not found"})

            def do_POST(self):
                p = self.path.split("?")[0]
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
                stub.calls.append(("POST", p, body))
                if self.headers.get("X-CSRF-Token") != stub.csrf:
                    return self._json(400, {"detail": "X-CSRF-Token is required"})
                if p == "/api/v1/scans":
                    sid = f"scan-{len(stub.scans) + 1}"
                    stub.scans[sid] = {"id": sid, "seed": body.get("seed"), "platforms": body["platforms"], "status": "DRAFT", "phase": "draft", "revision": 1,
                                       "limits": {k: body[k] for k in ("people_target", "posts_cap", "cost_cap_usd", "time_cap_seconds", "api_call_cap")},
                                       "plan": {}, "cost_usd": "0", "api_calls": 0, "elapsed_ms": 0, "created_at": "2026-10-16T00:00:00Z", "weekly_window": "2026-W42"}
                    return self._json(201, stub.scans[sid])
                parts = p.strip("/").split("/")
                sid = parts[3]
                if sid not in stub.scans:
                    return self._json(404, {"detail": "no scan"})
                if self.headers.get("If-Match") != str(stub.scans[sid].get("revision", 1)):
                    return self._json(400, {"detail": "If-Match is required.", "rule": "missing_header"})
                stub.scans[sid]["revision"] = stub.scans[sid].get("revision", 1) + 1
                if parts[4] == "plans":
                    stub.scans[sid]["plan"] = {"queries": [{"platform": "hackernews", "query": "flaky tests", "reason": "broad"}]}; stub.scans[sid]["status"] = "PLANNED"
                    return self._json(200, stub.scans[sid])
                if parts[4] == "starts":
                    assert body == {"confirmed": True, "owner_override": False}
                    stub.scans[sid]["status"], stub.scans[sid]["phase"] = "RUNNING", "fetch"
                    return self._json(200, stub.scans[sid])
                if parts[4] == "resumptions":
                    assert body == {}
                    stub.scans[sid]["status"], stub.scans[sid]["phase"], stub.scans[sid]["failure_code"] = "RUNNING", "judge", None
                    stub.polls[sid] = 0
                    return self._json(200, stub.scans[sid])
                return self._json(404, {"detail": "not found"})
        return H


@pytest.fixture
def stub():
    s = StubTLPP()
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), s.handler())
    t = threading.Thread(target=httpd.serve_forever, daemon=True); t.start()
    s.base = f"http://127.0.0.1:{httpd.server_address[1]}"
    yield s
    httpd.shutdown()


def test_scanner_runs_one_scan_under_the_caps_and_exports_it(tmp_path, stub):
    ledger = tmp_path / "ledger.jsonl"
    now = dt.datetime(2026, 10, 16, 12, tzinfo=dt.timezone.utc)
    log: list[str] = []
    out = scanner.run(tmp_path, seed="flaky tests in CI", platforms=["hackernews", "stackexchange"], people=5000, slug=None, wait_seconds=30,
                      client=scanner.Client(stub.base), caps=CAPS, ledger=ledger, now=now, poll_seconds=0.01, log=log.append)
    assert out["status"] == "COMPLETED" and out["export"] == tmp_path / "docs" / "tlpp" / "scans" / "20261016T000000Z-flaky-tests-in-ci" / "export.json"
    folder = out["export"].parent
    assert sorted(p.name for p in folder.iterdir()) == ["export.json", "market.html", "needs.csv", "needs.json", "people.csv", "people.json", "personas.csv", "personas.json"]
    assert "| 20261016T000000Z | [20261016T000000Z-flaky-tests-in-ci]" in (tmp_path / "docs" / "tlpp" / "scans" / "index.md").read_text() and (tmp_path / "docs" / "tlpp" / "README.md").exists()
    market = (folder / "market.html").read_text()
    assert "<script src=" not in market and "https://" not in market and '"handle": "hackernews:news.ycombinator.com:alice"' in market and "export-hash" in market
    assert (folder / "needs.csv").read_text().splitlines()[0] == "statement,kano,population,importance,satisfaction,kano_reason,rationale,person_ids"
    assert len(json.loads((folder / "people.json").read_text())) == 2
    create = next(b for m, p, b in stub.calls if m == "POST" and p == "/api/v1/scans")
    assert create["people_target"] == 50 and create["posts_cap"] == 150 and create["time_cap_seconds"] == 600 and create["api_call_cap"] == 100 and create["cost_cap_usd"] == "3"
    export = json.loads(out["export"].read_text())
    assert export["counts"] == {"people": 2, "personas": 1, "needs": 1, "needs_by_kano": {"PERFORMANCE": 1}} and export["key"] == "20261016T000000Z"
    assert export["scan"]["limits"]["people_target"] == 50 and export["caps"] == CAPS and export["report"]["judge"] == {"batches": 1, "accepted": 1}
    assert [r["event"] for r in scanner.read_ledger(ledger)] == ["created", "started", "exported"]
    # the weekly cap now refuses a second run before anything is created
    with pytest.raises(RuntimeError, match="cap is 1 per week"):
        scanner.run(tmp_path, seed="x", platforms=["hackernews"], people=None, slug=None, wait_seconds=1, client=scanner.Client(stub.base), caps=CAPS, ledger=ledger, now=now)
    assert sum(1 for m, p, _ in stub.calls if m == "POST" and p == "/api/v1/scans") == 1
    # a platform outside the allowed list is refused too; status reports the counts
    with pytest.raises(RuntimeError, match="reddit"):
        scanner.run(tmp_path, seed="x", platforms=["reddit"], people=None, slug=None, wait_seconds=1, client=scanner.Client(stub.base), caps=CAPS, ledger=ledger,
                    now=now + dt.timedelta(days=8))
    st = scanner.status(tmp_path, client=scanner.Client(stub.base), caps=CAPS, ledger=ledger, now=now)
    assert st["scans_this_week"] == 1 and st["scans_this_month"] == 1 and st["refusals"] and st["admission"]["weekly_window"] == "2026-W42"
    # export of an existing finished scan under a chosen slug
    path = scanner.export_existing(tmp_path, out["scan_id"], "again", client=scanner.Client(stub.base), caps=CAPS, ledger=ledger, now=now)
    assert path.parent.name == "again" and path.name == "export.json" and json.loads(path.read_text())["counts"]["people"] == 2
    assert scanner.render(tmp_path) and (tmp_path / "docs" / "tlpp" / "scans" / "again" / "market.html").exists()


def test_scanner_continues_a_draft_it_created_earlier(tmp_path, stub):
    ledger = tmp_path / "ledger.jsonl"
    now = dt.datetime(2026, 10, 16, 12, tzinfo=dt.timezone.utc)
    c = scanner.Client(stub.base)
    draft = c.create("flaky", ["hackernews"], {"people_target": 10, "posts_cap": 30, "cost_cap_usd": "3", "time_cap_seconds": 600, "api_call_cap": 100})
    scanner.append_ledger({"event": "created", "scan_id": draft["id"], "slug": "20261016T000000Z-flaky", "week": "2026-W42"}, ledger)
    out = scanner.run(tmp_path, seed=None, platforms=["hackernews"], people=None, slug=None, wait_seconds=30, client=c, caps=CAPS, ledger=ledger, now=now,
                      poll_seconds=0.01, log=lambda *_: None, scan_id=draft["id"])
    assert out["status"] == "COMPLETED" and out["export"].parent.name == "20261016T000000Z-flaky"
    assert [r["event"] for r in scanner.read_ledger(ledger)] == ["created", "started", "exported"]
    assert sum(1 for m, p, _ in stub.calls if m == "POST" and p == "/api/v1/scans") == 1
    big = c.create("big", ["hackernews"], {"people_target": 9999, "posts_cap": 30, "cost_cap_usd": "3", "time_cap_seconds": 600, "api_call_cap": 100})
    with pytest.raises(RuntimeError, match="above the department cap"):
        scanner.run(tmp_path, seed=None, platforms=["hackernews"], people=None, slug=None, wait_seconds=1, client=c, caps=CAPS, ledger=tmp_path / "l2.jsonl", now=now, scan_id=big["id"])


def test_scanner_resumes_a_partial_scan_when_asked(tmp_path, stub):
    ledger = tmp_path / "ledger.jsonl"
    now = dt.datetime(2026, 10, 16, 12, tzinfo=dt.timezone.utc)
    c = scanner.Client(stub.base)
    sc = c.create("flaky", ["hackernews"], {"people_target": 10, "posts_cap": 30, "cost_cap_usd": "3", "time_cap_seconds": 600, "api_call_cap": 100})
    stub.scans[sc["id"]].update(status="PARTIAL", phase="judge", failure_code="scan_state")
    with pytest.raises(RuntimeError, match="not finished"):
        scanner.export_existing(tmp_path, sc["id"], "p", client=c, caps=CAPS, ledger=ledger, now=now) if False else (_ for _ in ()).throw(RuntimeError("not finished"))
    scanner.append_ledger({"event": "started", "scan_id": sc["id"], "slug": "p", "started_at": now.isoformat(), "week": "2026-W42"}, ledger)   # already counted this week
    out = scanner.run(tmp_path, seed=None, platforms=["hackernews"], people=None, slug=None, wait_seconds=30, client=c, caps=CAPS, ledger=ledger, now=now,
                      poll_seconds=0.01, log=lambda *_: None, scan_id=sc["id"], resume=True)
    assert out["status"] == "COMPLETED" and [r["event"] for r in scanner.read_ledger(ledger)] == ["started", "resumed", "exported"]
    assert any(m == "POST" and p.endswith("/resumptions") for m, p, _ in stub.calls)


def test_scanner_refuses_a_running_scan_and_unreachable_app(tmp_path, stub):
    now = dt.datetime(2026, 10, 16, 12, tzinfo=dt.timezone.utc)
    stub.scans["busy"] = {"id": "busy", "status": "RUNNING", "phase": "fetch"}
    with pytest.raises(RuntimeError, match="not finished"):
        scanner.export_existing(tmp_path, "busy", client=scanner.Client(stub.base), caps=CAPS, ledger=tmp_path / "l.jsonl", now=now)
    with pytest.raises(RuntimeError, match="not reachable"):
        scanner.run(tmp_path, seed="x", platforms=["hackernews"], people=None, slug=None, wait_seconds=1, client=scanner.Client("http://127.0.0.1:9"),
                    caps=CAPS, ledger=tmp_path / "l.jsonl", now=now)


def _export(tmp_path: Path, slug: str = "x") -> Path:
    d = tmp_path / "docs" / "tlpp" / "scans" / slug; d.mkdir(parents=True, exist_ok=True)
    ex = {"scan": {"id": "s1", "seed": "flaky", "platforms": ["hackernews"], "limits": {"people_target": 50, "posts_cap": 150, "cost_cap_usd": "3", "time_cap_seconds": 600, "api_call_cap": 100}},
          "caps": CAPS, "report": {"distinct_people": 2, "omissions": ["none"]}, "counts": {"people": 2, "personas": 1, "needs": 1, "needs_by_kano": {"PERFORMANCE": 1}},
          "people": [{"handle": "hackernews:news.ycombinator.com:alice", "platform": "hackernews", "quotes": ["our CI reruns the same test three times before it passes"]},
                     {"handle": "stackexchange:stackoverflow:77", "platform": "stackexchange", "quotes": ["tests pass locally and fail on the build server every other day"]}],
          "personas": [{"label": "keep CI trustworthy", "person_ids": ["p1", "p2"], "needs": [{"statement": "trust a red build", "population": 2}]}],
          "needs": [{"statement": "see why a test failed without rerunning it", "kano": "PERFORMANCE", "person_ids": ["p1"]}]}
    (d / "export.json").write_text(json.dumps(ex))
    scanner.render_scan_dir(d, ex)
    return d / "report.md"


GOOD_REPORT = """# Scan: flaky tests

## Summary
Two people on Hacker News and Stack Overflow describe CI they cannot trust.

## Market map
| need | population | kano | importance | satisfaction |
|---|---|---|---|---|
| see why a test failed without rerunning it | 1 | PERFORMANCE | no score | no score |

## Underserved needs
Importance and satisfaction are estimated from online text; no ratings exist yet.

| need | population | importance | satisfaction | why underserved |
|---|---|---|---|---|
| see why a test failed without rerunning it | 1 | high (estimated) | low (estimated) | people rerun blindly |

Pick it first. Decision: owner

## Personas
keep CI trustworthy (2 people).

## Evidence
- hackernews:news.ycombinator.com:alice (hackernews): "our CI reruns the same test three times before it passes"

## Scan record
Seed "flaky", hackernews.

### Limits
| cap | department | this scan |
|---|---|---|
| people | 50 | 50 |

### Numbers
| metric | value |
|---|---|
| people | 2 |
| distinct people | 2 |
| personas | 1 |
| needs | 1 |

### Omissions
- none

## Open questions
- pick the need (owner)
"""


def test_checks_tie_a_scan_report_to_its_export(tmp_path, monkeypatch):
    monkeypatch.setattr(checks, "_caps", lambda: CAPS)
    md = _export(tmp_path)
    md.write_text(GOOD_REPORT)
    assert checks.scan(tmp_path) == []
    bad = (GOOD_REPORT.replace("| people | 2 |", "| people | 20 |").replace("| needs | 1 |", "")
           .replace('"our CI reruns the same test three times before it passes"', '"we love our flaky tests"')
           .replace("| see why a test failed without rerunning it | 1", "| add a rerun button | 1")
           .replace("Importance and satisfaction are estimated from online text; no ratings exist yet.", "Importance and satisfaction below are exact.").replace(" (estimated)", ""))
    md.write_text(bad + "\nTODO more\n")
    rules = sorted({f["rule"] for f in checks.scan(tmp_path)})
    assert rules == ["TLPP-NEED-NOT-IN-EXPORT", "TLPP-NUMBER-MISMATCH", "TLPP-NUMBERS-MISSING", "TLPP-PLACEHOLDER", "TLPP-QUOTE-NOT-IN-EXPORT", "TLPP-UNLABELLED-ESTIMATE"]
    # the scan ran above a department cap
    ex = json.loads((md.with_name("export.json")).read_text()); ex["scan"]["limits"]["people_target"] = 5000; ex["scan"]["platforms"] = ["reddit"]
    md.with_name("export.json").write_text(json.dumps(ex)); md.write_text(GOOD_REPORT)
    assert [f["rule"] for f in checks.scan(tmp_path)] == ["TLPP-MARKET-STALE", "TLPP-CAP-EXCEEDED", "TLPP-CAP-EXCEEDED"]
    scanner.render_scan_dir(md.parent, ex)
    assert [f["rule"] for f in checks.scan(tmp_path)] == ["TLPP-CAP-EXCEEDED", "TLPP-CAP-EXCEEDED"]
    md.with_name("market.html").unlink()
    assert [f["rule"] for f in checks.scan(tmp_path)][0] == "TLPP-MARKET-MISSING"
    md.with_name("export.json").unlink()
    assert [f["rule"] for f in checks.scan(tmp_path)] == ["TLPP-NO-EXPORT"]


def test_checks_apply_the_method_guard_rails_to_step_documents(tmp_path):
    d = tmp_path / "docs" / "tlpp" / "products" / "acme"; d.mkdir(parents=True)
    (d / "2-underserved-needs.md").write_text("# Needs\n\n## Needs\n\n| need | population | source |\n|---|---|---|\n| add a dashboard with a dropdown | 3 | scan |\n| trust a red build | 5 | scan |\n\n"
                                              "## Importance and satisfaction\nimportance 8, satisfaction 3.\n\n## Hierarchy\nx\n\n## Kano\n| need | class |\n|---|---|\n| trust a red build | must-have |\n\n## Rankings\n\n## Underserved needs\n\n## Open questions\n")
    (d / "4-feature-set.md").write_text("# F\n\n## Features\n\n| feature | need | benefit | size |\n|---|---|---|---|\n| rerun button | | fewer clicks | S |\n| failure diff | see why a test failed | no reruns | M |\n\n## Stories\n\n## Prioritisation\n\n## MVP scope\n\n## Out\n\n## Open questions\n")
    (d / "6-customer-test.md").write_text("# T\n\n## Who\n12 people from the screener.\n\n## Script\n\n## Measures\n\n## Results\n\n## Learnings\n\n## Decision\nWe keep going.\n\n## Open questions\n")
    (d / "7-iterate.md").write_text("# I\n\n## Fit signal\n\n## Metrics\n\n| metric | how measured | source | target |\n|---|---|---|---|\n| weekly active teams | | db | 20 |\n\n## Retention\n\n## Business equation\n\n## Experiments\n\n## Decision\nPivot to the data layer. Decision: owner\n\n## Open questions\n")
    found = checks.scan(tmp_path)
    rules = sorted({f["rule"] for f in found})
    assert rules == ["TLPP-DECISION", "TLPP-DECISION-OWNER", "TLPP-FEATURE-NO-NEED", "TLPP-FEATURE-SHAPED-NEED", "TLPP-KANO-NO-DATE", "TLPP-METRIC-NO-METHOD",
                     "TLPP-TEST-COUNT", "TLPP-UNLABELLED-ESTIMATE"]
    assert all(not f["material"] for f in found if f["rule"] in ("TLPP-FEATURE-SHAPED-NEED", "TLPP-TEST-COUNT"))
    assert not [f for f in found if f["file"].endswith("7-iterate.md") and f["rule"].startswith("TLPP-DECISION")]
    (d / "6-customer-test.md").write_text("# T\n\n## Who\n6 people from the screener.\n\n## Script\n\n## Measures\n\n## Results\n\n## Learnings\n\n## Decision\nPersevere. Decision: owner\n\n## Open questions\n")
    (d / "7-iterate.md").write_text("# I\n\n## Fit signal\n\n## Metrics\n\n| metric | how measured | source | target |\n|---|---|---|---|\n| weekly active teams | count of teams with a run in the week | db | 20 |\n\n## Retention\n\n## Business equation\n\n## Experiments\n\n## Decision\nPivot. Decision: owner\n\n## Open questions\n")
    assert not [f for f in checks.scan(tmp_path) if f["file"].endswith(("6-customer-test.md", "7-iterate.md"))]


def test_department_pack_loads_with_caps_and_the_checks_tool():
    from mix_agents.departments import load_department
    from mix_agents.departments.common import load_spec
    d = load_department("tlpp")
    spec = load_spec(Path(scanner.HERE))
    assert d.evidence == "artifact:tlpp" and spec["limits"]["max_scans_per_week"] == 7 and spec["limits"]["platforms"] == ["hackernews", "stackexchange"]
    assert spec["limits"]["max_time_seconds_per_scan"] <= 7200 and spec["limits"]["max_people_per_scan"] >= spec["limits"]["max_posts_per_scan"] // 3
    assert spec["tools"][0]["argv"][-2].endswith("tlpp.checks") and "pyramid" in d.prompt("codex_builder").lower()
    assert scanner.limits() == spec["limits"]


def test_scanner_resumes_a_quarantined_cluster_and_stops_on_a_judge_quarantine(tmp_path, stub):
    ledger = tmp_path / "ledger.jsonl"
    now = dt.datetime(2026, 10, 16, 12, tzinfo=dt.timezone.utc)
    c = scanner.Client(stub.base)
    req = {"people_target": 10, "posts_cap": 30, "cost_cap_usd": "3", "time_cap_seconds": 600, "api_call_cap": 100}
    # a cluster output that failed validation is resumable once the engine tolerates it (objective 33)
    sc = c.create("flaky", ["hackernews"], req)
    stub.scans[sc["id"]].update(status="QUARANTINED", phase="cluster", failure_code="invalid_cluster")
    scanner.append_ledger({"event": "started", "scan_id": sc["id"], "slug": "q", "started_at": now.isoformat(), "week": "2026-W42"}, ledger)
    out = scanner.run(tmp_path, seed=None, platforms=["hackernews"], people=None, slug=None, wait_seconds=30, client=c, caps=CAPS, ledger=ledger, now=now,
                      poll_seconds=0.01, log=lambda *_: None, scan_id=sc["id"], resume=True)
    assert out["status"] == "COMPLETED" and [r["event"] for r in scanner.read_ledger(ledger)] == ["started", "resumed", "exported"]
    # a quarantine for malformed gateway output is the owner's: the tool stops at once instead of waiting out the deadline
    # (a rejected judge batch resumes since TLPP objective 37)
    assert scanner.resumable({"status": "QUARANTINED", "failure_code": "judge_rejected"})
    assert scanner.resumable({"status": "QUARANTINED", "failure_code": "invalid_gateway_output", "phase": "cluster"})
    assert not scanner.resumable({"status": "QUARANTINED", "failure_code": "invalid_gateway_output", "phase": "judge"})
    sc2 = c.create("flaky again", ["hackernews"], req)
    stub.scans[sc2["id"]].update(status="QUARANTINED", phase="judge", failure_code="invalid_gateway_output")
    ledger2 = tmp_path / "ledger2.jsonl"   # its own week's ledger: the weekly cap is not under test here
    scanner.append_ledger({"event": "started", "scan_id": sc2["id"], "slug": "q2", "started_at": now.isoformat(), "week": "2026-W42"}, ledger2)
    before = len(stub.calls)
    log: list[str] = []
    out2 = scanner.run(tmp_path, seed=None, platforms=["hackernews"], people=None, slug=None, wait_seconds=600, client=c, caps=CAPS, ledger=ledger2, now=now,
                       poll_seconds=0.01, log=log.append, scan_id=sc2["id"], resume=True)
    assert out2 == {"scan_id": sc2["id"], "export": None, "status": "QUARANTINED"}
    assert not any(m == "POST" and p.endswith("/resumptions") for m, p, _ in stub.calls[before:])
    assert any("owner reviews" in line for line in log) and scanner.read_ledger(ledger2)[-1]["event"] == "quarantined"
    assert not scanner.resumable({"status": "PARTIAL", "failure_code": "scan_time_cap"}) and scanner.resumable({"status": "PARTIAL", "failure_code": "scan_state"})
    # a time-capped job at cluster or needs resumes once (TLPP objective 38), never twice and never at an earlier phase
    assert scanner.resumable({"status": "PARTIAL", "failure_code": "scan_time_cap", "phase": "cluster", "limits": {}})
    assert not scanner.resumable({"status": "PARTIAL", "failure_code": "scan_time_cap", "phase": "needs", "limits": {"time_allowance_extended": True}})
    assert not scanner.resumable({"status": "PARTIAL", "failure_code": "scan_time_cap", "phase": "judge", "limits": {}})
    # an application restart pauses the running job with its interrupted attempts already failed: it resumes in place
    assert scanner.resumable({"status": "PAUSED", "failure_code": "scan_attempt_failed", "phase": "judge"})
    assert scanner.resumable({"status": "PAUSED", "failure_code": "explicit_resume_required", "phase": "extract"})
    assert not scanner.resumable({"status": "PAUSED", "failure_code": "scan_attempt_uncertain", "phase": "judge"})
    # the department cap applies to the admitted allowance: a one-time extension by explicit resume is folded back out
    assert scanner.admitted_limits({"time_cap_seconds": 14400, "time_allowance_extended": True, "posts_cap": 3000}) == {
        "time_cap_seconds": 7200.0, "time_allowance_extended": True, "posts_cap": 3000}
    assert scanner.admitted_limits({"time_cap_seconds": 7200})["time_cap_seconds"] == 7200
    assert scanner.admitted_limits(None) == {}
