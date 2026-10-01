import pytest

from mix_agents.reliability import SCENARIOS, run_scenario


@pytest.mark.parametrize("scenario", SCENARIOS, ids=[s.__name__ for s in SCENARIOS])
def test_scenario(scenario, tmp_path):
    r = run_scenario(scenario, tmp_path)
    assert r.passed, f"{r.name}: {r.evidence} violations={[(v.name, v.detail) for v in r.violations]}"
