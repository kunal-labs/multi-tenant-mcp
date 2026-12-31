"""Small helpers shared by the experiments: command-line flags and story-style output."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Dict

ROOT = Path(__file__).resolve().parents[1]


def parse_mode(description: str) -> str:
    """Return 'naive', 'fixed' or 'both' from --naive / --fixed flags."""
    parser = argparse.ArgumentParser(description=description)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--naive", action="store_true", help="only run the naive version")
    group.add_argument("--fixed", action="store_true", help="only run the fixed version")
    args = parser.parse_args()
    return "naive" if args.naive else "fixed" if args.fixed else "both"


def save(name: str, result: Dict[str, Any]) -> None:
    out = ROOT / "results"
    out.mkdir(exist_ok=True)
    (out / f"{name}.json").write_text(json.dumps(result, indent=2), encoding="utf-8")


def heading(text: str) -> None:
    print(f"\n{text}\n" + "-" * len(text))


def outcome(bad: bool, text: str) -> None:
    """Print one line of the story. bad=True means something went wrong."""
    print(f"  {'✗' if bad else '✓'} {text}")
