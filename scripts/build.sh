#!/usr/bin/env bash
set -euo pipefail

echo "Checking Python runtime..."
python3 --version

echo "Verifying required packages..."
if ! python3 -c "import cryptography" >/dev/null 2>&1; then
  echo "Installing dependencies from requirements.txt..."
  python3 -m pip install -r requirements.txt
fi

python3 -c "import cryptography; print(f'cryptography {cryptography.__version__} OK')"
echo "Syntax-checking shared modules and experiments..."
python3 -m compileall -q shared experiments tests
echo "Build check passed."
