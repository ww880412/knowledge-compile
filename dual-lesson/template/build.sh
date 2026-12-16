#!/bin/bash
# Automatic layout: first-line mode: close-reading -> pair; section.sec -> article;
# only .card -> deck. --layout article|pair|deck overrides this choice.
set -euo pipefail
T="$(cd "$(dirname "$0")" && pwd)"
exec python3 "$T/build.py" "$@"
