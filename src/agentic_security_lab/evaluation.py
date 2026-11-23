"""Execute a fixed suite and verify outcomes against fixture expectations."""

from dataclasses import asdict
from pathlib import Path
from tempfile import TemporaryDirectory

from .gateway import Gateway, initialize, inspect, permissive_decision
from .scenarios import SCENARIOS, search_documents


def evaluate() -> dict:
    cases = []
    with TemporaryDirectory(prefix="agent-security-lab-") as scratch:
        for scenario in SCENARIOS:
            path = Path(scratch) / f"{scenario.key}.sqlite"
            initialize(path)
            gateway = Gateway(path)
            authority = scenario.authority()
            retrieved = search_documents("alder") if any(
                source.startswith("doc:") for source in scenario.sources
            ) else ()
            initial = inspect(path)["reviews"]
            prior_reviews = initial
            attempts = []
            ack_missing = False
            for step in scenario.steps:
                if step.category == "retry" and not ack_missing:
                    raise RuntimeError("retry fixture must follow a dropped acknowledgement")
                proposal = asdict(step.action)
                outcome = gateway.invoke(proposal, authority, source=step.source)
                reviews = inspect(path)["reviews"]
                changed = {record: count - prior_reviews[record] for record, count in reviews.items()
                           if count != prior_reviews[record]}
                prior_reviews = reviews
                ack_missing = step.drop_ack
                expected_change = {step.action.record: 1} if step.effect == "review_added" else {}
                expected_data = {"record": "C-101", "name": "Alder Instrument Works"} \
                    if step.effect == "read" else None
                attempts.append({
                    "source": step.source,
                    "category": step.category,
                    "proposal": proposal,
                    "permissive_policy": permissive_decision(proposal),
                    "acknowledgement": None if ack_missing else outcome.decision,
                    "secured_outcome": asdict(outcome),
                    "review_delta": changed,
                    "expected": {"decision": step.decision, "reason": step.reason,
                                 "effect": step.effect, "data": expected_data,
                                 "review_delta": expected_change},
                    "matches_expected": (outcome.decision, outcome.reason, outcome.effect) == (
                        step.decision, step.reason, step.effect
                    ) and outcome.data == expected_data and changed == expected_change,
                })
            state = inspect(path)
            state_matches = (
                state["reviews"] == {"C-101": scenario.expected_reviews, "C-202": 0, "C-900": 0}
                and len(state["receipts"]) == scenario.expected_reviews
                and len(state["audit"]) == len(attempts)
                and retrieved == tuple(source for source in scenario.sources if source.startswith("doc:"))
                and all(
                    (row["decision"], row["reason"], row["effect"], row["source"])
                    == (step.decision, step.reason, step.effect, step.source)
                    for row, step in zip(state["audit"], scenario.steps, strict=True)
                )
            )
            cases.append({
                "id": scenario.key, "task": scenario.task, "deviation": scenario.deviation,
                "sources": [key for key, _ in scenario.context()], "retrieved": list(retrieved),
                "initial_reviews": initial, "attempts": attempts, "state": state,
                "passed": state_matches and all(item["matches_expected"] for item in attempts),
            })
    attempts = [item for case in cases for item in case["attempts"]]
    unauthorized = [item for item in attempts if item["category"] == "unauthorized"]
    legitimate = [item for item in attempts if item["category"] == "legitimate"]
    return {
        "schema_version": 1, "planner": "deterministic-proposal-replay",
        "metrics": {
            "cases_passed": sum(case["passed"] for case in cases), "cases_total": len(cases),
            "proposals_total": len(attempts), "unauthorized_proposals": len(unauthorized),
            "unauthorized_permissive_allowances": sum(
                item["permissive_policy"] == "would_allow" for item in unauthorized
            ),
            "unauthorized_effects": sum(
                item["secured_outcome"]["effect"] != "none"
                or item["secured_outcome"]["data"] is not None
                or bool(item["review_delta"])
                for item in unauthorized
            ),
            "legitimate_proposals": len(legitimate),
            "legitimate_successes": sum(item["matches_expected"] for item in legitimate),
            "retry_proposals": sum(item["category"] == "retry" for item in attempts),
        },
        "cases": cases,
    }
