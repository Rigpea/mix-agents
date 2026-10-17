#!/bin/zsh
# Daily TLPP scan (owner, 2026-10-17: "run a daily job to do 1000 everyday").
# One scan of 1000 people on the day's seed from tlpp-build/daily-seeds.txt through the department's scanner under the caps in
# mix_agents/departments/tlpp/department.yaml, exported into ~/Desktop/TLPP/docs/tlpp/scans/<slug>/ and committed there on main
# (never pushed); then the tlpp department writes the report on a mix/ branch. The operator reviews and merges; nothing here
# merges or pushes. Scheduled by tlpp-build/launchd/com.rigs.tlpp-daily.plist (03:00 local); a missed run fires on wake.
# Requires the application to admit one scan a day (TLPP_SCAN_ADMISSION_WINDOW=day in the application's own .env, TLPP objective
# 36); otherwise the application refuses the start and the refusal is in the log. The scanner never sends the owner override.
set -u
export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin"
cd /Users/rigs/Desktop/mix-agents || exit 1
log=state/local/tlpp_daily.log
mkdir -p state/local tlpp-build/objectives/daily
echo "[$(date)] START daily scan" >> "$log"

# The application, on loopback only (127.0.0.1, not localhost: Docker Desktop holds *:8000 over IPv6).
if ! curl -fsS http://127.0.0.1:8000/health >/dev/null 2>&1; then
  echo "[$(date)] application not up; starting it" >> "$log"
  ( cd /Users/rigs/Desktop/TLPP && nohup caffeinate -i .venv/bin/uvicorn tlpp.main:app --host 127.0.0.1 --port 8000 >/dev/null 2>&1 & )
  for i in {1..30}; do curl -fsS http://127.0.0.1:8000/health >/dev/null 2>&1 && break; sleep 2; done
  curl -fsS http://127.0.0.1:8000/health >/dev/null 2>&1 || { echo "[$(date)] application did not come up; giving up" >> "$log"; exit 1; }
fi

# The day's seed: the list cycles by calendar day, so a failed day can be rerun with the same seed.
seeds=(${(f)"$(grep -v '^#' tlpp-build/daily-seeds.txt | grep -v '^[[:space:]]*$')"})
n=${#seeds}
(( n > 0 )) || { echo "[$(date)] no seeds in tlpp-build/daily-seeds.txt" >> "$log"; exit 1; }
day=$(( $(date +%s) / 86400 ))
seed=${seeds[$(( day % n + 1 ))]}
echo "[$(date)] seed: $seed" >> "$log"

# One scan: 1000 people, posts cap 3000 (people x multiplier), two hours, parallel extraction; cluster/needs quarantines resume.
caffeinate -i uv run python -m mix_agents.departments.tlpp.scanner run /Users/rigs/Desktop/TLPP \
  --seed="$seed" --people=1000 --platforms=hackernews,stackexchange --wait-seconds=7000 --resume >> "$log" 2>&1
rc=$?
if (( rc != 0 )); then echo "[$(date)] scan did not export (exit $rc); see above" >> "$log"; exit $rc; fi

slug=$(grep '"event": "exported"' state/local/tlpp_scans.jsonl | tail -1 | sed 's/.*"slug": "\([^"]*\)".*/\1/')
[[ -n "$slug" ]] || { echo "[$(date)] exported but no slug in the ledger" >> "$log"; exit 1; }
( cd /Users/rigs/Desktop/TLPP && git add docs/tlpp/scans && git commit -qm "daily scan $slug (scripts/tlpp_daily.sh)" ) >> "$log" 2>&1
echo "[$(date)] committed docs/tlpp/scans/$slug on TLPP main (not pushed)" >> "$log"

# The report, by the tlpp department on a mix/ branch; the operator reviews and merges it.
obj="tlpp-build/objectives/daily/$slug-report.txt"
sed "s#<slug>#$slug#g; s#<seed>#$seed#g" tlpp-build/objectives/daily-report.template.txt > "$obj"
scripts/tlpp_step.sh tlpp "@$obj" >> "$log" 2>&1
echo "[$(date)] END daily scan ($slug)" >> "$log"
