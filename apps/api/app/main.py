"""FastAPI application: REST API + static dashboard."""
from __future__ import annotations

import logging
import re
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import Depends, FastAPI, File, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator

from . import __version__
from .agents import orchestrator
from .agents.reporting import QualityControlAgent, ReportingAgent
from .agents.base import Context
from .collection.documents import SUPPORTED, UnsupportedDocument
from .collection.pivots import PIVOTS
from .collection.reliability import methodology
from .collection.sources import COLLECTORS, collector_status
from .config import get_settings
from .db import audit, get_conn, is_postgres, jdump, jload, row, rows, utcnow
from .llm.adapter import llm_status
from .nlp.entities import spacy_available
from .search import hybrid_search
from .security import Principal, RateLimiter, authenticate, load_tokens
from .services import create_investigation, ingest_file

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("kosint.api")
STATIC = Path(__file__).parent / "static"

@asynccontextmanager
async def lifespan(_app):
    load_tokens()  # ensures a token exists; the token itself is never logged
    with get_conn():
        pass  # runs pending migrations
    log.info("KOSINT %s ready; data dir %s (tokens from: %s)", __version__, get_settings().kosint_data_dir,
             "KOSINT_API_KEYS" if get_settings().kosint_api_keys else Path(get_settings().kosint_data_dir) / "admin_token")
    yield


app = FastAPI(title="KHALED INTELLIGENCE NEXUS", version=__version__, lifespan=lifespan,
              description="Evidence-based multi-agent OSINT platform. All /api routes except /api/health require a Bearer token.")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in get_settings().cors_origins.split(",") if o.strip()],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
limiter = RateLimiter(get_settings().kosint_rate_limit_per_min)


@app.middleware("http")
async def security_headers_and_rate_limit(request: Request, call_next):
    if request.method != "OPTIONS" and request.url.path.startswith("/api/"):
        key = request.headers.get("authorization", "")[-12:] or (request.client.host if request.client else "anon")
        if not limiter.allow(key):
            return JSONResponse({"detail": "rate limit exceeded"}, status_code=429)
    resp = await call_next(request)
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["X-Frame-Options"] = "DENY"
    resp.headers["Referrer-Policy"] = "no-referrer"
    if not request.url.path.startswith("/api/reports/"):
        resp.headers["Content-Security-Policy"] = ("default-src 'self'; img-src 'self' data: https://*.tile.openstreetmap.org; "
                                                   "style-src 'self' 'unsafe-inline'; script-src 'self'; connect-src 'self'; frame-src 'self' blob:; object-src 'none'; base-uri 'none'")
    return resp


def principal(request: Request) -> Principal:
    auth = request.headers.get("authorization", "")
    token = auth[7:] if auth.lower().startswith("bearer ") else request.headers.get("x-api-key")
    p = authenticate(token)
    if not p:
        raise HTTPException(401, "missing or invalid API token", headers={"WWW-Authenticate": "Bearer"})
    return p


def need(role: str):
    def dep(p: Principal = Depends(principal)) -> Principal:
        if not p.can(role):
            raise HTTPException(403, f"requires role '{role}'")
        return p
    return dep


def get_inv(conn, inv_id: int) -> dict:
    inv = row(conn, "SELECT * FROM investigations WHERE id=?", (inv_id,))
    if not inv:
        raise HTTPException(404, "investigation not found")
    inv["params"] = jload(inv["params"], {})
    inv["plan"] = jload(inv["plan"], {})
    return inv


# ---------------------------------------------------------------- models
class InvestigationIn(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    query: str = Field(min_length=2, max_length=300)
    subject_type: Literal["person", "organization", "company", "country", "event", "policy", "topic"] = "topic"
    query_ar: str | None = Field(default=None, max_length=300)
    languages: list[Literal["en", "ar"]] = ["en"]
    report_languages: list[Literal["en", "ar"]] | None = None
    collectors: list[str] | None = None
    extra_queries: list[str] = Field(default_factory=list, max_length=5)
    urls: list[str] = Field(default_factory=list, max_length=20)
    max_sources: int = Field(default=30, ge=3, le=80)
    horizon_days: int = Field(default=30, ge=1, le=365)
    counter_search: bool = True
    require_approval: bool = False
    require_publish_approval: bool = False
    pdf: bool = True
    auto_run: bool = True

    @field_validator("urls")
    @classmethod
    def _urls(cls, v):
        for u in v:
            if not re.match(r"^https?://[^\s]{3,2000}$", u):
                raise ValueError(f"invalid URL: {u[:80]}")
        return v

    @field_validator("collectors")
    @classmethod
    def _coll(cls, v):
        if v:
            bad = [c for c in v if c not in COLLECTORS]
            if bad:
                raise ValueError(f"unknown collectors: {bad}")
        return v


class ApprovalIn(BaseModel):
    decision: Literal["approved", "rejected"]
    note: str | None = Field(default=None, max_length=500)


class ReportIn(BaseModel):
    languages: list[Literal["en", "ar"]] = ["en"]
    pdf: bool = True


class PivotIn(BaseModel):
    pivot: Literal["wayback", "rdap", "dns", "crtsh", "wikidata"]
    target: str = Field(min_length=2, max_length=300)


class WatchlistIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    query: str = Field(min_length=2, max_length=300)
    language: Literal["en", "ar"] = "en"


# ---------------------------------------------------------------- routes
@app.get("/api/health")
def health():
    with get_conn() as conn:
        n = row(conn, "SELECT COUNT(*) n FROM sources")["n"]
    pgv = None
    if is_postgres():
        with get_conn() as conn:
            ext = row(conn, "SELECT extversion FROM pg_extension WHERE extname='vector'")
            pgv = ext["extversion"] if ext else None
    return {"status": "ok", "version": __version__, "sources": n, "database": "postgres" if is_postgres() else "sqlite", "pgvector": pgv}


@app.get("/api/me")
def me(p: Principal = Depends(principal)):
    return {"name": p.name, "role": p.role}


@app.get("/api/dashboard")
def dashboard(p: Principal = Depends(need("viewer"))):
    with get_conn() as conn:
        c = lambda sql, a=(): row(conn, sql, a)["n"]
        return {
            "counts": {"investigations": c("SELECT COUNT(*) n FROM investigations"), "sources": c("SELECT COUNT(*) n FROM sources"),
                       "entities": c("SELECT COUNT(*) n FROM entities"), "claims": c("SELECT COUNT(*) n FROM claims"),
                       "verified": c("SELECT COUNT(*) n FROM claims WHERE epistemic_label='verified_fact'"),
                       "contested": c("SELECT COUNT(*) n FROM claims WHERE epistemic_label='contested'"),
                       "events": c("SELECT COUNT(*) n FROM events"), "reports": c("SELECT COUNT(*) n FROM reports"),
                       "pending_approvals": c("SELECT COUNT(*) n FROM approvals WHERE status='pending'"),
                       "documents": c("SELECT COUNT(*) n FROM documents"),
                       "hypotheses": c("SELECT COUNT(*) n FROM hypotheses"),
                       "open_alerts": c("SELECT COUNT(*) n FROM alerts WHERE status='open'"),
                       "watchlists": c("SELECT COUNT(*) n FROM watchlists")},
            "recent": rows(conn, "SELECT id, title, status, created_at, updated_at FROM investigations ORDER BY id DESC LIMIT 8"),
            "top_entities": rows(conn, """SELECT e.id, e.canonical_name name, e.type, COUNT(DISTINCT m.source_id) docs FROM entity_mentions m JOIN entities e ON e.id=m.entity_id
                                          GROUP BY e.id ORDER BY docs DESC LIMIT 10"""),
            "agent_activity": rows(conn, "SELECT investigation_id, agent, status, finished_at, summary FROM agent_runs WHERE finished_at IS NOT NULL ORDER BY finished_at DESC LIMIT 12"),
            "risks": rows(conn, """SELECT f.investigation_id, f.title, f.payload FROM findings f WHERE f.kind='risk' AND f.investigation_id=(SELECT MAX(id) FROM investigations
                                    WHERE status IN ('completed','needs_review'))"""),
            "llm": llm_status(),
        }


@app.get("/api/investigations")
def list_investigations(p: Principal = Depends(need("viewer"))):
    with get_conn() as conn:
        return rows(conn, """SELECT i.id, i.title, i.query, i.subject_type, i.status, i.created_at, i.updated_at,
            (SELECT COUNT(*) FROM investigation_sources s WHERE s.investigation_id=i.id) sources,
            (SELECT COUNT(*) FROM claims c WHERE c.investigation_id=i.id) claims FROM investigations i ORDER BY i.id DESC""")


@app.post("/api/investigations", status_code=201)
def new_investigation(body: InvestigationIn, p: Principal = Depends(need("analyst"))):
    params = body.model_dump(exclude={"title", "query", "subject_type", "auto_run"})
    params = {k: v for k, v in params.items() if v is not None}
    inv_id = create_investigation(body.title, body.query, body.subject_type, "ar" if body.languages == ["ar"] else "en", params, p.name)
    state = orchestrator.start(inv_id) if body.auto_run else "created"
    return {"id": inv_id, "state": state}


@app.get("/api/investigations/{inv_id}")
def get_investigation(inv_id: int, p: Principal = Depends(need("viewer"))):
    with get_conn() as conn:
        inv = get_inv(conn, inv_id)
        inv["runs"] = [dict(r, metrics=jload(r["metrics"], {}), evaluation=jload(r["evaluation"], {}), depends_on=jload(r["depends_on"], []))
                       for r in rows(conn, "SELECT * FROM agent_runs WHERE investigation_id=? ORDER BY id", (inv_id,))]
        inv["approvals"] = [dict(a, detail=jload(a["detail"], {})) for a in rows(conn, "SELECT * FROM approvals WHERE investigation_id=? ORDER BY id", (inv_id,))]
        inv["counts"] = {k: row(conn, f"SELECT COUNT(*) n FROM {t} WHERE investigation_id=?", (inv_id,))["n"] for k, t in
                         (("sources", "investigation_sources"), ("claims", "claims"), ("events", "events"), ("relationships", "relationships"), ("reports", "reports"))}
        return inv


@app.post("/api/investigations/{inv_id}/run")
def run_investigation(inv_id: int, p: Principal = Depends(need("analyst"))):
    with get_conn() as conn:
        get_inv(conn, inv_id)
        audit(conn, p.name, "investigation.run", {"id": inv_id})
    return {"state": orchestrator.start(inv_id)}


@app.delete("/api/investigations/{inv_id}")
def delete_investigation(inv_id: int, p: Principal = Depends(need("admin"))):
    with get_conn() as conn:
        get_inv(conn, inv_id)
        conn.execute("DELETE FROM investigations WHERE id=?", (inv_id,))
        audit(conn, p.name, "investigation.delete", {"id": inv_id})
    return {"deleted": inv_id, "note": "sources are retained in the shared knowledge base"}


@app.post("/api/investigations/{inv_id}/upload")
async def upload(inv_id: int, file: UploadFile = File(...), p: Principal = Depends(need("analyst"))):
    data = await file.read(get_settings().kosint_max_doc_bytes + 1)
    if len(data) > get_settings().kosint_max_doc_bytes:
        raise HTTPException(413, "file too large")
    try:
        return ingest_file(inv_id, file.filename or "upload.txt", data, p.name)
    except UnsupportedDocument as e:
        raise HTTPException(415, f"{e}; supported: {sorted(SUPPORTED)}")
    except KeyError:
        raise HTTPException(404, "investigation not found")
    except ValueError as e:
        raise HTTPException(422, str(e))


@app.get("/api/investigations/{inv_id}/sources")
def inv_sources(inv_id: int, p: Principal = Depends(need("viewer"))):
    with get_conn() as conn:
        get_inv(conn, inv_id)
        out = rows(conn, """SELECT s.id, s.url, s.domain, s.publisher, s.source_type, s.reliability, s.title, s.published_at, s.retrieved_at, s.language,
            s.origin_group, s.collector, s.full_text, s.flags, s.meta, i.provenance, i.query found_by, length(s.content) chars, substr(s.content,1,400) preview
            FROM sources s JOIN investigation_sources i ON i.source_id=s.id WHERE i.investigation_id=? ORDER BY s.published_at DESC""", (inv_id,))
        for s in out:
            s["flags"] = jload(s["flags"], [])
            s["meta"] = jload(s["meta"], {})
        return out


@app.get("/api/sources/{sid}")
def source_detail(sid: int, p: Principal = Depends(need("viewer"))):
    with get_conn() as conn:
        s = row(conn, "SELECT * FROM sources WHERE id=?", (sid,))
        if not s:
            raise HTTPException(404, "source not found")
        s["flags"], s["meta"] = jload(s["flags"], []), jload(s["meta"], {})
        s["versions"] = rows(conn, "SELECT * FROM source_versions WHERE canonical_url=? ORDER BY id", (s["canonical_url"],)) if s["canonical_url"] else []
        s["investigations"] = rows(conn, "SELECT investigation_id, provenance, added_at FROM investigation_sources WHERE source_id=?", (sid,))
        return s


@app.get("/api/investigations/{inv_id}/claims")
def inv_claims(inv_id: int, label: str | None = None, p: Principal = Depends(need("viewer"))):
    with get_conn() as conn:
        get_inv(conn, inv_id)
        sql = """SELECT c.*, s.publisher, s.url, s.reliability, s.published_at, s.retrieved_at, s.origin_group FROM claims c JOIN sources s ON s.id=c.source_id
                 WHERE c.investigation_id=?""" + (" AND c.epistemic_label=?" if label else "") + " ORDER BY c.independent_sources DESC, c.id"
        cl = rows(conn, sql, (inv_id, label) if label else (inv_id,))
        ev = rows(conn, """SELECT ce.*, s.publisher, s.url FROM claim_evidence ce JOIN sources s ON s.id=ce.source_id JOIN claims c ON c.id=ce.claim_id
                           WHERE c.investigation_id=?""", (inv_id,))
        by = {}
        for e in ev:
            by.setdefault(e["claim_id"], []).append(e)
        for c in cl:
            c["outstanding_questions"] = jload(c["outstanding_questions"], [])
            c["supporting"] = [e for e in by.get(c["id"], []) if e["stance"] == "supports"]
            c["contradicting"] = [e for e in by.get(c["id"], []) if e["stance"] == "contradicts"]
        return cl


@app.get("/api/investigations/{inv_id}/entities")
def inv_entities(inv_id: int, p: Principal = Depends(need("viewer"))):
    with get_conn() as conn:
        get_inv(conn, inv_id)
        return rows(conn, """SELECT e.id, e.canonical_name name, e.type, e.aliases, e.country_code, e.origin, COUNT(*) mentions, COUNT(DISTINCT m.source_id) docs
            FROM entity_mentions m JOIN entities e ON e.id=m.entity_id WHERE m.investigation_id=? GROUP BY e.id ORDER BY docs DESC, mentions DESC""", (inv_id,))


@app.get("/api/entities/{eid}")
def entity_profile(eid: int, investigation_id: int | None = None, p: Principal = Depends(need("viewer"))):
    with get_conn() as conn:
        e = row(conn, "SELECT * FROM entities WHERE id=?", (eid,))
        if not e:
            raise HTTPException(404, "entity not found")
        e["aliases"] = jload(e["aliases"], [])
        f = " AND m.investigation_id=?" if investigation_id else ""
        a = (eid, investigation_id) if investigation_id else (eid,)
        e["mentions"] = rows(conn, f"""SELECT m.investigation_id, m.source_id, m.surface, m.sentence, m.method, s.publisher, s.url, s.published_at
            FROM entity_mentions m JOIN sources s ON s.id=m.source_id WHERE m.entity_id=?{f} ORDER BY s.published_at DESC LIMIT 60""", a)
        f2 = " AND r.investigation_id=?" if investigation_id else ""
        e["relationships"] = rows(conn, f"""SELECT r.*, a.canonical_name src, b.canonical_name dst FROM relationships r JOIN entities a ON a.id=r.src_entity_id
            JOIN entities b ON b.id=r.dst_entity_id WHERE (r.src_entity_id=? OR r.dst_entity_id=?){f2} LIMIT 100""", (eid, eid, *( [investigation_id] if investigation_id else [])))
        e["investigations"] = rows(conn, "SELECT DISTINCT i.id, i.title FROM entity_mentions m JOIN investigations i ON i.id=m.investigation_id WHERE m.entity_id=?", (eid,))
        return e


@app.get("/api/investigations/{inv_id}/graph")
def inv_graph(inv_id: int, include_cooccurrence: bool = True, p: Principal = Depends(need("viewer"))):
    with get_conn() as conn:
        get_inv(conn, inv_id)
        rels = rows(conn, """SELECT r.id, r.src_entity_id, r.dst_entity_id, r.rel_type, r.confidence, r.verification_status, r.source_id, r.excerpt, r.event_date
                             FROM relationships r WHERE r.investigation_id=?""" + ("" if include_cooccurrence else " AND r.rel_type!='CO_MENTIONED'"), (inv_id,))
        ids = {r["src_entity_id"] for r in rels} | {r["dst_entity_id"] for r in rels}
        nodes = rows(conn, f"""SELECT e.id, e.canonical_name label, e.type, (SELECT COUNT(DISTINCT source_id) FROM entity_mentions m WHERE m.entity_id=e.id AND m.investigation_id=?) docs
                               FROM entities e WHERE e.id IN ({','.join('?'*len(ids)) or 'NULL'})""", (inv_id, *ids))
        return {"nodes": nodes, "edges": rels}


@app.get("/api/investigations/{inv_id}/timeline")
def inv_timeline(inv_id: int, p: Principal = Depends(need("viewer"))):
    with get_conn() as conn:
        get_inv(conn, inv_id)
        ev = rows(conn, """SELECT e.*, s.publisher, s.url FROM events e JOIN sources s ON s.id=e.source_id WHERE e.investigation_id=? ORDER BY e.event_date, e.id""", (inv_id,))
        for x in ev:
            x["entity_ids"], x["also_reported_by"] = jload(x["entity_ids"], []), jload(x["also_reported_by"], [])
        trend = row(conn, "SELECT payload FROM findings WHERE investigation_id=? AND kind='trend'", (inv_id,))
        return {"events": ev, "trend": jload(trend["payload"], {}) if trend else {}}


@app.get("/api/investigations/{inv_id}/findings")
def inv_findings(inv_id: int, kind: str | None = None, p: Principal = Depends(need("viewer"))):
    with get_conn() as conn:
        get_inv(conn, inv_id)
        fs = rows(conn, "SELECT * FROM findings WHERE investigation_id=?" + (" AND kind=?" if kind else "") + " ORDER BY id",
                  (inv_id, kind) if kind else (inv_id,))
        for f in fs:
            f["payload"] = jload(f["payload"], {})
        return fs


@app.get("/api/investigations/{inv_id}/map")
def inv_map(inv_id: int, p: Principal = Depends(need("viewer"))):
    with get_conn() as conn:
        get_inv(conn, inv_id)
        return rows(conn, """SELECT e.id, e.canonical_name name, e.type, e.lat, e.lon, COUNT(*) mentions, COUNT(DISTINCT m.source_id) docs
            FROM entity_mentions m JOIN entities e ON e.id=m.entity_id WHERE m.investigation_id=? AND e.lat IS NOT NULL GROUP BY e.id ORDER BY docs DESC""", (inv_id,))


@app.get("/api/investigations/{inv_id}/reports")
def inv_reports(inv_id: int, p: Principal = Depends(need("viewer"))):
    with get_conn() as conn:
        get_inv(conn, inv_id)
        rs = rows(conn, "SELECT * FROM reports WHERE investigation_id=? ORDER BY id DESC", (inv_id,))
        for r in rs:
            r["qc"] = jload(r["qc"], {})
        return rs


@app.post("/api/investigations/{inv_id}/reports")
def regenerate_reports(inv_id: int, body: ReportIn, p: Principal = Depends(need("analyst"))):
    with get_conn() as conn:
        inv = get_inv(conn, inv_id)
    ctx = Context(inv_id, {**inv["params"], "report_languages": body.languages, "pdf": body.pdf}, inv["query"], inv["language"])
    res = ReportingAgent().run(ctx)
    qc = QualityControlAgent().run(ctx)
    return {"reports": res.metrics["reports"], "qc": qc.metrics}


@app.get("/api/reports/{rid}/download")
def download_report(rid: int, fmt: Literal["md", "html", "docx", "pdf"] = "html", p: Principal = Depends(need("viewer"))):
    with get_conn() as conn:
        r = row(conn, "SELECT * FROM reports WHERE id=?", (rid,))
    if not r:
        raise HTTPException(404, "report not found")
    path = r[{"md": "markdown_path", "html": "html_path", "docx": "docx_path", "pdf": "pdf_path"}[fmt]]
    if not path or not Path(path).exists():
        raise HTTPException(404, f"{fmt} not available for this report")
    if not r.get("published") and p.role == "viewer":
        raise HTTPException(403, "report is not published")
    base = Path(get_settings().reports_dir).resolve()
    if base not in Path(path).resolve().parents:
        raise HTTPException(403, "invalid report path")
    media = {"md": "text/markdown; charset=utf-8", "html": "text/html; charset=utf-8", "pdf": "application/pdf",
             "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document"}[fmt]
    resp = FileResponse(path, media_type=media, filename=Path(path).name if fmt != "html" else None)
    resp.headers["Content-Security-Policy"] = "default-src 'none'; style-src 'unsafe-inline'"
    return resp


@app.get("/api/approvals")
def list_approvals(status: str | None = "pending", p: Principal = Depends(need("viewer"))):
    with get_conn() as conn:
        a = rows(conn, "SELECT a.*, i.title FROM approvals a JOIN investigations i ON i.id=a.investigation_id" + (" WHERE a.status=?" if status else "") + " ORDER BY a.id DESC",
                 (status,) if status else ())
        for x in a:
            x["detail"] = jload(x["detail"], {})
        return a


@app.post("/api/approvals/{aid}")
def decide(aid: int, body: ApprovalIn, p: Principal = Depends(need("analyst"))):
    with get_conn() as conn:
        a = row(conn, "SELECT * FROM approvals WHERE id=?", (aid,))
        if not a:
            raise HTTPException(404, "approval not found")
        if a["status"] != "pending":
            raise HTTPException(409, f"already {a['status']}")
        conn.execute("UPDATE approvals SET status=?, decided_at=?, decided_by=? WHERE id=?", (body.decision, utcnow(), p.name, aid))
        audit(conn, p.name, "approval.decide", {"id": aid, "decision": body.decision, "note": body.note})
        if a["action"] == "publish_report" and body.decision == "approved":
            rid = jload(a["detail"], {}).get("report_id")
            conn.execute("UPDATE reports SET qc_status='overridden', published=1 WHERE id=?", (rid,))
            if not row(conn, "SELECT 1 FROM approvals WHERE investigation_id=? AND status='pending'", (a["investigation_id"],)):
                conn.execute("UPDATE investigations SET status='completed', updated_at=? WHERE id=? AND status='needs_review'", (utcnow(), a["investigation_id"]))
    state = None
    if a["action"] == "external_collection":
        if body.decision == "approved":
            state = orchestrator.start(a["investigation_id"], resume=True)
        else:
            with get_conn() as conn:
                conn.execute("UPDATE investigations SET status='created', updated_at=? WHERE id=?", (utcnow(), a["investigation_id"]))
    return {"id": aid, "decision": body.decision, "investigation_state": state}


@app.get("/api/search")
def search(q: str = Query(min_length=2, max_length=200), investigation_id: int | None = None, limit: int = Query(20, ge=1, le=100),
           p: Principal = Depends(need("viewer"))):
    with get_conn() as conn:
        res = hybrid_search(conn, q, limit, investigation_id)
        ents = rows(conn, "SELECT id, canonical_name name, type FROM entities WHERE canonical_name LIKE ? OR aliases LIKE ? LIMIT 10", (f"%{q}%", f"%{q}%"))
        cl = rows(conn, "SELECT id, investigation_id, claim_key, text, epistemic_label, source_id FROM claims WHERE text LIKE ? LIMIT 10", (f"%{q}%",))
    return {"sources": res, "entities": ents, "claims": cl}


@app.post("/api/pivots")
def run_pivot(body: PivotIn, p: Principal = Depends(need("analyst"))):
    target = body.target.strip()
    if body.pivot in ("rdap", "dns", "crtsh") and not re.match(r"^[a-z0-9.-]+\.[a-z]{2,}$", target.lower()):
        raise HTTPException(422, "target must be a domain name")
    if body.pivot == "wayback" and not re.match(r"^https?://", target):
        raise HTTPException(422, "target must be an http(s) URL")
    with get_conn() as conn:
        audit(conn, p.name, "pivot", {"pivot": body.pivot, "target": target})
    return PIVOTS[body.pivot](target)


@app.get("/api/settings")
def settings_view(p: Principal = Depends(need("viewer"))):
    return {"config": get_settings().public_view(), "llm": llm_status(), "collectors": collector_status(), "agents": orchestrator.describe(),
            "nlp": {"spacy_en": spacy_available(), "arabic": "gazetteer + title heuristics (no statistical Arabic NER installed)"},
            "pivots": list(PIVOTS), "reliability": methodology(), "role": p.role}


@app.get("/api/integrations")
def integrations(p: Principal = Depends(need("viewer"))):
    return {"integrations": collector_status(), "llm": llm_status()}


@app.get("/api/audit-logs")
def audit_logs(limit: int = Query(100, ge=1, le=500), p: Principal = Depends(need("viewer"))):
    with get_conn() as conn:
        items = rows(conn, "SELECT id, ts, actor, action, detail FROM audit_log ORDER BY id DESC LIMIT ?", (limit,))
        for x in items:
            x["detail"] = jload(x["detail"], {})
        return items


@app.get("/api/investigations/{inv_id}/evidence")
def evidence_ledger(inv_id: int, p: Principal = Depends(need("viewer"))):
    with get_conn() as conn:
        get_inv(conn, inv_id)
        return rows(conn, """SELECT ce.id, ce.claim_id, c.claim_key, c.text AS claim_text, c.epistemic_label, ce.stance, ce.excerpt,
            ce.similarity, ce.reason, ce.published_at, ce.collected_at, ce.provenance, ce.verification_status, ce.confidence,
            s.id AS source_id, s.url, s.publisher, s.reliability, s.origin_group, s.title
            FROM claim_evidence ce JOIN claims c ON c.id=ce.claim_id JOIN sources s ON s.id=ce.source_id
            WHERE c.investigation_id=? ORDER BY c.id, ce.id""", (inv_id,))


@app.get("/api/investigations/{inv_id}/hypotheses")
def inv_hypotheses(inv_id: int, p: Principal = Depends(need("viewer"))):
    with get_conn() as conn:
        get_inv(conn, inv_id)
        out = rows(conn, "SELECT * FROM hypotheses WHERE investigation_id=? ORDER BY id", (inv_id,))
        for h in out:
            h["payload"] = jload(h["payload"], {})
        return out


@app.get("/api/investigations/{inv_id}/assessments")
def inv_assessments(inv_id: int, p: Principal = Depends(need("viewer"))):
    with get_conn() as conn:
        get_inv(conn, inv_id)
        out = rows(conn, "SELECT * FROM assessments WHERE investigation_id=? ORDER BY id", (inv_id,))
        for a in out:
            a["payload"] = jload(a["payload"], {})
        return out


@app.get("/api/investigations/{inv_id}/documents")
def inv_documents(inv_id: int, p: Principal = Depends(need("viewer"))):
    with get_conn() as conn:
        get_inv(conn, inv_id)
        return rows(conn, "SELECT * FROM documents WHERE investigation_id=? ORDER BY id", (inv_id,))


@app.get("/api/watchlists")
def list_watchlists(p: Principal = Depends(need("viewer"))):
    with get_conn() as conn:
        return rows(conn, "SELECT * FROM watchlists ORDER BY id DESC")


@app.post("/api/watchlists", status_code=201)
def create_watchlist(body: WatchlistIn, p: Principal = Depends(need("analyst"))):
    with get_conn() as conn:
        cur = conn.execute(
            "INSERT INTO watchlists (name, query, language, created_by, created_at) VALUES (?,?,?,?,?)",
            (body.name, body.query, body.language, p.name, utcnow()),
        )
        audit(conn, p.name, "watchlist.create", {"id": cur.lastrowid, "name": body.name})
        return {"id": cur.lastrowid}


@app.post("/api/watchlists/{wid}/scan")
def scan_watchlist(wid: int, p: Principal = Depends(need("analyst"))):
    """Keyword match against stored sources. A match is not an assessment of intent or coordination."""
    with get_conn() as conn:
        w = row(conn, "SELECT * FROM watchlists WHERE id=?", (wid,))
        if not w:
            raise HTTPException(404, "watchlist not found")
        hits = rows(conn, """SELECT id, title, url FROM sources
                             WHERE LOWER(coalesce(title,'')) LIKE LOWER(?) OR LOWER(coalesce(content,'')) LIKE LOWER(?)
                             ORDER BY id DESC LIMIT 30""", (f"%{w['query']}%", f"%{w['query']}%"))
        created = 0
        for h in hits:
            if row(conn, "SELECT id FROM alerts WHERE watchlist_id=? AND source_id=?", (wid, h["id"])):
                continue
            conn.execute(
                "INSERT INTO alerts (watchlist_id, source_id, title, detail, status, created_at) VALUES (?,?,?,?,?,?)",
                (wid, h["id"], (h["title"] or h["url"] or "source")[:300],
                 jdump({"note": "Keyword match only. This is not an assessment of coordination, attribution, or intent.", "url": h["url"]}),
                 "open", utcnow()),
            )
            created += 1
        audit(conn, p.name, "watchlist.scan", {"id": wid, "matched": len(hits), "new_alerts": created})
    return {"matched": len(hits), "new_alerts": created}


@app.get("/api/alerts")
def list_alerts(status: str | None = "open", p: Principal = Depends(need("viewer"))):
    with get_conn() as conn:
        if status:
            items = rows(conn, "SELECT * FROM alerts WHERE status=? ORDER BY id DESC LIMIT 200", (status,))
        else:
            items = rows(conn, "SELECT * FROM alerts ORDER BY id DESC LIMIT 200")
        for a in items:
            a["detail"] = jload(a["detail"], {})
        return items


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")


app.mount("/static", StaticFiles(directory=STATIC), name="static")
