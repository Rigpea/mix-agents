#!/bin/zsh
# Overnight measurement of the board (owner's go-ahead 2026-10-07): engineering suites only, board pipeline vs GPT alone.
# Waits until START (local time), keeps the Mac awake with caffeinate, logs to state/local/bench_<suite>.log, records the
# Codex weekly window before and after so the allowance cost per suite is a measured number.
#   nohup scripts/bench_overnight.sh [START_HHMM] [SUITE] &
set -u
cd "$(dirname "$0")/.."
START=${1:-2300}
SUITE=${2:-board1}
LOG=state/local/bench_${SUITE}.log
export -n ANTHROPIC_API_KEY CLAUDECODE 2>/dev/null
unset ANTHROPIC_API_KEY CLAUDECODE
mkdir -p state/local
{
  echo "[$(date)] waiting until $START for suite $SUITE"
  while [ "$(date +%H%M)" -lt "$START" ]; do sleep 60; done
  echo "[$(date)] start"
  echo "--- codex window / budget before ---"; uv run python scripts/fleet.py status 2>&1 | grep -E "^budget|^codex"
  # 1. prove the harness with two seats on one trivial task per arm before judging anything
  uv run python scripts/fleet.py bench --suite "${SUITE}-proof" --tasks coding_slugify --arms fleet,gpt_direct,gpt_astra_direct 2>&1
  # 2. main suite: engineering categories, board pipeline + GPT alone (33 tasks x 3 arms; design = architecture Q&A, not UI)
  uv run python scripts/fleet.py bench --suite "$SUITE" --categories coding,debugging,explanation,maths,design --arms fleet,gpt_direct,gpt_astra_direct 2>&1
  echo "--- codex window / budget after main ---"; uv run python scripts/fleet.py status 2>&1 | grep -E "^budget|^codex"
  # 3. long tasks last (slow): board pipeline + GPT workhorse alone
  uv run python scripts/fleet.py bench --suite "${SUITE}-long" --categories long --arms fleet,gpt_direct 2>&1
  echo "--- codex window / budget after long ---"; uv run python scripts/fleet.py status 2>&1 | grep -E "^budget|^codex"
  uv run python scripts/fleet.py learn 2>&1 | tail -20
  uv run python scripts/fleet.py report-build 2>&1 | tail -5
  echo "[$(date)] done"
} 2>&1 | caffeinate -i tee -a "$LOG"
