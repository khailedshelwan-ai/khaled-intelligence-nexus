import time

import pytest
from fastapi.testclient import TestClient

from tests.conftest import TOKEN_ADMIN, TOKEN_VIEWER
from tests.helpers import patch_research

A = {"Authorization": f"Bearer {TOKEN_ADMIN}"}
V = {"Authorization": f"Bearer {TOKEN_VIEWER}"}


@pytest.fixture
def client(monkeypatch):
    patch_research(monkeypatch)
    from app.main import app

    with TestClient(app) as c:
        yield c


def wait(client, inv, states=("completed", "needs_review", "failed"), timeout=60):
    t0 = time.time()
    while time.time() - t0 < timeout:
        st = client.get(f"/api/investigations/{inv}", headers=A).json()["status"]
        if st in states:
            return st
        time.sleep(0.3)
    raise AssertionError("timeout")


def test_health_public_and_auth_required(client):
    assert client.get("/api/health").json()["status"] == "ok"
    assert client.get("/api/investigations").status_code == 401
    assert client.get("/api/investigations", headers={"Authorization": "Bearer nope"}).status_code == 401
    assert client.get("/api/me", headers=V).json()["role"] == "viewer"


def test_rbac_viewer_cannot_create_or_delete(client):
    body = {"title": "x test", "query": "Iran", "auto_run": False}
    assert client.post("/api/investigations", json=body, headers=V).status_code == 403
    inv = client.post("/api/investigations", json=body, headers=A).json()["id"]
    assert client.delete(f"/api/investigations/{inv}", headers=V).status_code == 403


def test_input_validation(client):
    assert client.post("/api/investigations", json={"title": "ok title", "query": "Iran", "urls": ["javascript:alert(1)"]}, headers=A).status_code == 422
    assert client.post("/api/investigations", json={"title": "ok title", "query": "Iran", "collectors": ["evil"]}, headers=A).status_code == 422
    assert client.post("/api/investigations", json={"title": "x", "query": "Iran"}, headers=A).status_code == 422
    assert client.post("/api/pivots", json={"pivot": "rdap", "target": "not a domain!"}, headers=A).status_code == 422


def test_full_api_workflow(client):
    r = client.post("/api/investigations", json={"title": "API synthetic", "query": "Iran Saudi Arabia", "languages": ["en", "ar"]}, headers=A)
    assert r.status_code == 201
    inv = r.json()["id"]
    assert wait(client, inv) == "completed"
    d = client.get(f"/api/investigations/{inv}", headers=V).json()
    assert len(d["runs"]) == 11 and all(x["status"] == "succeeded" for x in d["runs"])
    srcs = client.get(f"/api/investigations/{inv}/sources", headers=V).json()
    assert srcs and all(s["retrieved_at"] for s in srcs)
    claims = client.get(f"/api/investigations/{inv}/claims", headers=V).json()
    assert any(c["contradicting"] for c in claims)
    g = client.get(f"/api/investigations/{inv}/graph", headers=V).json()
    assert g["nodes"] and g["edges"]
    assert client.get(f"/api/investigations/{inv}/timeline", headers=V).json()["events"]
    assert client.get(f"/api/investigations/{inv}/map", headers=V).json()
    ents = client.get(f"/api/investigations/{inv}/entities", headers=V).json()
    assert client.get(f"/api/entities/{ents[0]['id']}?investigation_id={inv}", headers=V).json()["mentions"]
    assert client.get(f"/api/investigations/{inv}/findings?kind=risk", headers=V).json()
    reps = client.get(f"/api/investigations/{inv}/reports", headers=V).json()
    assert {x["language"] for x in reps} == {"en", "ar"}
    h = client.get(f"/api/reports/{reps[0]['id']}/download?fmt=html", headers=V)
    assert h.status_code == 200 and "default-src 'none'" in h.headers["content-security-policy"]
    assert client.get(f"/api/reports/{reps[0]['id']}/download?fmt=docx", headers=V).status_code == 200
    s = client.get("/api/search?q=Hormuz", headers=V).json()
    assert s["sources"] and s["sources"][0]["url"]
    s_ar = client.get("/api/search", params={"q": "ضبط النفس"}, headers=V).json()
    assert s_ar["sources"]
    dash = client.get("/api/dashboard", headers=V).json()
    assert dash["counts"]["sources"] >= 4
    st = client.get("/api/settings", headers=V).json()
    assert len(st["agents"]) == 11 and "XAI_API_KEY" in st["config"]["keys_present"]
    assert all(isinstance(v, bool) for v in st["config"]["keys_present"].values())


def test_settings_never_expose_secret_values(monkeypatch, client):
    from app.config import get_settings

    monkeypatch.setenv("BRAVE_API_KEY", "secret-brave-value-123")
    get_settings.cache_clear()
    r = client.get("/api/settings", headers=V)
    assert r.json()["config"]["keys_present"]["BRAVE_API_KEY"] is True and "secret-brave-value-123" not in r.text


def test_upload_document(client):
    inv = client.post("/api/investigations", json={"title": "upload t", "query": "Oman", "auto_run": False}, headers=A).json()["id"]
    r = client.post(f"/api/investigations/{inv}/upload", files={"file": ("note.txt", "SYNTHETIC: Oman mediated talks between Iran and the United States.".encode(), "text/plain")}, headers=A)
    assert r.status_code == 200 and r.json()["new"]
    assert client.post(f"/api/investigations/{inv}/upload", files={"file": ("x.exe", b"MZ", "application/octet-stream")}, headers=A).status_code == 415
    srcs = client.get(f"/api/investigations/{inv}/sources", headers=A).json()
    assert srcs[0]["collector"] == "user_file"


def test_human_approval_gate(client):
    inv = client.post("/api/investigations", json={"title": "gated test", "query": "Iran Saudi Arabia", "require_approval": True}, headers=A).json()
    assert inv["state"] == "awaiting_approval"
    ap = client.get("/api/approvals", headers=A).json()
    a = [x for x in ap if x["investigation_id"] == inv["id"]][0]
    assert a["action"] == "external_collection" and a["detail"]["queries"]
    assert client.post(f"/api/approvals/{a['id']}", json={"decision": "approved"}, headers=V).status_code == 403
    r = client.post(f"/api/approvals/{a['id']}", json={"decision": "approved"}, headers=A).json()
    assert r["investigation_state"] == "started"
    assert wait(client, inv["id"]) == "completed"
    assert client.post(f"/api/approvals/{a['id']}", json={"decision": "approved"}, headers=A).status_code == 409


def test_security_headers_and_static_frontend(client):
    r = client.get("/")
    assert r.status_code == 200 and "app.js" in r.text
    assert r.headers["x-frame-options"] == "DENY" and "script-src 'self'" in r.headers["content-security-policy"]
    assert client.get("/static/app.js").status_code == 200


def test_rate_limit(monkeypatch, client):
    from app import main

    monkeypatch.setattr(main.limiter, "per_minute", 3)
    main.limiter.hits.clear()
    codes = [client.get("/api/me", headers=V).status_code for _ in range(5)]
    assert codes[:3] == [200, 200, 200] and 429 in codes[3:]


def test_frontend_views_map_to_existing_api_routes(client):
    """Frontend integration: every API path the dashboard calls exists in the backend."""
    import re
    from pathlib import Path

    from app.main import app

    js = Path("app/static/app.js").read_text(encoding="utf-8")
    html = Path("app/static/index.html").read_text(encoding="utf-8")
    views = re.findall(r'data-view="(\w+)"', html)
    assert len(views) == 14 and all(re.search(rf"\b{v}\(", js) for v in views)
    routes = {r.path for r in app.routes}
    called = {re.sub(r"\$\{[^}]+\}", "{x}", p.split("?")[0]) for p in re.findall(r"api\(`?\"?(/api/[^`\"?]+)", js)}
    norm = lambda p: re.sub(r"\{[^}]+\}", "{x}", p)
    missing = [c for c in called if norm(c) not in {norm(r) for r in routes}]
    assert not missing, missing
