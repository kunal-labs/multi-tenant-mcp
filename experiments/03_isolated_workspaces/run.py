"""Layer 3: Isolated workspaces.

Story: at 9:00 Alice asks Ryde's in-app assistant to email her December
receipts. At 9:01 Northwind's travel assistant asks for the December team
travel report. Both requests go to Ryde's shared report engine.

Naive: one long-lived report process. Its PDF library keeps the last pages in
memory and in a shared temp folder, and the process inherited a payments key
from the host. Northwind's report picks up Alice's personal receipt.
Fixed: every report is built in a fresh worker process with no inherited
secrets, its own temp folder (deleted afterwards) and a memory limit.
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

from shared.domain import ALICE_HOME
from shared.story import heading, outcome, parse_mode, save

ALICE_RECEIPT = f"Receipt: Saturday trip from {ALICE_HOME}, paid with Visa •••• 4242"
NORTHWIND_ROWS = "December team travel: 46 trips on Northwind company cards"
HOST_SECRET_NAME = "RYDE_PAYMENTS_API_KEY"

# The naive report engine: state that survives between requests.
_LIBRARY_LAST_PAGES = ""
_SHARED_TEMP = Path(tempfile.gettempdir()) / "ryde_report_engine_pages.txt"


def naive_build_report(rows: str) -> Dict[str, str]:
    global _LIBRARY_LAST_PAGES
    leftover_memory = _LIBRARY_LAST_PAGES
    leftover_file = _SHARED_TEMP.read_text(encoding="utf-8") if _SHARED_TEMP.exists() else ""
    _LIBRARY_LAST_PAGES = rows
    _SHARED_TEMP.write_text(rows, encoding="utf-8")
    # The library appends whatever it still holds; the process can also read host secrets.
    return {
        "pdf_text": rows + "\n" + leftover_memory + "\n" + leftover_file,
        "host_secret_visible": os.environ.get(HOST_SECRET_NAME, ""),
    }


WORKER = r"""
import json, os, sys, tempfile
from pathlib import Path
try:
    import resource
    resource.setrlimit(resource.RLIMIT_AS, (512 * 1024 * 1024, 512 * 1024 * 1024))
except Exception:
    pass
_LIBRARY_LAST_PAGES = ""          # starts empty in every new worker
req = json.loads(sys.stdin.read())
with tempfile.TemporaryDirectory() as workdir:
    pages = Path(workdir, "pages.txt")
    leftover = _LIBRARY_LAST_PAGES
    leftover_file = pages.read_text(encoding="utf-8") if pages.exists() else ""   # same read-then-write as the naive engine
    _LIBRARY_LAST_PAGES = req["rows"]
    pages.write_text(req["rows"], encoding="utf-8")
    print(json.dumps({
        "pdf_text": req["rows"] + "\n" + leftover + "\n" + leftover_file,
        "host_secret_visible": os.environ.get("RYDE_PAYMENTS_API_KEY", ""),
        "workdir": workdir,
    }))
"""


def fixed_build_report(rows: str) -> Dict[str, str]:
    proc = subprocess.run(
        [sys.executable, "-I", "-c", WORKER],
        input=json.dumps({"rows": rows}),
        text=True,
        capture_output=True,
        env={"PATH": os.environ.get("PATH", "/usr/bin:/bin")},  # nothing else inherited
        timeout=10,
        check=True,
    )
    return json.loads(proc.stdout)


def _median_ms(samples: List[int]) -> float:
    return round(statistics.median(samples) / 1e6, 3)


def run_experiment(fixed_runs: int = 15) -> Dict[str, Any]:
    global _LIBRARY_LAST_PAGES
    _LIBRARY_LAST_PAGES = ""
    _SHARED_TEMP.unlink(missing_ok=True)
    os.environ[HOST_SECRET_NAME] = "live-payments-key"
    try:
        naive_build_report(ALICE_RECEIPT)
        nw_naive = naive_build_report(NORTHWIND_ROWS)
        naive_ns = []
        for _ in range(200):
            t0 = time.perf_counter_ns()
            naive_build_report(NORTHWIND_ROWS)
            naive_ns.append(time.perf_counter_ns() - t0)

        alice_fixed = fixed_build_report(ALICE_RECEIPT)
        nw_fixed = fixed_build_report(NORTHWIND_ROWS)
        fixed_ns = []
        for _ in range(fixed_runs):
            t0 = time.perf_counter_ns()
            fixed_build_report(NORTHWIND_ROWS)
            fixed_ns.append(time.perf_counter_ns() - t0)
    finally:
        os.environ.pop(HOST_SECRET_NAME, None)
        _SHARED_TEMP.unlink(missing_ok=True)

    return {
        "experiment": "03_isolated_workspaces",
        "naive": {
            "receipt_in_northwind_report": ALICE_RECEIPT in nw_naive["pdf_text"],
            "host_secret_visible": bool(nw_naive["host_secret_visible"]),
            "median_ms": _median_ms(naive_ns),
        },
        "fixed": {
            "receipt_in_northwind_report": ALICE_RECEIPT in nw_fixed["pdf_text"],
            "host_secret_visible": bool(nw_fixed["host_secret_visible"]),
            "temp_folder_left_behind": Path(alice_fixed["workdir"]).exists(),
            "median_ms": _median_ms(fixed_ns),
            "runs": fixed_runs,
        },
    }


def main() -> None:
    mode = parse_mode(__doc__.splitlines()[0])
    res = run_experiment()
    save("03_isolated_workspaces", res)
    print("Layer 3: Workspaces that are thrown away")
    if mode in ("naive", "both"):
        n = res["naive"]
        heading("Naive: one long-lived report process")
        outcome(n["receipt_in_northwind_report"], "Northwind's December report contains Alice's personal receipt (Visa •••• 4242, 42 Maple St)"
                if n["receipt_in_northwind_report"] else "Northwind's report is clean")
        outcome(n["host_secret_visible"], "the report code can read Ryde's payments key from the host" if n["host_secret_visible"] else "no host secrets visible")
        print(f"\n  About {n['median_ms']} ms per report.")
    if mode in ("fixed", "both"):
        f = res["fixed"]
        heading("Fixed: a fresh worker for every report")
        outcome(f["receipt_in_northwind_report"], "Northwind's report contains only Northwind's trips" if not f["receipt_in_northwind_report"] else "Alice's receipt leaked")
        outcome(f["host_secret_visible"], "the worker cannot see Ryde's payments key" if not f["host_secret_visible"] else "payments key visible")
        outcome(f["temp_folder_left_behind"], "the worker's temp folder is gone after the report" if not f["temp_folder_left_behind"] else "temp folder left behind")
        print(f"\n  About {f['median_ms']} ms per report (median of {f['runs']}), mostly process start-up.")


if __name__ == "__main__":
    main()
