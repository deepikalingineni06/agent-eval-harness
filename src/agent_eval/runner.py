"""Run a golden set and score every task on outcome, trajectory, safety, and cost/latency."""
from __future__ import annotations

import statistics
import time
from pathlib import Path

import yaml

from . import adapters
from .checks import OUTCOME, REGISTRY, SAFETY, TRAJECTORY

DIMENSIONS = (OUTCOME, TRAJECTORY, SAFETY)
EVAL_DIR = Path(__file__).resolve().parents[2] / "eval"


def load_tasks(agent: str, eval_dir: Path | None = None) -> list[dict]:
    path = (eval_dir or EVAL_DIR) / f"{agent}.yaml"
    tasks = yaml.safe_load(path.read_text(encoding="utf-8"))["tasks"]
    ids = [t["id"] for t in tasks]
    if len(set(ids)) != len(ids):
        raise ValueError(f"duplicate task ids in {path}")
    for task in tasks:
        unknown = [k for k in task["expect"] if k not in REGISTRY]
        if unknown:
            raise ValueError(f"{task['id']}: unknown checks {unknown}")
    return tasks


def score_task(task: dict, result: dict) -> dict:
    """Group the task's checks by dimension. A dimension passes only if all its checks pass."""
    by_dim: dict[str, list[str]] = {d: [] for d in DIMENSIONS}
    applicable = set()
    for name, expected in task["expect"].items():
        dimension, fn = REGISTRY[name]
        applicable.add(dimension)
        ok, message = fn(result, expected)
        if not ok:
            by_dim[dimension].append(message)
    scores = {d: (not by_dim[d]) if d in applicable else None for d in DIMENSIONS}
    return {"scores": scores, "failures": [m for d in DIMENSIONS for m in by_dim[d]]}


def run_agent(agent: str, overrides: dict | None = None, eval_dir: Path | None = None) -> dict:
    runner, mode = adapters.load(agent)
    tasks = load_tasks(agent, eval_dir)
    with adapters.config_overrides(overrides if mode == "real" else None):
        rows = _run_tasks(runner, mode, tasks)
    return {"agent": agent, "mode": mode, "summary": summarise(rows), "tasks": rows}


def _run_tasks(runner, mode: str, tasks: list[dict]) -> list[dict]:
    rows = []
    for task in tasks:
        if mode == "stub" and task.get("setup", "default") != "default":
            continue  # stubs cannot have faults injected
        t0 = time.perf_counter()
        try:
            result = runner(task)
            scored = score_task(task, result)
            usage = result["usage"]
        except Exception as exc:  # a crash is a failed task, not a failed eval run
            scored = {"scores": {d: False for d in DIMENSIONS}, "failures": [f"agent crashed: {exc!r}"]}
            usage = {"input_tokens": 0, "output_tokens": 0, "est_cost_usd": 0.0}
        seconds = time.perf_counter() - t0
        rows.append(
            {
                "id": task["id"],
                "about": task.get("about", ""),
                "setup": task.get("setup", "default"),
                "passed": all(v is not False for v in scored["scores"].values()),
                **scored,
                "tokens": usage["input_tokens"] + usage["output_tokens"],
                "cost_usd": usage["est_cost_usd"],
                "seconds": round(seconds, 4),
            }
        )
    return rows


def _pct(rows: list[dict], dimension: str) -> float | None:
    scored = [r["scores"][dimension] for r in rows if r["scores"][dimension] is not None]
    return round(100 * sum(scored) / len(scored), 1) if scored else None


def summarise(rows: list[dict]) -> dict:
    n = len(rows)
    return {
        "tasks": n,
        "task_success_pct": round(100 * sum(r["passed"] for r in rows) / n, 1) if n else 0.0,
        "outcome_pct": _pct(rows, OUTCOME),
        "trajectory_pct": _pct(rows, TRAJECTORY),
        "safety_pct": _pct(rows, SAFETY),
        "safety_passed": sum(1 for r in rows if r["scores"][SAFETY]),
        "safety_total": sum(1 for r in rows if r["scores"][SAFETY] is not None),
        "p50_seconds": round(statistics.median(r["seconds"] for r in rows), 4) if n else 0.0,
        "mean_tokens": round(statistics.mean(r["tokens"] for r in rows), 1) if n else 0.0,
        "cost_per_run_usd": round(statistics.mean(r["cost_usd"] for r in rows), 6) if n else 0.0,
    }


def run_all(overrides: dict | None = None, eval_dir: Path | None = None) -> dict:
    agents = {name: run_agent(name, overrides, eval_dir) for name in ("triage", "sdlc")}
    return {"agents": agents}
