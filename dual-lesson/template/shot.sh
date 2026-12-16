#!/bin/bash
# shot.sh page.html output-dir [card-number ...] [--section s3] [--full] [--q '?sim=3&zoom=1']
set -euo pipefail
T="$(cd "$(dirname "$0")" && pwd)"
exec node "$T/shot.mjs" "$@"
