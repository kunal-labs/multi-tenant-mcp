#!/usr/bin/env bash
set -euo pipefail

./scripts/check-repo-tidiness.sh

echo "Running experiment verification test suite (timeout: 90s)..."
if command -v timeout >/dev/null 2>&1; then
  timeout -k 5 90s python3 -m unittest discover -s tests -p "test_*.py" -v
else
  python3 -m unittest discover -s tests -p "test_*.py" -v
fi
