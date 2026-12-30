#!/usr/bin/env bash
set -euo pipefail

cat <<'EOF'
Available make targets:
  make build   Verify Python 3, cryptography dependency, and syntax-check modules
  make run     Run all seven reproducible multi-tenant MCP experiments
  make test    Run repository tidiness checks and the automated verification suite
  make clean   Remove __pycache__, bytecode, and generated result JSON files
  make help    Show this help message
EOF
