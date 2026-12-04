"""Central orchestrator: plans the investigation, builds the agent DAG, tracks execution
state in `agent_runs`, handles failures/dependencies, and gates sensitive steps behind
human approval."""
from __future__ import annotations

import logging
import threading
import traceback
from concurrent.futures import ThreadPoolExecutor

from ..db import get_conn, jdump, jload, row, rows, utcnow
from ..llm.adapter import get_llm
from .base import Context
from .entity import EntityAgent
from .geopolitical import GeopoliticalAgent
from .influence import InfluenceAgent
from .redteam import RedTeamAgent
from .relationship import RelationshipAgent
from .reporting import QualityControlAgent, ReportingAgent
from .research import ResearchAgent, build_plan
from .strategic import StrategicAgent
from .timeline import TimelineAgent
from .verification import VerificationAgent

log = logging.getLogger("kosint.orchestrator")

AGENTS = [ResearchAgent(), EntityAgent(), VerificationAgent(), RelationshipAgent(), TimelineAgent(), InfluenceAgent(),
          GeopoliticalAgent(), StrategicAgent(), RedTeamAgent(), ReportingAgent(), QualityControlAgent()]
BY_NAME = {a.name: a for a in AGENTS}


def topo_order(agents=AGENTS) -> list[str]:
    order, done = [], set()
    pending = {a.name: set(a.depends_on) for a in agents}
    while pending:
        ready = sorted(n for n, deps in pending.items() if deps <= done)
        if not ready:
            raise RuntimeError(f"dependency cycle among {sorted(pending)}")
        for n in ready:
            order.append(n)
            done.add(n)
            del pending[n]
    return order


_executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="kosint-inv")
_running: set[int] = set()
_rlock = threading.Lock()


def _set_status(inv_id: int, status: str, error: str | None = None):
    with get_conn() as conn:
        conn.execute("UPDATE investigations SET status=?, updated_at=?, error=? WHERE id=?", (status, utcnow(), error, inv_id))


def start(inv_id: int, background: bool = True, resume: bool = False):
    with get_conn() as conn:
        inv = row(conn, "SELECT * FROM investigations WHERE id=?", (inv_id,))
        if not inv:
            raise KeyError(inv_id)
        params = jload(inv["params"], {})
        plan = build_plan(inv["query"], params)
        conn.execute("UPDATE investigations SET plan=? WHERE id=?", (jdump(plan), inv_id))
        if params.get("require_approval") and not resume:
            appr = row(conn, "SELECT * FROM approvals WHERE investigation_id=? AND action='external_collection' ORDER BY id DESC LIMIT 1", (inv_id,))
            if not appr or appr["status"] != "approved":
                if not appr or appr["status"] != "pending":
                    conn.execute("INSERT INTO approvals (investigation_id, action, reason, detail, requested_at) VALUES (?,?,?,?,?)",
                                 (inv_id, "external_collection", "Analyst approval required before contacting external sources", jdump(plan), utcnow()))
                conn.execute("UPDATE investigations SET status='awaiting_approval', updated_at=? WHERE id=?", (utcnow(), inv_id))
                return "awaiting_approval"
    with _rlock:
        if inv_id in _running:
            return "already_running"
        _running.add(inv_id)
    if background:
        _executor.submit(_run_safe, inv_id)
        return "started"
    _run_safe(inv_id)
    return "finished"


def _run_safe(inv_id: int):
    try:
        run(inv_id)
    except Exception as e:  # last-resort guard; details in agent_runs
        log.exception("investigation %s crashed", inv_id)
        _set_status(inv_id, "failed", f"{e.__class__.__name__}: {e}")
    finally:
        with _rlock:
            _running.discard(inv_id)


def run(inv_id: int) -> str:
    with get_conn() as conn:
        inv = row(conn, "SELECT * FROM investigations WHERE id=?", (inv_id,))
        conn.execute("DELETE FROM agent_runs WHERE investigation_id=?", (inv_id,))
        for name in topo_order():
            conn.execute("INSERT INTO agent_runs (investigation_id, agent, status, depends_on) VALUES (?,?,?,?)",
                         (inv_id, name, "pending", jdump(BY_NAME[name].depends_on)))
        conn.execute("UPDATE investigations SET status='running', updated_at=?, error=NULL WHERE id=?", (utcnow(), inv_id))
    params = jload(inv["params"], {})
    ctx = Context(inv_id, params, inv["query"], inv["language"], llm=get_llm(), log=lambda m: log.info("[inv %s] %s", inv_id, m))
    status: dict[str, str] = {}
    for name in topo_order():
        agent = BY_NAME[name]
        failed_deps = [d for d in agent.depends_on if status.get(d) not in ("succeeded",)]
        if failed_deps:
            status[name] = "blocked"
            with get_conn() as conn:
                conn.execute("UPDATE agent_runs SET status='blocked', summary=? WHERE investigation_id=? AND agent=?",
                             (f"blocked by failed dependencies: {failed_deps}", inv_id, name))
            continue
        with get_conn() as conn:
            conn.execute("UPDATE agent_runs SET status='running', started_at=? WHERE investigation_id=? AND agent=?", (utcnow(), inv_id, name))
        try:
            res = agent.run(ctx)
            ev = agent.evaluate(ctx, res)
            status[name] = "succeeded"
            with get_conn() as conn:
                conn.execute("UPDATE agent_runs SET status='succeeded', finished_at=?, summary=?, metrics=?, evaluation=? WHERE investigation_id=? AND agent=?",
                             (utcnow(), res.summary, jdump(res.metrics), jdump(ev), inv_id, name))
            ctx.log(f"{name}: {res.summary}")
        except Exception as e:
            status[name] = "failed"
            with get_conn() as conn:
                conn.execute("UPDATE agent_runs SET status='failed', finished_at=?, error=? WHERE investigation_id=? AND agent=?",
                             (utcnow(), f"{e.__class__.__name__}: {e}\n{traceback.format_exc()[-1500:]}", inv_id, name))
            log.exception("agent %s failed", name)
            if agent.critical:
                _set_status(inv_id, "failed", f"critical agent '{name}' failed: {e}")
                return "failed"
    with get_conn() as conn:
        pending = row(conn, "SELECT COUNT(*) n FROM approvals WHERE investigation_id=? AND status='pending'", (inv_id,))["n"]
    final = "needs_review" if pending or any(v != "succeeded" for v in status.values()) else "completed"
    _set_status(inv_id, final)
    return final


def describe() -> list[dict]:
    return [BY_NAME[n].describe() for n in topo_order()]
