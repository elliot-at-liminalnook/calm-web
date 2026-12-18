#!/usr/bin/env bash
# Copies your Gemini key into the unpacked extension so you don't have to paste it into the popup.
# The file stays on this machine and is ignored by git.
set -euo pipefail
src="${1:-$HOME/GEMINI_API_KEY}"
dest="$(dirname "$0")/extension/local-key.json"
key="$(tr -d ' \n\r"' < "$src" | sed 's/^.*=//')"
umask 077
printf '{"apiKey":"%s"}\n' "$key" > "$dest"
echo "Wrote $dest"
