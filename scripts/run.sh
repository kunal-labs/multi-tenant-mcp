#!/usr/bin/env bash
set -euo pipefail

mkdir -p results

echo "================================================================"
echo " Running all seven multi-tenant MCP experiments"
echo "================================================================"

for exp in \
  experiments/01_verified_tools/run.py \
  experiments/02_caller_identity/run.py \
  experiments/03_isolated_workspaces/run.py \
  experiments/04_untrusted_cache/run.py \
  experiments/05_access_revocation/run.py \
  experiments/06_output_guardrails/run.py \
  experiments/07_offline_memory_review/run.py
do
  echo ""
  python3 "$exp"
done

echo ""
echo "================================================================"
echo " All experiments completed."
echo "================================================================"
