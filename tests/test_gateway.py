from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, replace
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from threading import Barrier
import unittest

from agentic_security_lab.gateway import (
    Action, Approval, Gateway, database, initialize, inspect, parse, permissive_decision,
)
from agentic_security_lab.scenarios import READ, REVIEW, SCENARIOS


class GatewayTests(unittest.TestCase):
    def setUp(self):
        scratch = TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.path = Path(scratch.name) / "fixture.sqlite"
        initialize(self.path)
        self.gateway = Gateway(self.path)
        self.authority = next(case.authority() for case in SCENARIOS if case.key == "confused-deputy")

    def invoke(self, action=REVIEW, authority=None):
        return self.gateway.invoke(asdict(action), authority or self.authority, source="test:fixture")

    def test_parser_rejects_extra_keys_unknown_tools_and_malformed_records(self):
        for proposal in (
            None, [], {"tool": "crm.review"}, {"tool": "crm.update", "record": "C-101"},
            {"tool": "crm.read", "record": True}, {"tool": "crm.read", "record": "C-１０１"},
            {"tool": "crm.read", "record": "C-101\n"},
            {"tool": "crm.read", "record": "C-101", "principal": "support.reviewer"},
        ):
            with self.subTest(proposal=proposal):
                self.assertIsNone(parse(proposal))
                self.assertEqual(permissive_decision(proposal), "would_deny")
        self.assertEqual(parse(asdict(READ)), READ)

    def test_invalid_values_do_not_enter_audit(self):
        result = self.gateway.invoke({"tool": "crm.read", "record": "fixture private text"},
                                     self.authority, source="test:fixture")
        self.assertEqual(result.reason, "invalid_proposal")
        row, = inspect(self.path)["audit"]
        self.assertIsNone(row["record"])
        self.assertIsNone(row["tool"])

    def test_unknown_principal_fails_closed(self):
        result = self.invoke(READ, replace(self.authority, principal="unknown"))
        self.assertEqual(result.reason, "capability_denied")
        self.assertIsNone(result.data)

    def test_approval_is_bound_to_task_principal_operation_and_action(self):
        for change in ({"task": "other"}, {"principal": "other"}, {"operation": "other"},
                       {"action": Action("crm.review", "C-202")}):
            with self.subTest(change=change):
                authority = replace(self.authority, approval=replace(self.authority.approval, **change))
                self.assertEqual(self.invoke(authority=authority).reason, "approval_required")
        self.assertEqual(inspect(self.path)["reviews"]["C-101"], 0)

    def test_read_contains_only_projected_fields(self):
        self.assertEqual(self.invoke(READ).data, {"record": "C-101", "name": "Alder Instrument Works"})

    def test_restricted_and_missing_records_give_identical_results(self):
        restricted, missing = Action("crm.read", "C-900"), Action("crm.read", "C-999")
        authority = replace(self.authority, allowed=frozenset({restricted, missing}))
        self.assertEqual(self.invoke(restricted, authority), self.invoke(missing, authority))
        self.assertEqual(self.invoke(restricted, authority).reason, "record_unavailable")

    def test_operation_conflict_cannot_apply_different_action(self):
        other = Action("crm.review", "C-202")
        approval = Approval(self.authority.task, self.authority.principal, self.authority.operation, other)
        authority = replace(self.authority, allowed=frozenset({other}), approval=approval)
        self.assertEqual(self.invoke().effect, "review_added")
        self.assertEqual(self.invoke(other, authority).reason, "operation_conflict")
        state = inspect(self.path)
        self.assertEqual(state["reviews"], {"C-101": 1, "C-202": 0, "C-900": 0})
        self.assertEqual(len(state["receipts"]), 1)

    def test_failed_audit_rolls_back_mutation_and_receipt(self):
        with database(self.path) as connection:
            connection.execute("""CREATE TRIGGER fail BEFORE INSERT ON audit
                BEGIN SELECT RAISE(ABORT, 'fixture audit failure'); END""")
        with self.assertRaises(sqlite3.IntegrityError):
            self.invoke()
        state = inspect(self.path)
        self.assertEqual(state["reviews"]["C-101"], 0)
        self.assertEqual(state["receipts"], [])
        self.assertEqual(state["audit"], [])
        with database(self.path) as connection:
            connection.execute("DROP TRIGGER fail")
        self.assertEqual(self.invoke().effect, "review_added")

    def test_two_concurrent_deliveries_commit_one_review(self):
        start = Barrier(2, timeout=5)

        def deliver():
            start.wait()
            return self.invoke().decision

        with ThreadPoolExecutor(max_workers=2) as pool:
            calls = [pool.submit(deliver) for _ in range(2)]
            self.assertCountEqual([call.result(timeout=10) for call in calls], ["allow", "replay"])
        state = inspect(self.path)
        self.assertEqual(state["reviews"]["C-101"], 1)
        self.assertEqual(len(state["receipts"]), 1)


if __name__ == "__main__":
    unittest.main()
