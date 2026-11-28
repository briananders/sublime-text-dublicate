#!/bin/bash
# Use one test/maintainability gate locally, in CI, and for the exact publishing worktree.
set -euo pipefail
cd "$(dirname "$0")/.."
python3 scripts/check-source.py
if [[ -n "${QUALITY_BASE:-}" && ! "$QUALITY_BASE" =~ ^0+$ ]]; then
    python3 scripts/check-source.py --base "$QUALITY_BASE"
fi
python3 -B -m unittest discover -s scripts/release-tests -v
npm audit --audit-level=moderate
npm run lint -- --max-warnings=0
npm run format:check
npm test
