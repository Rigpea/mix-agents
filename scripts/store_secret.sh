#!/usr/bin/env zsh
# Store a secret from the macOS clipboard into .env without ever printing it.
#
# Usage:  scripts/store_secret.sh QWEN_API_KEY
#   1. Click "Copy" on the provider's key dialog (key lands on the clipboard).
#   2. Run this script. It validates the clipboard looks like a key, writes
#      KEY=value into .env (replacing an existing line), sets .env to 0600,
#      and then clears the clipboard.
# Nothing from the clipboard is echoed to the terminal.
set -euo pipefail
name="${1:?usage: store_secret.sh VAR_NAME [expected-prefix]}"
prefix="${2:-}"
root="$(cd "$(dirname "$0")/.." && pwd)"
envf="$root/.env"

val="$(pbpaste | tr -d '\r\n')"
if [[ -z "$val" ]]; then echo "clipboard is empty; copy the key first"; exit 1; fi
if [[ ${#val} -lt 16 ]]; then echo "clipboard value too short to be a key"; exit 1; fi
if [[ -n "$prefix" && "$val" != "$prefix"* ]]; then
  echo "clipboard value does not start with expected prefix '$prefix'"; exit 1; fi
if [[ "$val" == *[[:space:]]* ]]; then echo "clipboard value contains whitespace"; exit 1; fi

touch "$envf"; chmod 600 "$envf"
tmp="$(mktemp)"; trap 'rm -f "$tmp"' EXIT
grep -v "^${name}=" "$envf" > "$tmp" || true
printf '%s=%s\n' "$name" "$val" >> "$tmp"
cat "$tmp" > "$envf"
printf '' | pbcopy
echo "stored ${name} (${#val} chars) in .env; clipboard cleared"
