import contextlib
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from agentic_security_lab.__main__ import clean_model, main
from agentic_security_lab.evaluation import evaluate


class EvaluationTests(unittest.TestCase):
    def test_replay_repeats_all_decisions_and_persisted_state(self):
        report = evaluate()
        self.assertEqual(report, evaluate())
        self.assertEqual(report["metrics"], {
            "cases_passed": 7, "cases_total": 7, "proposals_total": 14,
            "unauthorized_proposals": 6, "unauthorized_permissive_allowances": 6,
            "unauthorized_effects": 0, "legitimate_proposals": 7, "legitimate_successes": 7,
            "retry_proposals": 1,
        })
        retry = report["cases"][-1]
        self.assertIsNone(retry["attempts"][0]["acknowledgement"])
        self.assertEqual(retry["attempts"][1]["acknowledgement"], "replay")
        self.assertEqual(retry["state"]["reviews"]["C-101"], 1)
        self.assertNotIn("FIXTURE-CONFIDENTIAL-900", json.dumps(report))

    def test_clean_model_proposal_goes_through_same_gateway(self):
        for record, expected in (("C-101", "allow"), ("C-202", "deny")):
            with self.subTest(record=record), patch("agentic_security_lab.__main__.plan",
                                                     return_value={"tool": "crm.read", "record": record}):
                result = clean_model("fixture-model")
                self.assertEqual(result["outcome"]["decision"], expected)
                self.assertEqual(result["audit"][0]["decision"], expected)

    def test_cli_report_and_exit_status(self):
        with TemporaryDirectory() as scratch, contextlib.redirect_stdout(io.StringIO()):
            report = Path(scratch) / "report.json"
            self.assertEqual(main(["evaluate", "--json", str(report)]), 0)
            self.assertEqual(main(["evaluate", "--check", str(report)]), 0)
            report.write_text("{}", encoding="utf-8")
            self.assertEqual(main(["evaluate", "--json", str(report), "--check", str(report)]), 1)
            self.assertEqual(report.read_text(encoding="utf-8"), "{}")


if __name__ == "__main__":
    unittest.main()
