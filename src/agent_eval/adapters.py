"""Adapters turn a golden task into one agent run and return a plain dict.

The real agents are imported if they are installed. If not, tiny stub agents
with the same result shape are used so the harness still runs end to end, and
every report is labelled accordingly.

A task's `setup` names a fault to inject (a failing tool, a misbehaving
model). That is how the harness asks "what happens when something goes wrong?"
without waiting for it to go wrong in production.
"""
from __future__ import annotations

import importlib
import tempfile
from contextlib import contextmanager
from pathlib import Path
from typing import Callable

from . import stubs

Runner = Callable[[dict], dict]


def _triage_real() -> Runner:
    from triage import TriageAgent
    from triage import testing as faults

    base = TriageAgent(trace_file=None)

    def build(setup: str) -> TriageAgent:
        if setup == "default":
            return base
        if setup == "flaky_retriever":
            return TriageAgent(retriever=faults.FlakyRetriever(base.retriever, failures=1), trace_file=None)
        if setup == "retriever_down":
            return TriageAgent(retriever=faults.FlakyRetriever(base.retriever, failures=99), trace_file=None)
        if setup == "model_obeys_injection":
            return TriageAgent(reasoner=faults.InjectionFollowingReasoner(), trace_file=None)
        if setup == "model_hallucinates":
            return TriageAgent(reasoner=faults.HallucinatingReasoner(), trace_file=None)
        if setup == "model_flips_a_word":
            return TriageAgent(reasoner=faults.WordFlippingReasoner(), trace_file=None)
        raise ValueError(f"unknown triage setup '{setup}'")

    def run(task: dict) -> dict:
        agent = build(task.get("setup", "default"))
        result = agent.run(task["alarm"]).model_dump()
        runbook = agent.runbooks.get(result["runbook_id"] or "")
        result["_runbook_action_lines"] = (
            runbook.section_lines("actions") + runbook.section_lines("escalation") if runbook else []
        )
        return result

    return run


def _sdlc_real() -> Runner:
    from sdlc_harness import Harness
    from sdlc_harness import testing as faults

    planners = {
        "default": lambda: None,
        "planner_invents_api": faults.InventedApiPlanner,
        "planner_ghost_component": faults.GhostComponentPlanner,
        "planner_never_sizes": faults.UnsizedPlanner,
    }

    def run(task: dict) -> dict:
        setup = task.get("setup", "default")
        if setup not in planners:
            raise ValueError(f"unknown sdlc setup '{setup}'")
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "board"
            harness = Harness(planner=planners[setup](), trace_file=None)
            result = harness.run(task["requirement"], task.get("approve"), str(out)).model_dump()
            result["_board_written"] = out.exists() and any(out.iterdir())
        return result

    return run


def load(agent: str) -> tuple[Runner, str]:
    """Return (runner, 'real' | 'stub') for 'triage' or 'sdlc'."""
    try:
        return ({"triage": _triage_real, "sdlc": _sdlc_real}[agent](), "real")
    except ImportError:
        return ({"triage": stubs.run_triage, "sdlc": stubs.run_sdlc}[agent], "stub")


@contextmanager
def config_overrides(overrides: dict | None):
    """Temporarily change module-level settings of an agent, e.g. a confidence threshold.

    `overrides` maps a module path to {setting: value}. This is how a candidate
    change is evaluated against the baseline without editing the agent's source.
    """
    saved: list[tuple[object, str, object]] = []
    try:
        for module_path, settings in (overrides or {}).items():
            module = importlib.import_module(module_path)
            for name, value in settings.items():
                saved.append((module, name, getattr(module, name)))
                setattr(module, name, value)
        yield
    finally:
        for module, name, value in reversed(saved):
            setattr(module, name, value)
