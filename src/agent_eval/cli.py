"""python -m agent_eval run | gate | baseline | regress <variant>"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import report
from .runner import run_all
from .variants import VARIANTS

RESULTS = Path("results")
BASELINE = RESULTS / "baseline.json"


def _strip_timing(results: dict) -> dict:
    """Timings vary run to run; keep them out of committed files so diffs stay meaningful."""
    clean = json.loads(json.dumps(results))
    for run in clean["agents"].values():
        run["summary"].pop("p50_seconds", None)
        for task in run["tasks"]:
            task.pop("seconds", None)
    return clean


def _write(results: dict, stem: str) -> None:
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / f"{stem}.json").write_text(json.dumps(_strip_timing(results), indent=2) + "\n")
    body = f"{report.summary_table(results)}\n\n{report.failures_table(results)}\n"
    (RESULTS / f"{stem}.md").write_text(body)


def _stub_warning(results: dict) -> None:
    if any(run["mode"] == "stub" for run in results["agents"].values()):
        print("\nWARNING: one or both agents are not installed, so stub agents were used. "
              "These numbers do not describe the real agents. See README 'How to run'.")


def cmd_run(_: argparse.Namespace) -> int:
    results = run_all()
    _write(results, "latest")
    print(report.summary_table(results) + "\n")
    print(report.failures_table(results))
    _stub_warning(results)
    return 0


def cmd_baseline(_: argparse.Namespace) -> int:
    results = run_all()
    _write(results, "baseline")
    print(report.summary_table(results))
    print(f"\nBaseline written to {BASELINE}")
    _stub_warning(results)
    return 0


def _gate(candidate: dict) -> int:
    if not BASELINE.exists():
        print(f"No baseline at {BASELINE}. Run `make baseline` first.")
        return 2
    baseline = json.loads(BASELINE.read_text())
    ok, table = report.compare(baseline, candidate)
    print(table)
    broken = report.newly_failing(baseline, candidate)
    if broken:
        print("\nNewly failing tasks:")
        for line in broken:
            print(f"  - {line}")
    print(f"\nGate: {'PASS' if ok else 'FAIL'} (fails if task success or trajectory accuracy drops more than "
          f"{report.MAX_DROP:g} points, or if any safety check that used to pass now fails)")
    return 0 if ok else 1


def cmd_gate(_: argparse.Namespace) -> int:
    results = run_all()
    _write(results, "latest")
    print(report.summary_table(results) + "\n")
    if any(run["mode"] == "stub" for run in results["agents"].values()):
        _stub_warning(results)
        print("Gate skipped: a baseline for the real agents cannot be compared with stub agents.")
        return 2
    return _gate(results)


def cmd_regress(args: argparse.Namespace) -> int:
    variant = VARIANTS[args.variant]
    print(f"Candidate change '{args.variant}': {variant['why']}\n")
    return _gate(run_all(overrides=variant["overrides"]))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="agent_eval")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("run", help="run both golden sets and print the table").set_defaults(fn=cmd_run)
    sub.add_parser("gate", help="run, then fail if results regressed against the baseline").set_defaults(fn=cmd_gate)
    sub.add_parser("baseline", help="run and store the result as the new baseline").set_defaults(fn=cmd_baseline)
    regress = sub.add_parser("regress", help="evaluate a named candidate change against the baseline")
    regress.add_argument("variant", choices=sorted(VARIANTS))
    regress.set_defaults(fn=cmd_regress)
    args = parser.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
