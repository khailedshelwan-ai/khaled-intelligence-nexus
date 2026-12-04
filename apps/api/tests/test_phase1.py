"""Phase 1 contracts: Postgres auth, integrations, structured memory, pgvector, publish gate."""
import jwt
import pytest

from app.collection.sources import collector_status
from app.collection.store import Document, store_document
from app.db import audit, get_conn, row
from app.search import vector_search
from app.security import authenticate
from tests.conftest import TOKEN_ADMIN


def test_supabase_jwt_role_and_local_token_still_wins(monkeypatch):
    from app.config import get_settings

    secret = "unit-test-jwt-secret-value-32bytes"
    monkeypatch.setenv("SUPABASE_JWT_SECRET", secret)
    get_settings.cache_clear()
    token = jwt.encode(
        {"sub": "user-1", "email": "analyst@example.com", "aud": "authenticated", "app_metadata": {"role": "analyst"}},
        secret, algorithm="HS256",
    )
    principal = authenticate(token)
    assert principal and principal.role == "analyst" and principal.name == "analyst@example.com"
    assert authenticate(TOKEN_ADMIN).role == "admin"
    assert authenticate(jwt.encode({"sub": "x", "aud": "authenticated"}, "other-secret-that-is-long-enough", algorithm="HS256")) is None
    viewer = jwt.encode({"sub": "v", "aud": "authenticated", "email": "v@example.com"}, secret, algorithm="HS256")
    assert authenticate(viewer).role == "viewer"


def test_integration_states_without_network(monkeypatch):
    from app.config import get_settings

    monkeypatch.setenv("SEC_EDGAR_USER_AGENT", "")
    monkeypatch.setenv("KOSINT_CONTACT", "")
    monkeypatch.setenv("BRAVE_API_KEY", "")
    get_settings.cache_clear()
    states = {c["name"]: c["state"] for c in collector_status()}
    assert states["worldbank"] == "active"
    assert states["imf"] == "active"
    assert states["un_news"] == "active"
    assert states["rss"] == "active"
    assert states["sec_edgar"] == "needs_credential"
    assert states["nominatim"] == "needs_credential"
    assert states["brave"] == "needs_credential"
    assert states["google_news_rss"] == "failing"
    assert set(states.values()) <= {"active", "needs_credential", "failing"}
    monkeypatch.setenv("SEC_EDGAR_USER_AGENT", "Khaled Intelligence analyst@example.com")
    get_settings.cache_clear()
    states = {c["name"]: c["state"] for c in collector_status()}
    assert states["sec_edgar"] == "active"


def test_pgvector_embedding_is_searchable():
    with get_conn() as conn:
        sid, new = store_document(conn, Document(
            url="https://example.org/pgvector", title="Hormuz tanker", content="Iran and Saudi Arabia discussed oil shipments. " * 4,
            collector="test", full_text=True,
        ))
        assert new
        ok = row(conn, "SELECT (embedding IS NOT NULL) AS ok FROM chunks WHERE source_id=? LIMIT 1", (sid,))
        assert ok["ok"] is True
        hits = vector_search(conn, "oil shipments Saudi", limit=5)
        assert any(h[0] == sid for h in hits)


def test_audit_log_rejects_update_and_delete():
    with get_conn() as conn:
        audit(conn, "tester", "unit.audit", {"ok": True})
    with pytest.raises(Exception, match="append-only"):
        with get_conn() as conn:
            conn.execute("UPDATE audit_log SET action='tamper' WHERE action='unit.audit'")
    with pytest.raises(Exception, match="append-only"):
        with get_conn() as conn:
            conn.execute("DELETE FROM audit_log WHERE action='unit.audit'")


def test_watchlist_scan_is_keyword_only(monkeypatch):
    from fastapi.testclient import TestClient

    from tests.helpers import patch_research

    patch_research(monkeypatch)
    from app.main import app

    headers = {"Authorization": f"Bearer {TOKEN_ADMIN}"}
    with TestClient(app) as client:
        inv = client.post("/api/investigations", json={"title": "watch test", "query": "Iran Saudi Arabia", "auto_run": False}, headers=headers)
        assert inv.status_code == 201
        wid = client.post("/api/watchlists", json={"name": "Hormuz", "query": "Hormuz"}, headers=headers).json()["id"]
        scanned = client.post(f"/api/watchlists/{wid}/scan", headers=headers)
        assert scanned.status_code == 200
        # no sources yet
        assert scanned.json()["matched"] == 0
        client.post(f"/api/investigations/{inv.json()['id']}/upload",
                    files={"file": ("n.txt", b"SYNTHETIC Hormuz tanker traffic rose.", "text/plain")}, headers=headers)
        scanned = client.post(f"/api/watchlists/{wid}/scan", headers=headers).json()
        assert scanned["new_alerts"] == 1
        alert = client.get("/api/alerts", headers=headers).json()[0]
        assert "not an assessment of coordination" in alert["detail"]["note"]


def test_publish_gate_and_structured_memory(monkeypatch):
    from app.agents import orchestrator
    from app.services import create_investigation
    from tests.helpers import patch_research

    patch_research(monkeypatch)
    inv = create_investigation(
        "Publish gate", "Iran Saudi Arabia",
        params={"languages": ["en"], "pdf": False, "require_publish_approval": True},
    )
    assert orchestrator.start(inv, background=False) == "finished"
    with get_conn() as conn:
        assert row(conn, "SELECT status FROM investigations WHERE id=?", (inv,))["status"] == "needs_review"
        rep = row(conn, "SELECT published, qc_status FROM reports WHERE investigation_id=?", (inv,))
        assert rep["qc_status"] == "passed" and rep["published"] == 0
        assert row(conn, "SELECT action FROM approvals WHERE investigation_id=? AND status='pending'", (inv,))["action"] == "publish_report"
        assert row(conn, "SELECT COUNT(*) n FROM hypotheses WHERE investigation_id=?", (inv,))["n"] >= 2
        assert row(conn, "SELECT COUNT(*) n FROM documents WHERE investigation_id=?", (inv,))["n"] >= 1
        ev = row(conn, """SELECT ce.collected_at, ce.provenance FROM claim_evidence ce
                          JOIN claims c ON c.id=ce.claim_id WHERE c.investigation_id=? AND ce.collected_at IS NOT NULL LIMIT 1""", (inv,))
        assert ev and ev["collected_at"] and ev["provenance"]
