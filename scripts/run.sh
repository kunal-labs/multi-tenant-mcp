#!/usr/bin/env bash
set -euo pipefail

mkdir -p results

echo "================================================================"
echo " Running all seven multi-tenant MCP experiments"
echo "================================================================"

for exp in \
  experiments/01_baseline_poisoning/run.py \
  experiments/02_untrusted_cache_aead/run.py \
  experiments/03_revocation_churn/run.py \
  experiments/04_execution_isolation/run.py \
  experiments/05_dreaming_promotion/run.py \
  experiments/06_signed_control_plane/run.py \
  experiments/07_taint_sink_guard/run.py
do
  echo ""
  python3 "$exp"
done

echo ""
echo "================================================================"
echo " All experiments completed."
echo "================================================================"
