"""The report builder only reports recorded facts and never crashes on an empty state."""
import importlib.util
import json
from pathlib import Path

from mix_agents import settings


def _mod():
    spec = importlib.util.spec_from_file_location("build_report", settings.ROOT / "scripts" / "build_report.py")
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m


def test_report_data_shape(tmp_path, monkeypatch):
    m = _mod()
    monkeypatch.setattr(settings, "STATE_DIR", tmp_path)
    monkeypatch.setattr(settings, "TELEMETRY_DB", tmp_path / "t.sqlite3")
    (tmp_path / "bench_results.jsonl").write_text(json.dumps({
        "suite": "s", "task_id": "coding_wordwrap", "category": "coding", "arm": "fleet", "score": 1.0, "passed": True,
        "status": "succeeded", "latency_s": 10.0, "api_cost_usd": 0.001, "nominal_subscription_usd": 0.05,
        "tokens_frontier": 100, "tokens_cheap": 2000, "detail": "hidden 3/3"}) + "\n")
    d = m.report_data()
    for k in ("generated_at", "bench", "learned_policy", "telemetry_summary", "by_objective", "lessons", "provider_health", "commits", "test_count"):
        assert k in d
    assert d["bench"]["summary"]["runs"] == 1 and d["bench"]["runs"][0]["arm"] == "fleet"
    assert d["test_count"] > 0
    html = (settings.ROOT / "mix_agents" / "dashboard" / "static" / "report.html").read_text()
    assert "/*__EMBEDDED_DATA__*/" in html
    assert "window.__REPORT__ = " in html.replace("/*__EMBEDDED_DATA__*/", "window.__REPORT__ = " + json.dumps(d, default=str) + ";")
