#!/usr/bin/env bash
# Reproducible venv setup: makes `mix_agents` importable by .venv/bin/python3 from the FLEET source tree
# (editable install), so no workspace copy is ever needed.
# Rollback: .venv/bin/python3 -m pip uninstall -y mix-agents   (or: uv pip uninstall mix-agents)
set -euo pipefail

FLEET_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VENV="${VENV:-$FLEET_ROOT/.venv}"

if [ ! -x "$VENV/bin/python3" ]; then
  python3 -m venv "$VENV"
fi

if command -v uv >/dev/null 2>&1; then
  uv pip install --python "$VENV/bin/python3" -e "$FLEET_ROOT[dev]"
else
  "$VENV/bin/python3" -m pip install -e "$FLEET_ROOT[dev]"
fi

# Verify from a neutral directory with -P (no cwd on sys.path): must resolve under the fleet tree.
cd "$(mktemp -d)"
"$VENV/bin/python3" -P -c 'import mix_agents; print(mix_agents.__file__)'
