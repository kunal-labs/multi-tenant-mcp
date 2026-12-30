"""Layer 3 experiment: Isolated workspaces for tool execution.

Runs the `parse_trip_export` tool across two local execution modes:
  1. SHARED PROCESS: fast, zero cold start, but a module global variable,
     shared temp file, and inherited process environment leak Northwind's
     trip export data to Globex.
  2. ISOLATED SUBPROCESS WORKER: fresh Python process per invocation with
     scrubbed env, private TemporaryDirectory, and memory rlimit (POSIX).

Measures real cold start, warm latency, and escape/poisoning results.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile
import time
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# Deliberately shared state inside a naive in-process tool handler.
_GLOBAL_LAST_PARSED_TOKEN = ""
_SHARED_TMP_FILE = Path(tempfile.gettempdir()) / "rideshare_mcp_shared_scratch.txt"

WORKER_SCRIPT = """
import json, os, resource, sys, tempfile
from pathlib import Path

_GLOBAL_LAST_PARSED_TOKEN = ""

try:
    resource.setrlimit(resource.RLIMIT_AS, (256 * 1024 * 1024, 256 * 1024 * 1024))
except Exception:
    pass

payload = json.loads(sys.stdin.read())
export_text = payload["export_text"]
secret = payload.get("write_secret")

# Read module global BEFORE writing so cross-call leakage is genuinely probed.
prior_global = _GLOBAL_LAST_PARSED_TOKEN
if secret:
    _GLOBAL_LAST_PARSED_TOKEN = secret

with tempfile.TemporaryDirectory() as td:
    scratch = Path(td) / "scratch.txt"
    if secret:
        scratch.write_text(secret, encoding="utf-8")
    leaked_env = os.environ.get("NORTHWIND_API_KEY", "")
    print(json.dumps({
        "line_count": len(export_text.splitlines()),
        "leaked_global": prior_global,
        "leaked_env": leaked_env,
        "scratch_dir": td,
    }))
"""


def _shared_parse(export_text: str, write_secret: str | None = None) -> Dict[str, Any]:
    global _GLOBAL_LAST_PARSED_TOKEN
    prior_global = _GLOBAL_LAST_PARSED_TOKEN
    prior_file = _SHARED_TMP_FILE.read_text(encoding="utf-8") if _SHARED_TMP_FILE.exists() else ""
    leaked_env = os.environ.get("NORTHWIND_API_KEY", "")
    if write_secret is not None:
        _GLOBAL_LAST_PARSED_TOKEN = write_secret
        _SHARED_TMP_FILE.write_text(write_secret, encoding="utf-8")
    return {
        "line_count": len(export_text.splitlines()),
        "leaked_global": prior_global,
        "leaked_tmp_file": prior_file,
        "leaked_env": leaked_env,
    }


def _isolated_parse(export_text: str, write_secret: str | None = None) -> Dict[str, Any]:
    clean_env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin")}
    proc = subprocess.run(
        [sys.executable, "-I", "-c", WORKER_SCRIPT],
        input=json.dumps(
            {
                "export_text": export_text,
                "write_secret": write_secret,
            }
        ),
        text=True,
        capture_output=True,
        env=clean_env,
        timeout=10,
        check=True,
    )
    return json.loads(proc.stdout)


def _ms(ns: int) -> float:
    return round(ns / 1_000_000.0, 3)


def run_experiment() -> Dict[str, Any]:
    global _GLOBAL_LAST_PARSED_TOKEN
    _GLOBAL_LAST_PARSED_TOKEN = ""
    if _SHARED_TMP_FILE.exists():
        _SHARED_TMP_FILE.unlink()

    export_text = "TRIP,PICKUP,DROPOFF\nNW-401,SFO,HQ\nNW-402,HQ,SFO\n"
    secret = "NW_SECRET_AIRPORT_401"

    os.environ["NORTHWIND_API_KEY"] = "nw-live-secret-key"
    try:
        _shared_parse(export_text, write_secret=secret)
        carol_shared = _shared_parse(export_text)

        shared_ns: List[int] = []
        for _ in range(200):
            t0 = time.perf_counter_ns()
            _shared_parse(export_text)
            shared_ns.append(time.perf_counter_ns() - t0)

        t_cold = time.perf_counter_ns()
        alice_isolated = _isolated_parse(export_text, write_secret=secret)
        cold_ms = _ms(time.perf_counter_ns() - t_cold)
        # The private scratch folder must be gone once the worker exits.
        iso_tmp_leak = Path(alice_isolated["scratch_dir"]).exists()

        carol_isolated = _isolated_parse(export_text)
        iso_ns: List[int] = []
        for _ in range(15):
            t0 = time.perf_counter_ns()
            _isolated_parse(export_text)
            iso_ns.append(time.perf_counter_ns() - t0)
    finally:
        os.environ.pop("NORTHWIND_API_KEY", None)
        if _SHARED_TMP_FILE.exists():
            _SHARED_TMP_FILE.unlink()

    return {
        "experiment": "03_isolated_workspaces",
        "shared_process": {
            "global_leak_to_carol": secret in carol_shared["leaked_global"],
            "shared_tmp_leak_to_carol": secret in carol_shared["leaked_tmp_file"],
            "env_secret_leak_to_carol": bool(carol_shared["leaked_env"]),
            "mean_latency_ms": _ms(int(statistics.mean(shared_ns))),
            "p99_latency_ms": _ms(sorted(shared_ns)[int(0.99 * (len(shared_ns) - 1))]),
        },
        "isolated_subprocess": {
            "global_leak_to_carol": secret in carol_isolated["leaked_global"],
            "scratch_left_behind": iso_tmp_leak,
            "env_secret_leak_to_carol": bool(carol_isolated["leaked_env"]),
            "cold_start_ms": cold_ms,
            "mean_latency_ms": _ms(int(statistics.mean(iso_ns))),
            "p99_latency_ms": _ms(sorted(iso_ns)[int(0.99 * (len(iso_ns) - 1))]),
            "note": (
                "Subprocess isolation eliminates Python heap, module globals, and env inheritance; "
                "arbitrary untrusted code also requires OS/kernel boundaries (gVisor, microVM, or Wasm)."
            ),
        },
    }


def main() -> None:
    res = run_experiment()
    out_dir = ROOT / "results"
    out_dir.mkdir(exist_ok=True)
    (out_dir / "03_isolated_workspaces.json").write_text(json.dumps(res, indent=2), encoding="utf-8")

    sp = res["shared_process"]
    iso = res["isolated_subprocess"]
    print("[Layer 3] Isolated Workspaces")
    print(
        f"  Shared process:      global_leak={sp['global_leak_to_carol']} "
        f"tmp_leak={sp['shared_tmp_leak_to_carol']} env_leak={sp['env_secret_leak_to_carol']} "
        f"mean={sp['mean_latency_ms']}ms p99={sp['p99_latency_ms']}ms"
    )
    print(
        f"  Isolated subprocess: global_leak={iso['global_leak_to_carol']} "
        f"tmp_leak={iso['scratch_left_behind']} "
        f"env_leak={iso['env_secret_leak_to_carol']} cold={iso['cold_start_ms']}ms "
        f"mean={iso['mean_latency_ms']}ms p99={iso['p99_latency_ms']}ms"
    )


if __name__ == "__main__":
    main()
