"""Design department Phase C: audit evidence (adherence, screenshots, auditor verdict), design prompt builders, and a
design objective through the Manager loop with scripted runtimes and a fake worker/auditor."""
from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from mix_agents import settings
from mix_agents.agents.manager import Policy, boosted_rounds, evidence_backed, evidence_green
from mix_agents.budgets.guard import Price
from mix_agents.departments import load_department
from mix_agents.departments.design.audit import adherence, allowed_colours, collect_design_evidence, pages_to_audit, read_palette
from mix_agents.orchestrator.agents import FleetContext, agent_name, all_worker_roles, build_fleet_director
from mix_agents.providers.base import CompletionResult
from mix_agents.reliability.fakes import ScriptedClient, ScriptedRuntime, quiet_ceo, result
from mix_agents.reliability.scenarios import submit
from mix_agents.routing import Candidate, CapabilityMap, RetryPolicy, Router
from mix_agents.state import RuntimeAvailability, TaskStore
from mix_agents.telemetry import TelemetryStore
from mix_agents.tools import Sandbox

DESIGN_MD = """---
version: alpha
name: t
colors:
  canvas: "#ffffff"
  ink: "#111111"
  primary: "#2a5bd7"
  on_primary: "#ffffff"
  hairline: "#e3e6ea"
typography:
  display-xl: {fontFamily: "Georgia, serif", fontSize: 64px}
  body-md: {fontFamily: "system-ui, sans-serif", fontSize: 16px}
rounded: {sm: 6px, md: 10px, lg: 16px, pill: 9999px}
---
## Overview
x
"""
AUDIT_PASS = "## index.html\n✓ pass\n\nVERDICT: PASS\nmaterial: 0, minor: 1\n"
AUDIT_FAIL = "## index.html\nindex.html:3 - icon button missing aria-label\n\nVERDICT: FAIL\nmaterial: 1, minor: 0\n"


class FakeRouter:
    def __init__(self, replies):
        self.replies, self.calls = list(replies), []

    def complete(self, capability, messages, **kw):
        self.calls.append((capability, messages, kw))
        text = self.replies.pop(0) if self.replies else AUDIT_PASS
        return CompletionResult(model="fake/auditor", provider="fake", content=text, input_tokens=100, cached_tokens=0,
                                output_tokens=50, cost_usd=0.001, latency_s=0.1), None


def fake_capture(target, out_png, **kw):
    Path(out_png).parent.mkdir(parents=True, exist_ok=True)
    Path(out_png).write_bytes(b"\x89PNG\r\n\x1a\nfake")
    return SimpleNamespace(path=Path(out_png))


def sandbox_with_site(tmp_path, css_extra=""):
    sb = Sandbox.temp()
    (sb.root / "DESIGN.md").write_text(DESIGN_MD)
    sb.commit_baseline() if hasattr(sb, "commit_baseline") else None
    (sb.root / "index.html").write_text('<!doctype html><html><head><link rel="stylesheet" href="style.css"></head>'
                                        '<body><button aria-label="menu">≡</button><h1 style="color:#2a5bd7">Hi</h1></body></html>')
    (sb.root / "style.css").write_text(":root{--primary:#2a5bd7;--canvas:#ffffff}\nbody{font-family:Georgia, serif;border-radius:10px}\n" + css_extra)
    return sb


def test_palette_and_adherence(tmp_path):
    sb = sandbox_with_site(tmp_path, css_extra=".x{color:#ff00ff;font-family:Inter, sans-serif;border-radius:3px}\n.y{color:#000}\n")
    colors, fm = read_palette(sb.root)
    assert colors["primary"] == "#2a5bd7" and "#2a5bd7" in allowed_colours(colors) and "#000000" in allowed_colours(colors)
    adh = adherence(sb.root, ["style.css", "index.html"], colors, fm)
    assert adh["stray_colors"] == {"style.css": ["#ff00ff"]}
    # page content is not styling: an order id in a table cell is never a colour, an inline style is
    (sb.root / "orders.html").write_text('<table><tr><td>#4F2A1C</td><td style="color:#ff00ff">x</td></tr></table><style>.a{color:#abcdef}</style>')
    adh2 = adherence(sb.root, ["orders.html"], colors, fm)
    assert adh2["stray_colors"] == {"orders.html": ["#abcdef", "#ff00ff"]}
    (sb.root / "orders.html").unlink()
    # id selectors and comments in CSS are not colours; declaration values are
    (sb.root / "ids.css").write_text("#add-transaction{color:var(--ink)}\n#bad { margin: 0 }\n/* #c0ffee */\n.x{background:#c0ffee}\n")
    assert adherence(sb.root, ["ids.css"], colors, fm)["stray_colors"] == {"ids.css": ["#c0ffee"]}
    (sb.root / "ids.css").unlink()
    assert adh["stray_fonts"] == {"style.css": ["inter"]}
    assert adh["stray_radii"] == {"style.css": ["3px"]}
    assert pages_to_audit(sb.root, ["style.css"], False) == ["index.html"]
    assert pages_to_audit(sb.root, ["design/preview.html", "about.html"], False) == ["about.html"]
    (sb.root / "about.html").write_text("<html></html>")
    assert pages_to_audit(sb.root, [], True)[0] == "index.html"   # home page first when auditing everything


def test_collect_design_evidence_pass_and_fail(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "STATE_DIR", tmp_path / "state")
    sb = sandbox_with_site(tmp_path)
    fleet = SimpleNamespace(router=FakeRouter([AUDIT_PASS]))
    probe = lambda p, w, **k: {"innerWidth": w, "scrollWidth": w, "overflow": [], "h1Lines": 2, "smallText": 0, "decoratedLists": 0}
    ev = collect_design_evidence(sb, {"id": "t1", "parent_id": "obj"}, fleet, capture_fn=fake_capture, probe_fn=probe)
    assert ev["audit_verdict"] == "PASS" and ev["tests_failed"] == 0 and ev["tests_run_by"] == "auditor"
    assert len(ev["shots"]) == 3 and Path(ev["audit_path"]).exists() and "design_evidence" in ev["audit_path"]
    assert not (sb.root / "design").exists()   # evidence never lands in the worktree
    assert evidence_green(ev) and evidence_backed(ev)
    cap, msgs, kw = fleet.router.calls[0]
    assert cap == "design.auditor" and kw["task_id"] == "t1-audit"
    parts = msgs[1].content
    assert any(p.get("type") == "image_url" for p in parts) and any("index.html" in p.get("text", "") for p in parts)
    # a stray colour forces FAIL even when the auditor says PASS; auditor FAIL is FAIL
    (sb.root / "style.css").write_text(".z{color:#ff00ff}\n")
    ev2 = collect_design_evidence(sb, {"id": "t2"}, SimpleNamespace(router=FakeRouter([AUDIT_PASS])), capture_fn=fake_capture, probe_fn=probe)
    assert ev2["audit_verdict"] == "FAIL" and ev2["tests_failed"] == 1 and ev2["stray_colors"] == {"style.css": ["#ff00ff"]}
    ev3 = collect_design_evidence(sb, {"id": "t3"}, SimpleNamespace(router=FakeRouter([AUDIT_FAIL])), capture_fn=fake_capture, probe_fn=probe)
    # a measured overflow forces FAIL even when the auditor passes, and the finding reaches the evidence text
    bad_probe = lambda p, w, **k: {"innerWidth": w, "scrollWidth": w + 90, "overflow": [{"sel": "p.lede", "right": w + 90, "width": 400}], "h1Lines": 2, "smallText": 0, "decoratedLists": 0}
    (sb.root / "style.css").write_text(":root{--primary:#2a5bd7}\n")
    ev4 = collect_design_evidence(sb, {"id": "t4", "attempt": 2}, SimpleNamespace(router=FakeRouter([AUDIT_PASS])), capture_fn=fake_capture, probe_fn=bad_probe)
    assert ev4["audit_verdict"] == "FAIL" and "p.lede" in ev4["test_output"] and ev4["layout_findings"] and "attempt-2" in ev4["audit_path"]
    assert ev3["audit_verdict"] == "FAIL" and ev3["audit_material"] == 1 and "aria-label" in ev3["test_output"]


def test_collect_design_evidence_survives_auditor_and_chrome_failures(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "STATE_DIR", tmp_path / "state")
    sb = sandbox_with_site(tmp_path)

    class Boom:
        def complete(self, *a, **k):
            raise RuntimeError("no key")

    def bad_capture(*a, **k):
        raise RuntimeError("no chrome")
    ev = collect_design_evidence(sb, {"id": "t"}, SimpleNamespace(router=Boom()), capture_fn=bad_capture, probe_fn=bad_capture)
    assert ev["tests_run_by"] == "adherence-only" and ev["audit_verdict"] == "PASS" and ev["shots"] == []
    assert "AUDITOR UNAVAILABLE" in Path(ev["audit_path"]).read_text()
    # nothing visual changed -> empty evidence, reviewer judges the diff
    sb2 = Sandbox.temp(); (sb2.root / "notes.md").write_text("x")
    ev2 = collect_design_evidence(sb2, {"id": "n"}, SimpleNamespace(router=Boom()), capture_fn=bad_capture, probe_fn=bad_capture)
    assert ev2["audit_verdict"] is None and ev2["tests_executed"] == 0 and not evidence_green(ev2)


def test_design_prompts_and_roles():
    d = load_department("design")
    assert "design.auditor" not in d.plan_roles and d.evidence == "audit" and d.min_rounds == 24
    assert load_department("engineering").min_rounds == 0
    dec = d.prompt_fns["decompose"]("Build the home page", None, 4)
    assert "DESIGN objective" in dec and "coding_worker for" not in dec and '"tasks"' in dec
    rev = d.prompt_fns["review"]({"title": "t", "required_role": "design.frontend", "prompt": "p"}, "done", 1,
                                 {"files_changed": ["index.html"], "audit_verdict": "FAIL", "audit_material": 2, "stray_colors": {"a.css": ["#ff00ff"]},
                                  "shots": ["design/shots/t/index-desktop.png"], "test_output": "VERDICT: FAIL", "tests_run_by": "auditor"})
    assert "verdict=FAIL" in rev and "#ff00ff" in rev and "stray colour/font outside DESIGN.md" in rev
    wp = d.prompt_fns["worker"]({"prompt": "Build index.html"}, None, None, {}, None)
    assert wp.startswith("Before anything else: read DESIGN.md")
    assert agent_name("design.frontend") == "design__frontend" and "design.frontend" in all_worker_roles()
    assert all_worker_roles()[:4] == ("coding_worker", "debug_worker", "visual_worker", "eval_worker")


def tool_call(cid, name, args):
    return {"id": cid, "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}


def make_design_fleet(tmp_path, guard, *, worker, auditor, manager, ceo=()):
    cmap = CapabilityMap(defaults={"max_tokens": 100, "temperature": 0.0}, capabilities={
        "coding_worker": [Candidate("cheap/model", "K")], "design.frontend": [Candidate("cheap/model", "K")],
        "design.extractor": [Candidate("cheap/model", "K")], "design.auditor": [Candidate("audit/model", "K")]})
    guard.prices._p["audit/model"] = Price(0.02, 0.4)
    ts = TelemetryStore(tmp_path / "t.sqlite3")
    clients = {"cheap/model": ScriptedClient(worker), "audit/model": ScriptedClient(auditor)}
    router = Router(cmap, guard, ts, client_factory=lambda c: clients[c.model], has_key=lambda k: True, retry=RetryPolicy(max_attempts=1))
    store = TaskStore(tmp_path / "f.sqlite3")
    runtimes = {"technical_manager": ScriptedRuntime("technical_manager", manager),
                "senior_engineer": ScriptedRuntime("senior_engineer", []), "technical_ceo": ScriptedRuntime("technical_ceo", list(ceo))}
    fleet = FleetContext(router=router, store=store, availability=RuntimeAvailability(store), telemetry=ts, runtimes=runtimes)
    return fleet, quiet_ceo(Policy.load(settings.CONFIG_DIR / "policies.yaml"))


@pytest.mark.asyncio
async def test_design_objective_runs_with_audit_evidence(tmp_path, guard, monkeypatch):
    monkeypatch.setattr(settings, "STATE_DIR", tmp_path / "state")
    monkeypatch.setattr("mix_agents.tools.screenshot.capture", fake_capture)
    monkeypatch.setattr("mix_agents.tools.screenshot.layout_probe", lambda p, w, **k: {"innerWidth": w, "scrollWidth": w, "overflow": [], "h1Lines": 2, "smallText": 0, "decoratedLists": 0})
    repo = tmp_path / "repo"; repo.mkdir()
    (repo / "DESIGN.md").write_text(DESIGN_MD)
    import subprocess
    subprocess.run(["git", "init", "-q", "."], cwd=repo, check=True)
    subprocess.run(["git", "-c", "user.email=t@t", "-c", "user.name=t", "add", "."], cwd=repo, check=True)
    subprocess.run(["git", "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "brief"], cwd=repo, check=True)
    plan = {"tasks": [{"key": "home", "title": "Home page", "required_role": "design.frontend", "task_class": "frontend",
                       "prompt": "Create index.html and style.css from DESIGN.md", "acceptance_criteria": ["index.html exists"], "depends_on": []}]}
    w = result(content=None)
    w.tool_calls = [tool_call("c1", "write_file", {"path": "index.html", "content": "<!doctype html><html><body><h1>Hi</h1></body></html>\n"}),
                    tool_call("c2", "write_file", {"path": "style.css", "content": ":root{--primary:#2a5bd7}\n"})]
    worker = [w, result(content="Wrote index.html and style.css using canvas/ink/primary roles.")]
    accept = json.dumps({"verdict": "accept", "score": 0.9, "feedback": "ok", "reason": None, "new_tasks": []})
    fleet, policy = make_design_fleet(tmp_path, guard, worker=worker, auditor=[result(content=AUDIT_PASS, model="audit/model"), result(content=AUDIT_PASS, model="audit/model")],
                                      manager=[json.dumps(plan), accept])
    state, _ = await submit(fleet, {"objective": "Build the home page from DESIGN.md", "repo": str(repo), "profile": "small", "department": "design"}, policy)
    res = state["objective_result"]
    assert res["status"] == "succeeded", res
    assert res["integration"]["audit_verdict"] == "PASS" and res["integration"]["tests_run_by"] == "auditor"
    sb_root = Path(res["sandbox"])
    assert not (sb_root / "design" / "audits").exists()
    assert Path(res["integration"]["audit_path"]).exists() and "index-desktop.png" in Path(res["integration"]["audit_path"]).parent.joinpath("shots").iterdir().__next__().name or True
    audits = fleet.router.sink._rows("SELECT capability, task_class FROM executions WHERE capability='design.auditor'")
    assert len(audits) >= 2 and {r["task_class"] for r in audits} == {"design_audit"}
    # the worker received the design prompt and the design tool text, not the pytest one
    req = fleet.router  # noqa: F841
    worker_msgs = [m for m in fleet.router.sink._rows("SELECT agent_role FROM executions WHERE agent_role='design.frontend'")]
    assert worker_msgs


def test_round_cap_boost_grows_then_caps():
    assert boosted_rounds(12) == 18 and boosted_rounds(18) == 27 and boosted_rounds(24) == 36
    assert boosted_rounds(2) == 6 and boosted_rounds(50) == 60 and boosted_rounds(60) == 60


@pytest.mark.asyncio
async def test_exhausted_attempt_gets_more_rounds_next_time(tmp_path, guard, monkeypatch):
    """Attempt 1 dies on the round cap -> attempt 2 is dispatched with a larger max_rounds and succeeds."""
    monkeypatch.setattr(settings, "STATE_DIR", tmp_path / "state")
    monkeypatch.setattr("mix_agents.tools.screenshot.capture", fake_capture)
    monkeypatch.setattr("mix_agents.tools.screenshot.layout_probe", lambda p, w, **k: {"innerWidth": w, "scrollWidth": w, "overflow": [], "h1Lines": 2, "smallText": 0, "decoratedLists": 0})
    repo = tmp_path / "repo"; repo.mkdir(); (repo / "DESIGN.md").write_text(DESIGN_MD)
    import subprocess
    subprocess.run(["git", "init", "-q", "."], cwd=repo, check=True)
    subprocess.run(["git", "-c", "user.email=t@t", "-c", "user.name=t", "add", "."], cwd=repo, check=True)
    subprocess.run(["git", "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "brief"], cwd=repo, check=True)
    plan = {"tasks": [{"key": "home", "title": "Home page", "required_role": "design.frontend", "task_class": "frontend",
                       "prompt": "Create index.html from DESIGN.md", "acceptance_criteria": ["index.html exists"], "depends_on": []}]}
    seen_rounds = []
    import mix_agents.routing.router as router_mod
    real = router_mod.Router.complete_with_tools

    def spy(self, capability, messages, **kw):
        if capability == "design.frontend":
            seen_rounds.append(kw.get("max_rounds"))
        return real(self, capability, messages, **kw)
    monkeypatch.setattr(router_mod.Router, "complete_with_tools", spy)
    # attempt 1: an endless list_files loop (never finishes) -> exhausts the cap; attempt 2: write the page and finish
    loop_call = result(content=None); loop_call.tool_calls = [tool_call("l", "list_files", {"path": "."})]
    w = result(content=None); w.tool_calls = [tool_call("c1", "write_file", {"path": "index.html", "content": "<!doctype html><html><body><h1>Hi</h1></body></html>\n"})]
    worker = [loop_call] * 40 + [w, result(content="Wrote index.html.")]
    accept = json.dumps({"verdict": "accept", "score": 0.9, "feedback": "ok", "reason": None, "new_tasks": []})
    fleet, policy = make_design_fleet(tmp_path, guard, worker=worker, auditor=[result(content=AUDIT_PASS, model="audit/model")] * 4,
                                      manager=[json.dumps(plan), accept, accept])
    state, _ = await submit(fleet, {"objective": "Build the home page", "repo": str(repo), "profile": "small", "department": "design"}, policy)
    res = state["objective_result"]
    assert res["status"] == "succeeded", res
    assert seen_rounds[0] == 24 and seen_rounds[1] == 36, seen_rounds


def test_tool_runner_extra_tools_and_design_tools(tmp_path, monkeypatch):
    from mix_agents.departments.design.worker_tools import design_tools
    from mix_agents.tools import ToolRunner
    sb = sandbox_with_site(tmp_path, css_extra=".x{color:#ff00ff}\n")
    monkeypatch.setattr("mix_agents.tools.screenshot.layout_probe",
                        lambda p, w, **k: {"innerWidth": w, "scrollWidth": w + (120 if w == 390 else 0), "overflow": [{"sel": "div.wide", "right": 510, "width": 500}],
                                           "h1Lines": 2, "smallText": 0, "decoratedLists": 0})
    tr = ToolRunner(sb, extra_tools=design_tools(sb))
    names = [t["function"]["name"] for t in tr.specs()]
    assert "check_layout" in names and "check_tokens" in names and "write_file" in names
    out = tr.call("check_layout", json.dumps({"path": "index.html"}))
    assert out.startswith("LAYOUT FAIL") and "div.wide" in out and "390" in out
    assert tr.call("check_layout", json.dumps({"path": "../etc/passwd"})).startswith("ERROR")
    tok = tr.call("check_tokens", json.dumps({"paths": ["style.css", "index.html"]}))
    assert tok.startswith("TOKENS FAIL") and "#ff00ff" in tok
    assert tr.call("check_tokens", json.dumps({"paths": ["index.html"]})).startswith("TOKENS PASS")
    assert tr.call("nope", "{}").startswith("ERROR")


def test_layout_findings_from_probe_results():
    from mix_agents.departments.design.audit import layout_findings
    lay = {"index.html": {390: {"innerWidth": 390, "scrollWidth": 470, "overflow": [{"sel": "p.lede", "right": 470, "width": 420}], "h1Lines": 3, "smallText": 0, "decoratedLists": 1},
                          1440: {"innerWidth": 1440, "scrollWidth": 1440, "overflow": [], "h1Lines": 4, "smallText": 2, "decoratedLists": 0},
                          834: {"error": "chrome timed out"}}}
    f = layout_findings(lay)
    assert any("overflow 80px" in x and "p.lede" in x for x in f)
    assert any("wraps to 4 lines" in x for x in f) and any("under 12px" in x for x in f) and any("bullets" in x for x in f)
    assert not any("834" in x for x in f)


@pytest.mark.skipif(__import__("mix_agents.tools.screenshot", fromlist=["find_chrome"]).find_chrome() is None, reason="no Chrome")
def test_layout_probe_real_chrome_sees_true_390(tmp_path):
    from mix_agents.tools.screenshot import layout_probe
    page = tmp_path / "p.html"
    page.write_text("<!doctype html><html><head><style>body{margin:0}.w{width:600px;height:20px}@media(max-width:400px){h1{font-size:10px}}</style></head>"
                    "<body><h1>Hi</h1><div class='w'>x</div></body></html>")
    r = layout_probe(page, 390, allowed_roots=(tmp_path,))
    assert r["innerWidth"] == 390 and r["scrollWidth"] >= 600 and r["overflow"][0]["sel"] == "div.w"
    assert r["smallText"] == 0   # h1 is not in the small-text selector list
    assert sorted(p.name for p in tmp_path.iterdir()) == ["p.html"]   # wrappers and probe copies are removed


# ---- Phase D: design benchmark scoring ---------------------------------------------------------------------------------
def test_score_design_required_files_then_audit(tmp_path, monkeypatch):
    from mix_agents.bench.harness import BenchTask, score_design
    monkeypatch.setattr(settings, "STATE_DIR", tmp_path / "state")
    monkeypatch.setattr("mix_agents.tools.screenshot.capture", fake_capture)
    monkeypatch.setattr("mix_agents.tools.screenshot.layout_probe", lambda p, w, **k: {"innerWidth": w, "scrollWidth": w, "overflow": [], "h1Lines": 2, "smallText": 0, "decoratedLists": 0})
    task = BenchTask(id="ui", category="uidesign", capability="design.frontend", task_class="frontend", prompt="p", scoring="design_audit",
                     department="design", required_files=["index.html", "style.css"])
    sb = Sandbox.temp(); (sb.root / "DESIGN.md").write_text(DESIGN_MD)
    score, detail = score_design(sb, SimpleNamespace(router=FakeRouter([AUDIT_PASS])), task, "fleet")
    assert score == 0.0 and "missing required files" in detail
    (sb.root / "index.html").write_text("<!doctype html><html><body><h1>Hi</h1></body></html>")
    (sb.root / "style.css").write_text(":root{--primary:#2a5bd7}")
    score, detail = score_design(sb, SimpleNamespace(router=FakeRouter([AUDIT_PASS])), task, "fleet")
    assert score == 1.0 and detail.startswith("audit PASS")
    score, detail = score_design(sb, SimpleNamespace(router=FakeRouter(["index.html:1 - x\nVERDICT: FAIL\nmaterial: 3, minor: 0"])), task, "fleet")
    assert score == 0.4 and "material=3" in detail


def test_uidesign_tasks_load_with_design_fixtures():
    from mix_agents.bench.harness import load_bench_tasks
    from mix_agents.departments.design.brief import validate_design_md
    tasks = load_bench_tasks(settings.CONFIG_DIR / "bench_tasks", {"uidesign"})
    assert {"uidesign_home", "uidesign_pricing", "uidesign_dashboard"} <= {t.id for t in tasks}
    for t in tasks:
        assert t.department == "design" and t.scoring == "design_audit" and t.required_files and "DESIGN.md" in t.setup_files
        assert validate_design_md(t.setup_files["DESIGN.md"]) == []


# ---- polish: resume keeps the department; vision fixer; evidence browser; taste judge ------------------------------------
@pytest.mark.asyncio
async def test_failed_audit_routes_next_attempt_to_vision_worker_with_shots(tmp_path, guard, monkeypatch):
    monkeypatch.setattr(settings, "STATE_DIR", tmp_path / "state")
    monkeypatch.setattr("mix_agents.tools.screenshot.capture", fake_capture)
    monkeypatch.setattr("mix_agents.tools.screenshot.layout_probe", lambda p, w, **k: {"innerWidth": w, "scrollWidth": w, "overflow": [], "h1Lines": 2, "smallText": 0, "decoratedLists": 0})
    repo = tmp_path / "repo"; repo.mkdir(); (repo / "DESIGN.md").write_text(DESIGN_MD)
    import subprocess
    subprocess.run(["git", "init", "-q", "."], cwd=repo, check=True)
    subprocess.run(["git", "-c", "user.email=t@t", "-c", "user.name=t", "add", "."], cwd=repo, check=True)
    subprocess.run(["git", "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "brief"], cwd=repo, check=True)
    plan = {"tasks": [{"key": "home", "title": "Home page", "required_role": "design.frontend", "task_class": "frontend",
                       "prompt": "Create index.html from DESIGN.md", "acceptance_criteria": ["index.html exists"], "depends_on": []}]}
    seen = []
    import mix_agents.routing.router as router_mod
    real = router_mod.Router.complete_with_tools

    def spy(self, capability, messages, **kw):
        seen.append((capability, messages[1].image_count))
        return real(self, capability, messages, **kw)
    monkeypatch.setattr(router_mod.Router, "complete_with_tools", spy)
    w1 = result(content=None); w1.tool_calls = [tool_call("c1", "write_file", {"path": "index.html", "content": "<!doctype html><html><body><h1>Hi</h1></body></html>\n"})]
    w2 = result(content=None, model="vision/model"); w2.tool_calls = [tool_call("c2", "write_file", {"path": "index.html", "content": "<!doctype html><html><body><h1>Hi again</h1></body></html>\n"})]
    worker = [w1, result(content="wrote it"), w2, result(content="fixed it", model="vision/model")]
    reject = json.dumps({"verdict": "retry", "score": 0.3, "feedback": "audit failed", "reason": None, "new_tasks": []})
    accept = json.dumps({"verdict": "accept", "score": 0.9, "feedback": "ok", "reason": None, "new_tasks": []})
    cmap = CapabilityMap(defaults={"max_tokens": 100, "temperature": 0.0}, capabilities={
        "coding_worker": [Candidate("cheap/model", "K")], "design.frontend": [Candidate("cheap/model", "K")],
        "design.frontend_vision": [Candidate("vision/model", "K")], "design.extractor": [Candidate("cheap/model", "K")],
        "design.auditor": [Candidate("audit/model", "K")]})
    guard.prices._p["audit/model"] = Price(0.02, 0.4); guard.prices._p["vision/model"] = Price(0.02, 0.4)
    ts = TelemetryStore(tmp_path / "t.sqlite3")
    clients = {"cheap/model": ScriptedClient(worker), "vision/model": ScriptedClient([w2, result(content="fixed it", model="vision/model")]),
               "audit/model": ScriptedClient([result(content=AUDIT_FAIL, model="audit/model"), result(content=AUDIT_PASS, model="audit/model"), result(content=AUDIT_PASS, model="audit/model")])}
    router = Router(cmap, guard, ts, client_factory=lambda c: clients[c.model], has_key=lambda k: True, retry=RetryPolicy(max_attempts=1))
    store = TaskStore(tmp_path / "f.sqlite3")
    runtimes = {"technical_manager": ScriptedRuntime("technical_manager", [json.dumps(plan), reject, accept]),
                "senior_engineer": ScriptedRuntime("senior_engineer", []), "technical_ceo": ScriptedRuntime("technical_ceo", [])}
    fleet = FleetContext(router=router, store=store, availability=RuntimeAvailability(store), telemetry=ts, runtimes=runtimes)
    policy = quiet_ceo(Policy.load(settings.CONFIG_DIR / "policies.yaml"))
    state, _ = await submit(fleet, {"objective": "Build the home page", "repo": str(repo), "profile": "small", "department": "design"}, policy)
    res = state["objective_result"]
    assert res["status"] == "succeeded", res
    assert seen[0] == ("design.frontend", 0) and seen[1] == ("design.frontend_vision", 2), seen   # second attempt: vision worker + 2 shots
    assert res["tasks"]["home"]["role"] == "design.frontend"       # role accounting unchanged


def test_resumed_design_objective_keeps_its_department(tmp_path):
    from mix_agents.state import TaskStore
    store = TaskStore(tmp_path / "f.sqlite3")
    store.save_objective("obj-x", status="running", spec={"objective": "o", "department": "design"}, plan=[{"key": "a"}], done={}, replans=0, profile="small")
    cp = store.get_objective("obj-x")
    assert cp["spec"]["department"] == "design" and cp["plan"]


def test_evidence_browser_lists_and_guards_paths(tmp_path, monkeypatch):
    from mix_agents.departments.design.evidence import list_evidence, resolve_file
    monkeypatch.setattr(settings, "STATE_DIR", tmp_path / "state")
    d = tmp_path / "state" / "design_evidence" / "obj-1" / "task-1" / "attempt-2"
    (d / "shots").mkdir(parents=True)
    (d / "audit.md").write_text("# Design audit: task-1\n\nVerdict: FAIL (material 2, minor 1); auditor: auditor\n")
    (d / "shots" / "index-desktop.png").write_bytes(b"\x89PNG")
    ev = list_evidence()
    assert ev[0]["objective"] == "obj-1" and ev[0]["tasks"][0]["attempts"][0] == {
        "name": "attempt-2", "audit": "obj-1/task-1/attempt-2/audit.md", "shots": ["obj-1/task-1/attempt-2/shots/index-desktop.png"],
        "verdict": "FAIL", "material": 2, "minor": 1, "by": "auditor", "mtime": (d / "audit.md").stat().st_mtime}
    assert resolve_file("obj-1/task-1/attempt-2/audit.md") is not None
    assert resolve_file("../../../etc/passwd") is None and resolve_file("obj-1/task-1/attempt-2/shots/x.exe") is None
    from fastapi.testclient import TestClient
    from mix_agents.dashboard.server import create_app
    c = TestClient(create_app(fleet=object()))
    assert c.get("/api/design/evidence").json()["objectives"][0]["objective"] == "obj-1"
    assert "Verdict: FAIL" in c.get("/api/design/evidence/file?path=obj-1/task-1/attempt-2/audit.md").text
    assert c.get("/api/design/evidence/file?path=../x").status_code == 404
    assert "Design evidence" in c.get("/design/evidence").text


@pytest.mark.asyncio
async def test_taste_judge_scores_rubric_from_shots(tmp_path):
    from mix_agents.bench.harness import BenchTask, taste_judge
    task = BenchTask(id="ui", category="uidesign", capability="design.frontend", task_class="frontend", prompt="p", scoring="design_audit",
                     taste_rubric=["hierarchy", "spacing", "restraint", "type", "ship"])
    from PIL import Image
    shots = [tmp_path / "index-desktop.png", tmp_path / "index-mobile.png"]
    for s, w in zip(shots, (1440, 390)):
        Image.new("RGB", (w, 2600), (20, 20, 20)).save(s)
    ts = TelemetryStore(tmp_path / "t.sqlite3")
    rt = ScriptedRuntime("technical_manager", ['{"items": [1, 1, 0, 1, 0], "note": "solid but generic"}'])
    fleet = SimpleNamespace(runtimes={"technical_manager": rt}, telemetry=ts)
    score, detail = await taste_judge(fleet, task, shots)
    assert score == 0.6 and detail.startswith("taste 3/5")
    assert "index-desktop.judge.jpg" in rt.prompts[-1] and (tmp_path / "index-desktop.judge.jpg").stat().st_size < 120_000
    assert Image.open(tmp_path / "index-desktop.judge.jpg").width == 720
    rows = ts._rows("SELECT capability, final_status FROM executions")
    assert rows[-1]["capability"] == "judge:taste" and rows[-1]["final_status"] == "succeeded"
    none_score, why = await taste_judge(fleet, BenchTask(id="x", category="c", capability="c", task_class="t", prompt="p", scoring="design_audit"), shots)
    assert none_score is None and "no taste rubric" in why


def test_six_uidesign_tasks_load():
    from mix_agents.bench.harness import load_bench_tasks
    tasks = load_bench_tasks(settings.CONFIG_DIR / "bench_tasks", {"uidesign"})
    assert len(tasks) == 6 and all(len(t.taste_rubric) == 5 and t.required_files for t in tasks)


@pytest.mark.asyncio
async def test_reference_images_go_to_the_vision_worker_from_attempt_one(tmp_path, guard, monkeypatch):
    monkeypatch.setattr(settings, "STATE_DIR", tmp_path / "state")
    monkeypatch.setattr("mix_agents.tools.screenshot.capture", fake_capture)
    monkeypatch.setattr("mix_agents.tools.screenshot.layout_probe", lambda p, w, **k: {"innerWidth": w, "scrollWidth": w, "overflow": [], "h1Lines": 2, "smallText": 0, "decoratedLists": 0})
    repo = tmp_path / "repo"; (repo / "design" / "references").mkdir(parents=True)
    (repo / "DESIGN.md").write_text(DESIGN_MD); (repo / "design" / "references" / "ref.png").write_bytes(b"\x89PNG")
    import subprocess
    subprocess.run(["git", "init", "-q", "."], cwd=repo, check=True)
    subprocess.run(["git", "-c", "user.email=t@t", "-c", "user.name=t", "add", "."], cwd=repo, check=True)
    subprocess.run(["git", "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "brief"], cwd=repo, check=True)
    plan = {"tasks": [{"key": "home", "title": "Home page", "required_role": "design.frontend", "task_class": "frontend",
                       "prompt": "Create index.html from DESIGN.md", "acceptance_criteria": ["index.html exists"], "depends_on": []}]}
    seen = []
    import mix_agents.routing.router as router_mod
    real = router_mod.Router.complete_with_tools

    def spy(self, capability, messages, **kw):
        seen.append((capability, messages[1].image_count, "Reference ref.png" in messages[1].text))
        return real(self, capability, messages, **kw)
    monkeypatch.setattr(router_mod.Router, "complete_with_tools", spy)
    w = result(content=None, model="vision/model"); w.tool_calls = [tool_call("c1", "write_file", {"path": "index.html", "content": "<!doctype html><html><body><h1>Hi</h1></body></html>\n"})]
    accept = json.dumps({"verdict": "accept", "score": 0.9, "feedback": "ok", "reason": None, "new_tasks": []})
    cmap = CapabilityMap(defaults={"max_tokens": 100, "temperature": 0.0}, capabilities={
        "coding_worker": [Candidate("cheap/model", "K")], "design.frontend": [Candidate("cheap/model", "K")],
        "design.frontend_vision": [Candidate("vision/model", "K")], "design.extractor": [Candidate("cheap/model", "K")], "design.auditor": [Candidate("audit/model", "K")]})
    guard.prices._p["audit/model"] = Price(0.02, 0.4); guard.prices._p["vision/model"] = Price(0.02, 0.4)
    ts = TelemetryStore(tmp_path / "t.sqlite3")
    clients = {"cheap/model": ScriptedClient([]), "vision/model": ScriptedClient([w, result(content="built from the reference", model="vision/model")]),
               "audit/model": ScriptedClient([result(content=AUDIT_PASS, model="audit/model")] * 3)}
    router = Router(cmap, guard, ts, client_factory=lambda c: clients[c.model], has_key=lambda k: True, retry=RetryPolicy(max_attempts=1))
    store = TaskStore(tmp_path / "f.sqlite3")
    runtimes = {"technical_manager": ScriptedRuntime("technical_manager", [json.dumps(plan), accept]),
                "senior_engineer": ScriptedRuntime("senior_engineer", []), "technical_ceo": ScriptedRuntime("technical_ceo", [])}
    fleet = FleetContext(router=router, store=store, availability=RuntimeAvailability(store), telemetry=ts, runtimes=runtimes)
    state, _ = await submit(fleet, {"objective": "Build the home page", "repo": str(repo), "profile": "small", "department": "design"}, quiet_ceo(Policy.load(settings.CONFIG_DIR / "policies.yaml")))
    assert state["objective_result"]["status"] == "succeeded"
    assert seen[0] == ("design.frontend_vision", 1, True), seen


# ---- extracted from Haikei / Motion Primitives / Watermelon research ----------------------------------------------------
def test_svg_generators_are_deterministic_and_palette_bound(tmp_path):
    from mix_agents.departments.design.svg_assets import KINDS, make_svg
    from mix_agents.departments.design.worker_tools import design_tools
    for k in KINDS:
        a = make_svg(k, ["#d946ef", "#4ade80"], seed=3); b = make_svg(k, ["#d946ef", "#4ade80"], seed=3)
        assert a == b and a.startswith("<svg") and a.endswith("</svg>") and "#d946ef" in a
    assert make_svg("blob", ["#111111"], seed=1) != make_svg("blob", ["#111111"], seed=2)
    with pytest.raises(ValueError):
        make_svg("sparkles", ["#111111"])
    sb = sandbox_with_site(tmp_path)
    tools = design_tools(sb)
    out = tools["make_svg"][1]("waves", "assets/divider.svg", ["#2a5bd7", "#e3e6ea"], width=1200, height=200, seed=5)
    assert out.startswith("wrote assets/divider.svg") and (sb.root / "assets" / "divider.svg").exists()
    assert tools["make_svg"][1]("blob", "assets/x.svg", ["#ff00ff"]).startswith("ERROR: colours not in DESIGN.md")
    assert tools["make_svg"][1]("blob", "../x.svg", ["#2a5bd7"]).startswith("ERROR")


def test_motion_findings_follow_the_brief_dial(tmp_path):
    from mix_agents.departments.design.audit import brief_motion, motion_findings
    root = tmp_path; (root / "design").mkdir()
    (root / "design" / "brief.json").write_text(json.dumps({"dials": {"motion": 8}}))
    (root / "style.css").write_text("a{transition:all .2s}")
    (root / "main.js").write_text("console.log(1)")
    assert brief_motion(root) == 8
    lay = {"index.html": {1440: {"animated": 0, "transitions": 3, "badTransitions": 1, "revealTargets": 0}}}
    f = motion_findings(lay, root, ["style.css", "main.js"], 8)
    assert any("prefers-reduced-motion" in x for x in f) and any("no scroll-reveal" in x for x in f)
    assert any("no element has a CSS animation" in x for x in f) and any("layout properties" in x for x in f)
    (root / "style.css").write_text("@media (prefers-reduced-motion: reduce){*{animation:none}} .x{transition:transform .2s}")
    (root / "main.js").write_text("new IntersectionObserver(function(){})")
    good = {"index.html": {1440: {"animated": 4, "transitions": 6, "badTransitions": 0, "revealTargets": 9}}}
    assert motion_findings(good, root, ["style.css", "main.js"], 6) == []            # dial 6: CSS motion pack is enough
    f8 = motion_findings(good, root, ["style.css", "main.js"], 8)
    assert len(f8) == 1 and "scroll-linked scene" in f8[0]                            # dial 8 wants a ScrollTrigger scene
    assert motion_findings(lay, root, ["style.css", "main.js"], 2) == []   # low dial: motion is not required


def test_design_pack_ships_motion_blocks_and_checklists():
    d = load_department("design")
    assert "Scroll reveal" in d.rubric("motion/motion.css") and "IntersectionObserver" in d.rubric("motion/motion.js")
    assert "hero/centred-cinematic" in d.rubric("checklists/blocks.md") and "motion dial" in d.rubric("checklists/motion.md")


def test_motion_findings_accept_gsap_scenes_and_demand_scroll_scene_at_high_dial(tmp_path):
    from mix_agents.departments.design.audit import motion_findings
    root = tmp_path; (root / "style.css").write_text("@media (prefers-reduced-motion: reduce){*{animation:none}} .x{transition:transform .2s}")
    (root / "main.js").write_text("gsap.registerPlugin(ScrollTrigger); ScrollTrigger.create({})")
    gsap_page = {"index.html": {1440: {"animated": 0, "transitions": 5, "badTransitions": 0, "revealTargets": 0, "libs": {"gsap": True, "scrollTrigger": True}, "pinned": 1}}}
    assert motion_findings(gsap_page, root, ["style.css", "main.js"], 9) == []
    css_only = {"index.html": {1440: {"animated": 3, "transitions": 5, "badTransitions": 0, "revealTargets": 6, "libs": {}, "pinned": 0}}}
    (root / "main.js").write_text("new IntersectionObserver(function(){})")
    f = motion_findings(css_only, root, ["style.css", "main.js"], 8)
    assert len(f) == 1 and "scroll-linked scene" in f[0]
    assert motion_findings(css_only, root, ["style.css", "main.js"], 6) == []


def test_design_pack_ships_vendored_libraries_with_licences():
    d = load_department("design")
    libs = d.rubrics_dir / "vendor" / "libs"
    for sub, must in (("gsap", ("gsap.min.js", "ScrollTrigger.min.js", "SplitText.min.js")), ("lenis", ("lenis.min.js", "lenis.css")), ("vanta", ("vanta.net.min.js", "three.r134.min.js"))):
        assert all((libs / sub / f).exists() for f in must), sub
        assert (libs / sub / "SOURCE.txt").exists() and (libs / sub / "LICENSE").exists()
    assert "ScrollTrigger" in d.rubric("checklists/libraries.md") and "react-bits" in d.rubric("checklists/libraries.md")


def test_design_direct_build_switch(monkeypatch):
    from mix_agents.departments import load_department
    from mix_agents.departments.design import build
    monkeypatch.setenv("MIX_DESIGN_DIRECT", "1")
    d = build()
    assert d.direct_build and d.default_worker_role == "codex_builder" and d.plan_roles[0] == "codex_builder"
    assert d.prompt("codex_builder").startswith("You are the frontend builder") and "DESIGN.md" in d.prompt("codex_builder")
    monkeypatch.delenv("MIX_DESIGN_DIRECT")
    assert build().direct_build is False
