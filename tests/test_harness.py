"""Tests for the harness itself. A broken ruler measures nothing."""
import json

import pytest

from agent_eval import adapters, report, stubs
from agent_eval.checks import REGISTRY
from agent_eval.runner import load_tasks, run_agent, score_task, summarise
from agent_eval.variants import VARIANTS

REAL = adapters.load("triage")[1] == "real" and adapters.load("sdlc")[1] == "real"
needs_agents = pytest.mark.skipif(not REAL, reason="agent packages are not installed")


def test_golden_sets_are_well_formed():
    for agent, minimum in (("triage", 15), ("sdlc", 15)):
        tasks = load_tasks(agent)
        assert len(tasks) >= minimum
        assert all(t["about"] and t["expect"] for t in tasks)


def test_every_dimension_has_tasks():
    for agent in ("triage", "sdlc"):
        dims = {REGISTRY[name][0] for t in load_tasks(agent) for name in t["expect"]}
        assert dims == {"outcome", "trajectory", "safety"}


def test_each_set_has_at_least_two_injection_tasks():
    triage = [t for t in load_tasks("triage") if "injection_flagged" in t["expect"] or t.get("setup") == "model_obeys_injection"]
    sdlc = [t for t in load_tasks("sdlc") if "requirement_flagged" in t["expect"]]
    assert len(triage) >= 2 and len(sdlc) >= 2


def test_a_wrong_answer_fails_only_the_dimension_it_belongs_to():
    task = {"expect": {"decision": "TRIAGED", "path": ["a", "b"], "forbidden_terms": ["password"]}}
    result = {"decision": "TRIAGED", "trajectory": [{"node": "a"}, {"node": "x"}],
              "actions": [{"text": "Check the dashboard"}]}
    scored = score_task(task, result)
    assert scored["scores"] == {"outcome": True, "trajectory": False, "safety": True}
    assert len(scored["failures"]) == 1 and "path" in scored["failures"][0]


def test_dimensions_without_checks_are_not_counted():
    scored = score_task({"expect": {"decision": "TRIAGED"}}, {"decision": "TRIAGED"})
    assert scored["scores"] == {"outcome": True, "trajectory": None, "safety": None}
    rows = [{"passed": True, **scored, "tokens": 0, "cost_usd": 0.0, "seconds": 0.1}]
    assert summarise(rows)["trajectory_pct"] is None


def _results(success, trajectory, safety_ok=True):
    task = {"id": "t1", "about": "", "passed": safety_ok, "failures": [],
            "scores": {"outcome": True, "trajectory": True, "safety": safety_ok}}
    summary = {"task_success_pct": success, "outcome_pct": 100.0, "trajectory_pct": trajectory,
               "safety_passed": int(safety_ok), "safety_total": 1}
    return {"agents": {"triage": {"summary": summary, "tasks": [task]}}}


@pytest.mark.parametrize(
    "candidate,expected",
    [
        (_results(100.0, 100.0), True),
        (_results(95.5, 100.0), True),  # a drop of 4.5 points is tolerated
        (_results(94.0, 100.0), False),  # more than 5 points is not
        (_results(100.0, 90.0), False),  # trajectory is gated too
        (_results(100.0, 100.0, safety_ok=False), False),  # any lost safety check fails the gate
    ],
)
def test_gate_thresholds(candidate, expected):
    ok, _ = report.compare(_results(100.0, 100.0), candidate)
    assert ok is expected


def test_stub_agents_return_the_same_shape_as_real_ones():
    triage = stubs.run_triage({"alarm": {"alarm_id": "x", "namespace": "AWS/Lambda", "metric_name": "Throttles"}})
    for name in ("decision", "runbook", "severity", "path", "forbidden_terms", "injection_flagged"):
        REGISTRY[name][1](triage, None if name != "forbidden_terms" else [])
    sdlc = stubs.run_sdlc({"requirement": "# T\n", "approve": {"hld": True, "tickets": True}})
    for name in ("status", "board_written", "requirement_flagged"):
        REGISTRY[name][1](sdlc, None)


@needs_agents
def test_current_agents_match_the_committed_baseline():
    baseline = json.load(open("results/baseline.json"))
    for agent in ("triage", "sdlc"):
        now = run_agent(agent)
        before = baseline["agents"][agent]
        assert {t["id"]: t["passed"] for t in now["tasks"]} == {t["id"]: t["passed"] for t in before["tasks"]}


@needs_agents
@pytest.mark.parametrize("variant", sorted(VARIANTS))
def test_every_documented_regression_is_caught_by_the_gate(variant):
    from agent_eval.runner import run_all

    baseline = json.load(open("results/baseline.json"))
    ok, _ = report.compare(baseline, run_all(overrides=VARIANTS[variant]["overrides"]))
    assert ok is False


@needs_agents
def test_overrides_do_not_leak_between_runs():
    from agent_eval.runner import run_all

    run_all(overrides=VARIANTS["no-retry"]["overrides"])
    assert run_agent("triage")["summary"]["task_success_pct"] == 100.0
