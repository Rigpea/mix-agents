#!/bin/zsh
# One TLPP objective: tlpp_step.sh <department> <objective text | @objective-file>. Runs on ~/Desktop/TLPP (worktree on a mix/ branch).
# The operator reviews the branch and merges it before the next step; nothing here merges or pushes.
# Prefer the @file form (tlpp-build/objectives/NN-*.txt): the objective text then never sits in any process's argument list.
set -u
cd /Users/rigs/Desktop/mix-agents
dept="$1"; shift
objective="$*"
if [[ "$objective" != @* ]]; then
  tmp="state/local/objective-$dept-$(date +%s).txt"; print -r -- "$objective" > "$tmp"; objective="@$tmp"
fi
echo "[$(date)] START $dept ($objective)"
env -u ANTHROPIC_API_KEY -u CLAUDECODE uv run python scripts/fleet.py objective "$objective" --repo /Users/rigs/Desktop/TLPP --profile medium --department "$dept" 2>&1 | tail -40
echo "[$(date)] END $dept"
( cd /Users/rigs/Desktop/TLPP && echo "unmerged mix branches:" && git branch --list 'mix/*' --no-merged main | sed 's/^[+* ]*//' )
