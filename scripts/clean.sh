#!/usr/bin/env bash
set -euo pipefail

find . -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
find . -type f -name "*.py[cod]" -delete 2>/dev/null || true
rm -rf results/*.json .pytest_cache 2>/dev/null || true
echo "Cleaned generated artifacts."
