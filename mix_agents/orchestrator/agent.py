"""Entry point for `adk web` / `adk run` (they look for `root_agent`)."""
from mix_agents.orchestrator.app import build_app

app = build_app()
root_agent = app.root_agent
