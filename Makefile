.PHONY: setup
# Editable install of the fleet into .venv (rollback: .venv/bin/python3 -m pip uninstall -y mix-agents)
setup:
	bash scripts/setup.sh
