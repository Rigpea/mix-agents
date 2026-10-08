#!/bin/zsh
# One TLPP objective: tlpp_step.sh <department> "<objective text>". Runs on ~/Desktop/TLPP (worktree on a mix/ branch).
# The operator reviews the branch and merges it before the next step; nothing here merges or pushes.
set -u
cd /Users/rigs/Desktop/mix-agents
dept="$1"; shift
echo "[$(date)] START $dept"
env -u ANTHROPIC_API_KEY -u CLAUDECODE uv run python scripts/fleet.py objective "$*" --repo /Users/rigs/Desktop/TLPP --profile medium --department "$dept" 2>&1 | tail -40
echo "[$(date)] END $dept"
( cd /Users/rigs/Desktop/TLPP && echo "unmerged mix branches:" && git branch --list 'mix/*' --no-merged main | sed 's/^[+* ]*//' )
