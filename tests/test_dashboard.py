import json
import time

import pytest
from fastapi.testclient import TestClient

from mix_agents.dashboard import build_state, create_app
from mix_agents.orchestrator.agents import FleetContext, build_fleet_director
from mix_agents.routing import Router
from mix_agents.state import RuntimeAvailability, Task, TaskStore
from mix_agents.telemetry import ExecutionRecord, TelemetryStore
from tests.conftest import FakeClient, ok_result
from tests.test_orchestrator import FakeRuntime, run_request


@pytest.fixture
def fleet(cmap, guard):
    ts = TelemetryStore()
    clients = {"cheap/model": FakeClient([ok_result(content="done")]), "pricey/model": FakeClient([])}
    router = Router(cmap, guard, ts, client_factory=lambda c: clients[c.model], has_key=lambda k: True)
    store = TaskStore()
    rts = {"technical_manager": FakeRuntime("technical_manager", ["Plan"])}
    return FleetContext(router=router, store=store, availability=RuntimeAvailability(store), telemetry=ts, runtimes=rts)


def test_activity_rows_are_written_by_agents_and_served(fleet):
    director = build_fleet_director(fleet)
    import asyncio
    asyncio.run(run_request(director, {"title": "add fn", "required_role": "coding_worker", "task_class": "feature_coding", "prompt": "x"}))
    acts = fleet.telemetry.activities()
    assert len(acts) == 1 and acts[0]["role"] == "coding_worker" and acts[0]["status"] == "succeeded"
    assert acts[0]["model"] == "cheap/model" and acts[0]["cost_usd"] == pytest.approx(0.001)
    st = build_state(fleet)
    assert st["activity"][0]["floor"] == "workers" and st["tasks"][0]["status"] == "succeeded"
    assert st["budget"]["spent_usd"] == pytest.approx(0.001)
    assert st["summary"][0]["model"] == "cheap/model"


def test_state_marks_limited_runtimes_and_floors(fleet):
    fleet.availability.mark_limited("claude_code:claude-fable-5-1", resets_at=time.time() + 600, limit_type="five_hour", reason="x")
    fleet.telemetry.set_activity("mgr-1", role="technical_manager", model="claude-opus-5-5", status="running", detail="decompose")
    st = build_state(fleet)
    assert st["runtimes"][0]["status"] == "unavailable" and "usage resets at" in st["runtimes"][0]["message"]
    assert st["activity"][0]["floor"] == "management" and st["activity"][0]["elapsed_s"] >= 0


def test_http_endpoints(fleet):
    client = TestClient(create_app(fleet))
    assert "Fleet Command Center" in client.get("/").text
    data = client.get("/api/state").json()
    assert set(data) >= {"budget", "runtimes", "activity", "tasks", "summary", "routing", "lessons", "recent"}
