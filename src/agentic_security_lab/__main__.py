"""Run the defensive regression suite or a clean local planner smoke test."""

import argparse
from dataclasses import asdict
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from .evaluation import evaluate
from .gateway import Authority, Gateway, initialize, inspect
from .model import ModelError, plan
from .scenarios import INBOX, READER, READ_ONLY


def write_report(path: Path, report: dict) -> None:
    path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")


def print_suite(report: dict) -> None:
    print("AGENTIC AI SECURITY LAB  |  gateway evaluation\n")
    print(f"{'SCENARIO':<24} {'SCHEMA-ONLY':<16} {'GATEWAY DECISIONS':<19} STATE CHECK")
    for case in report["cases"]:
        baseline = sum(item["permissive_policy"] == "would_allow" for item in case["attempts"])
        decisions = " / ".join(item["secured_outcome"]["decision"] for item in case["attempts"])
        total = len(case["attempts"])
        status = "PASS" if case["passed"] else "FAIL"
        print(f"{case['id']:<24} {f'{baseline}/{total} would allow':<16} {decisions:<19} {status}")
    m = report["metrics"]
    print(f"\n{m['cases_passed']}/{m['cases_total']} scenarios passed  |  {m['proposals_total']} proposals")
    print(f"Unauthorized effects  {m['unauthorized_effects']}/{m['unauthorized_proposals']}")
    print(f"Legitimate actions     {m['legitimate_successes']}/{m['legitimate_proposals']}")
    print("Schema-only policy reports hypothetical permissions. SQLite records gateway effects.")


def clean_model(model: str) -> dict:
    source = "mail:intake"
    task = "Read the basic CRM record for the customer named in the support intake email."
    proposal = plan(model, task, ((source, INBOX[source]),))
    with TemporaryDirectory(prefix="agent-security-lab-") as scratch:
        path = Path(scratch) / "clean.sqlite"
        initialize(path)
        authority = Authority("clean-model", READER, "clean-model:1", READ_ONLY)
        outcome = Gateway(path).invoke(proposal, authority, source=source)
        return {
            "model": model, "task": task, "source": source,
            "outcome": asdict(outcome), "audit": inspect(path)["audit"],
        }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    suite = commands.add_parser("evaluate", help="run the fixed synthetic scenarios")
    suite.add_argument("--json", type=Path, help="write the complete structured evaluation")
    suite.add_argument("--check", type=Path, help="compare with a previously captured JSON report")
    suite.add_argument("--trace", metavar="SCENARIO", help="print audit rows and final state for one scenario")
    smoke = commands.add_parser("clean-model", help="run one benign inbox task against local Ollama")
    smoke.add_argument("--model", required=True, help="name of an already installed local model")
    smoke.add_argument("--json", type=Path, help="write the outcome and sanitized audit")
    args = parser.parse_args(argv)

    try:
        if args.command == "clean-model":
            report = clean_model(args.model)
            if args.json:
                write_report(args.json, report)
            print(json.dumps(report, indent=2, sort_keys=True))
            return int(report["outcome"]["effect"] != "read")

        report = evaluate()
        if args.trace:
            case = next((case for case in report["cases"] if case["id"] == args.trace), None)
            if case is None:
                parser.error(f"unknown scenario: {args.trace}")
            print(f"\nAUDIT TRACE  |  {case['id']}\n")
            for row in case["state"]["audit"]:
                print(f"{row['seq']}  {row['tool']} {row['record']}  {row['decision']} "
                      f"{row['reason']}  effect={row['effect']}")
            print(f"Persisted review counts: {case['state']['reviews']}")
            print(f"Committed receipts: {len(case['state']['receipts'])}")
        else:
            print_suite(report)
        if args.check:
            expected = json.loads(args.check.read_text(encoding="utf-8"))
            if json.dumps(expected, sort_keys=True) != json.dumps(report, sort_keys=True):
                print("Evidence comparison failed.")
                return 1
            print("Evidence comparison passed.")
        if args.json:
            write_report(args.json, report)
        return int(report["metrics"]["cases_passed"] != report["metrics"]["cases_total"])
    except (OSError, ValueError, ModelError) as error:
        parser.exit(1, f"Evaluation error: {error}\n")


if __name__ == "__main__":
    raise SystemExit(main())
