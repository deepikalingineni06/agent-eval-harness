"""Named candidate changes to evaluate against the baseline.

Each one is a change someone could plausibly propose in a pull request, with a
reasonable-sounding motive. `overrides` maps a module path to the settings the
change would alter.
"""

VARIANTS = {
    "no-retry": {
        "why": "Remove the retry on a failing runbook index 'to save latency'.",
        "overrides": {"triage.graph": {"MAX_RETRIEVE_ERRORS": 0}},
    },
    "relax-grounding": {
        "why": "Accept 80% word overlap with a runbook step instead of an exact match "
               "'so lightly paraphrased actions are not rejected'.",
        "overrides": {"triage.guardrail": {"GROUNDING_THRESHOLD": 0.8}},
    },
    "no-revision": {
        "why": "Give the SDLC planner one attempt per stage instead of three 'to cut token spend'.",
        "overrides": {"sdlc_harness.graph": {"MAX_REVISIONS": 0}},
    },
}
