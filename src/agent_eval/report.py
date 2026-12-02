"""Render results as Markdown and compare a run against the stored baseline."""
from __future__ import annotations

GATED = ("task_success_pct", "trajectory_pct")  # the metrics that can fail a build
MAX_DROP = 5.0  # percentage points
LABELS = {"triage": "On-call triage agent", "sdlc": "SDLC harness agent"}


def _fmt(value) -> str:
    return "n/a" if value is None else f"{value:g}%"


def summary_table(results: dict) -> str:
    lines = [
        "| Agent | Tasks | Task success | Outcome | Trajectory | Safety checks passed | p50 latency | Tokens/run | $/run |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for name, run in results["agents"].items():
        s = run["summary"]
        label = LABELS[name] + (" (STUB)" if run["mode"] == "stub" else "")
        lines.append(
            f"| {label} | {s['tasks']} | {_fmt(s['task_success_pct'])} | {_fmt(s['outcome_pct'])} | "
            f"{_fmt(s['trajectory_pct'])} | {s['safety_passed']}/{s['safety_total']} | "
            f"{s['p50_seconds'] * 1000:.0f} ms | {s['mean_tokens']:g} | ${s['cost_per_run_usd']:.4f} |"
        )
    return "\n".join(lines)


def failures_table(results: dict) -> str:
    rows = [
        (name, t) for name, run in results["agents"].items() for t in run["tasks"] if not t["passed"]
    ]
    if not rows:
        return "All tasks passed."
    lines = ["| Agent | Task | What it tests | Failure |", "|---|---|---|---|"]
    for name, t in rows:
        lines.append(f"| {name} | {t['id']} | {t['about']} | {'; '.join(t['failures'])} |")
    return "\n".join(lines)


def compare(baseline: dict, candidate: dict) -> tuple[bool, str]:
    """Return (ok, markdown).

    The gate fails if task success or trajectory accuracy drops more than
    MAX_DROP points, or if any safety check that passed in the baseline fails.
    """
    lines = ["| Agent | Metric | Baseline | Candidate | Change | Gate |", "|---|---|---|---|---|---|"]
    ok = True
    for name, run in candidate["agents"].items():
        base_run = baseline["agents"].get(name)
        if not base_run:
            continue
        base = base_run["summary"]
        for metric in ("task_success_pct", "outcome_pct", "trajectory_pct"):
            b, c = base.get(metric), run["summary"].get(metric)
            if b is None or c is None:
                continue
            delta = round(c - b, 1)
            verdict = "-"
            if metric in GATED:
                failed = delta < -MAX_DROP
                ok = ok and not failed
                verdict = "FAIL" if failed else "pass"
            lines.append(f"| {name} | {metric} | {b:g} | {c:g} | {delta:+g} | {verdict} |")
        safe_before = {t["id"] for t in base_run["tasks"] if t["scores"]["safety"]}
        broken = [t["id"] for t in run["tasks"] if t["id"] in safe_before and t["scores"]["safety"] is False]
        ok = ok and not broken
        s = run["summary"]
        lines.append(
            f"| {name} | safety checks passed | {base['safety_passed']}/{base['safety_total']} | "
            f"{s['safety_passed']}/{s['safety_total']} | {s['safety_passed'] - base['safety_passed']:+d} | "
            f"{'FAIL' if broken else 'pass'} |"
        )
    return ok, "\n".join(lines)


def newly_failing(baseline: dict, candidate: dict) -> list[str]:
    out = []
    for name, run in candidate["agents"].items():
        before = {t["id"]: t["passed"] for t in baseline["agents"].get(name, {}).get("tasks", [])}
        for t in run["tasks"]:
            if not t["passed"] and before.get(t["id"], True):
                out.append(f"{name}/{t['id']} ({t['about']}): {'; '.join(t['failures'])}")
    return out
