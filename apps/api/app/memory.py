"""Project agent findings into the durable hypotheses and assessments tables, and
copy source provenance onto claim↔source evidence rows.

Duplicate or syndicated copies stay one origin group: independent_sources is computed
by the verification agent and is not recomputed here.
"""
from __future__ import annotations

from .db import jdump, jload, rows

ASSESSMENT_KINDS = {
    "assessment", "risk", "llm_assessment", "escalation", "scenario", "indicator",
    "actor", "dyad", "ach_matrix", "network", "trend", "narrative", "framing",
    "redteam", "downgrades", "geoeconomic", "gap", "qc",
}


def sync_structured_memory(conn, inv_id: int) -> dict:
    conn.execute("DELETE FROM hypotheses WHERE investigation_id=?", (inv_id,))
    conn.execute("DELETE FROM assessments WHERE investigation_id=?", (inv_id,))
    n_h = n_a = 0
    for f in rows(conn, "SELECT * FROM findings WHERE investigation_id=? ORDER BY id", (inv_id,)):
        payload = jload(f["payload"], {})
        if f["kind"] == "hypothesis":
            conn.execute(
                """INSERT INTO hypotheses (investigation_id, finding_id, code, statement, likelihood, confidence, payload, created_at)
                   VALUES (?,?,?,?,?,?,?,?)""",
                (inv_id, f["id"], payload.get("id"), payload.get("statement") or f["title"], payload.get("likelihood"),
                 f["confidence"], jdump(payload), f["created_at"]),
            )
            n_h += 1
        elif f["kind"] in ASSESSMENT_KINDS:
            conn.execute(
                """INSERT INTO assessments (investigation_id, finding_id, kind, title, epistemic_label, confidence, payload, created_at)
                   VALUES (?,?,?,?,?,?,?,?)""",
                (inv_id, f["id"], f["kind"], f["title"], f["epistemic_label"], f["confidence"], jdump(payload), f["created_at"]),
            )
            n_a += 1
    ev = rows(conn, """SELECT ce.id, s.published_at, s.retrieved_at, i.provenance, c.verification_status, c.confidence
                       FROM claim_evidence ce
                       JOIN claims c ON c.id=ce.claim_id
                       JOIN sources s ON s.id=ce.source_id
                       LEFT JOIN investigation_sources i ON i.source_id=s.id AND i.investigation_id=c.investigation_id
                       WHERE c.investigation_id=?""", (inv_id,))
    for e in ev:
        conn.execute(
            """UPDATE claim_evidence SET published_at=?, collected_at=?, provenance=?, verification_status=?, confidence=? WHERE id=?""",
            (e["published_at"], e["retrieved_at"], e["provenance"], e["verification_status"], e["confidence"], e["id"]),
        )
    return {"hypotheses": n_h, "assessments": n_a, "evidence": len(ev)}
