#!/usr/bin/env bash
# WRITSEAL Git pre-commit hook (zero external dependencies)
# Usage: cp adapters/pre-commit-hook.sh .git/hooks/pre-commit && chmod +x .git/hooks/pre-commit
set -euo pipefail

CHAPTERS_DIR="${WRITSEAL_CHAPTERS_DIR:-chapters}"
STYLE_TRACK="${WRITSEAL_STYLE:-}"

if [ ! -d "$CHAPTERS_DIR" ]; then
  echo "[WRITSEAL] warning: chapters directory '$CHAPTERS_DIR' not found; skipping." >&2
  exit 0
fi

STYLE_ARGS=()
if [ -n "$STYLE_TRACK" ]; then
  STYLE_ARGS=(--style "$STYLE_TRACK")
fi

if command -v writseal >/dev/null 2>&1; then
  writseal check --dir "$CHAPTERS_DIR" "${STYLE_ARGS[@]}" --strict
else
  python3 -B -m ai_fixed.pipeline check --dir "$CHAPTERS_DIR" "${STYLE_ARGS[@]}" --strict
fi
