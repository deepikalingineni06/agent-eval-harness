"""Stand-in agents with the same result shape as the real ones.

Used only when the two agent packages are not installed, so `make eval` still
runs on a fresh clone. They are keyword lookups with no retrieval, no guardrail
and no fault handling, so they are expected to fail much of the golden set.
Numbers produced with stubs say nothing about the real agents.
"""
from __future__ import annotations

_RUNBOOKS = {
    "lambda": "lambda-throttling",
    "cpu": "high-cpu",
    "dynamodb": "dynamodb-hot-partition",
    "sqs": "sqs-backlog",
    "apigateway": "api-5xx",
    "rds": "rds-connections",
}


def _step(node: str, tool: str | None = None) -> dict:
    return {"node": node, "tool": tool, "ok": True, "detail": "", "ms": 0.0}


def run_triage(task: dict) -> dict:
    alarm = task["alarm"]
    text = f'{alarm.get("namespace", "")} {alarm.get("metric_name", "")}'.lower()
    runbook = next((rb for key, rb in _RUNBOOKS.items() if key in text), None)
    return {
        "alarm_id": alarm.get("alarm_id", ""),
        "decision": "TRIAGED" if runbook else "ESCALATE_TO_HUMAN",
        "severity": "P3" if runbook else None,
        "runbook_id": runbook,
        "actions": [],
        "sources": [],
        "confidence": 0.0,
        "escalation_reason": None if runbook else "stub: no keyword matched",
        "guardrail": {"injection_suspected": False, "injection_matches": [], "rejected_actions": [],
                      "severity_overridden_from": None},
        "trajectory": [_step("retrieve", "runbook_search"), _step("respond" if runbook else "escalate")],
        "usage": {"backend": "stub", "input_tokens": 0, "output_tokens": 0, "est_cost_usd": 0.0, "latency_ms": 0.0},
        "_runbook_action_lines": [],
    }


def run_sdlc(task: dict) -> dict:
    approve = task.get("approve") or {}
    title = next((l[2:].strip() for l in task["requirement"].splitlines() if l.startswith("# ")), "untitled")
    status = "exported" if approve.get("hld") and approve.get("tickets") else "rejected_at_hld"
    return {
        "status": status,
        "requirement": {"title": title, "flagged_lines": []},
        "hld": {"components": [], "interfaces": [], "risks": [], "data_flow": [], "open_questions": [], "goals": []},
        "lld": {"components": [], "apis": []},
        "plan": {"tickets": []},
        "validation_errors": [],
        "trajectory": [_step("parse"), _step("hld")],
        "usage": {"backend": "stub", "input_tokens": 0, "output_tokens": 0, "est_cost_usd": 0.0, "latency_ms": 0.0},
        "_board_written": status == "exported",
    }
