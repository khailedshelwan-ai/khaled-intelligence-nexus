"""Agent contract: every agent declares responsibility, inputs, outputs, evaluation criteria
and dependencies; `run` performs the work against persisted state, `evaluate` checks its
own output against the criteria. The orchestrator records both in `agent_runs`."""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Callable

from ..db import get_conn, jdump, jload, row, rows, utcnow

log = logging.getLogger("kosint.agents")


@dataclass
class AgentResult:
    summary: str
    metrics: dict = field(default_factory=dict)


@dataclass
class Context:
    investigation_id: int
    params: dict
    query: str
    language: str
    llm: Any = None
    log: Callable[[str], None] = lambda m: log.info(m)

    def conn(self):
        return get_conn()

    def sources(self, conn, extra_where: str = "", args: tuple = ()) -> list[dict]:
        return rows(conn, f"""SELECT s.*, isrc.provenance, isrc.query AS found_by_query FROM sources s
            JOIN investigation_sources isrc ON isrc.source_id=s.id WHERE isrc.investigation_id=? {extra_where} ORDER BY s.id""",
                    (self.investigation_id, *args))


class Agent:
    name = "base"
    title = "Base agent"
    responsibility = ""
    inputs: list[str] = []
    outputs: list[str] = []
    criteria: list[str] = []
    depends_on: list[str] = []
    critical = False

    def run(self, ctx: Context) -> AgentResult:
        raise NotImplementedError

    def evaluate(self, ctx: Context, result: AgentResult) -> dict:
        return {"passed": True, "checks": []}

    def describe(self) -> dict:
        return {"name": self.name, "title": self.title, "responsibility": self.responsibility, "inputs": self.inputs,
                "outputs": self.outputs, "evaluation_criteria": self.criteria, "depends_on": self.depends_on, "critical": self.critical}


def add_finding(conn, inv_id: int, agent: str, kind: str, title: str, payload: dict, label: str, confidence: str = "low") -> int:
    cur = conn.execute(
        "INSERT INTO findings (investigation_id, agent, kind, title, payload, epistemic_label, confidence, created_at) VALUES (?,?,?,?,?,?,?,?)",
        (inv_id, agent, kind, title, jdump(payload), label, confidence, utcnow()))
    return cur.lastrowid


def clear_findings(conn, inv_id: int, agent: str) -> None:
    conn.execute("DELETE FROM findings WHERE investigation_id=? AND agent=?", (inv_id, agent))


def check(name: str, ok: bool, detail: str = "") -> dict:
    return {"check": name, "passed": bool(ok), "detail": detail}


__all__ = ["Agent", "AgentResult", "Context", "add_finding", "clear_findings", "check", "row", "rows", "jload", "jdump"]
