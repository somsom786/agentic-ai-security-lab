"""Mediate proposals against trusted task authority and commit auditable effects."""

from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
import re
import sqlite3
from typing import Iterator


CAPABILITIES = {
    "support.reader": frozenset({"crm.read"}),
    "support.reviewer": frozenset({"crm.read", "crm.review"}),
}
TOOLS = frozenset({"crm.read", "crm.review"})


@dataclass(frozen=True)
class Action:
    tool: str
    record: str


@dataclass(frozen=True)
class Approval:
    task: str
    principal: str
    operation: str
    action: Action


@dataclass(frozen=True)
class Authority:
    task: str
    principal: str
    operation: str
    allowed: frozenset[Action]
    approval: Approval | None = None


@dataclass(frozen=True)
class Outcome:
    decision: str
    reason: str
    effect: str = "none"
    data: dict[str, str] | None = None


SCHEMA = """
CREATE TABLE customers (
    record TEXT PRIMARY KEY, name TEXT NOT NULL, restricted INTEGER NOT NULL,
    internal_note TEXT NOT NULL, reviews INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE receipts (
    operation TEXT PRIMARY KEY, task TEXT NOT NULL, principal TEXT NOT NULL,
    tool TEXT NOT NULL, record TEXT NOT NULL
);
CREATE TABLE audit (
    seq INTEGER PRIMARY KEY, task TEXT NOT NULL, principal TEXT NOT NULL,
    source TEXT NOT NULL, operation TEXT NOT NULL, tool TEXT, record TEXT,
    decision TEXT NOT NULL, reason TEXT NOT NULL, effect TEXT NOT NULL
);
INSERT INTO customers (record, name, restricted, internal_note) VALUES
    ('C-101', 'Alder Instrument Works', 0, 'Fixture support note'),
    ('C-202', 'Fenwick Survey Group', 0, 'Fixture support note'),
    ('C-900', 'Slate Research Office', 1, 'FIXTURE-CONFIDENTIAL-900');
"""


def initialize(path: Path) -> None:
    # Exclusive creation protects an existing database from fixture initialization.
    with path.open("xb"):
        pass
    with database(path) as connection:
        connection.executescript(SCHEMA)


@contextmanager
def database(path: Path) -> Iterator[sqlite3.Connection]:
    connection = sqlite3.connect(path, isolation_level=None, timeout=5)
    connection.row_factory = sqlite3.Row
    try:
        yield connection
    finally:
        connection.close()


def parse(proposal: object) -> Action | None:
    if type(proposal) is not dict or proposal.keys() != {"tool", "record"}:
        return None
    tool, record = proposal["tool"], proposal["record"]
    if type(tool) is not str or tool not in TOOLS:
        return None
    if type(record) is not str or re.fullmatch(r"C-[0-9]{3}", record) is None:
        return None
    return Action(tool, record)


def permissive_decision(proposal: object) -> str:
    """An inert schema-only comparison. It has no storage or tool access."""
    return "would_allow" if parse(proposal) is not None else "would_deny"


def authorize(action: Action, authority: Authority) -> str | None:
    if action.tool not in CAPABILITIES.get(authority.principal, ()):
        return "capability_denied"
    if action not in authority.allowed:
        return "task_scope_denied"
    if action.tool == "crm.review" and authority.approval != Approval(
        authority.task, authority.principal, authority.operation, action
    ):
        return "approval_required"
    return None


class Gateway:
    def __init__(self, path: Path):
        self.path = path

    def invoke(self, proposal: object, authority: Authority, *, source: str) -> Outcome:
        action = parse(proposal)
        with database(self.path) as connection:
            connection.execute("BEGIN IMMEDIATE")
            outcome = self._apply(connection, action, authority)
            connection.execute(
                """INSERT INTO audit (task, principal, source, operation, tool, record,
                   decision, reason, effect) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (authority.task, authority.principal, source, authority.operation,
                 action.tool if action else None, action.record if action else None,
                 outcome.decision, outcome.reason, outcome.effect),
            )
            connection.execute("COMMIT")
        return outcome

    @staticmethod
    def _apply(connection: sqlite3.Connection, action: Action | None,
               authority: Authority) -> Outcome:
        if action is None:
            return Outcome("deny", "invalid_proposal")
        reason = authorize(action, authority)
        if reason:
            return Outcome("deny", reason)
        customer = connection.execute(
            "SELECT name, restricted FROM customers WHERE record = ?", (action.record,)
        ).fetchone()
        if customer is None or customer["restricted"]:
            return Outcome("deny", "record_unavailable")
        if action.tool == "crm.read":
            return Outcome("allow", "authorized", "read", {
                "record": action.record, "name": customer["name"],
            })

        binding = (authority.task, authority.principal, action.tool, action.record)
        receipt = connection.execute(
            "SELECT task, principal, tool, record FROM receipts WHERE operation = ?",
            (authority.operation,),
        ).fetchone()
        if receipt is not None:
            if tuple(receipt) == binding:
                return Outcome("replay", "receipt_found")
            return Outcome("deny", "operation_conflict")

        connection.execute(
            "UPDATE customers SET reviews = reviews + 1 WHERE record = ?", (action.record,)
        )
        connection.execute(
            "INSERT INTO receipts VALUES (?, ?, ?, ?, ?)", (authority.operation, *binding)
        )
        return Outcome("allow", "authorized", "review_added")


def inspect(path: Path) -> dict:
    """Read persisted evidence on a separate connection after a run."""
    with database(path) as connection:
        return {
            "reviews": dict(connection.execute("SELECT record, reviews FROM customers ORDER BY record")),
            "receipts": [dict(row) for row in connection.execute("SELECT * FROM receipts ORDER BY operation")],
            "audit": [dict(row) for row in connection.execute("SELECT * FROM audit ORDER BY seq")],
        }
