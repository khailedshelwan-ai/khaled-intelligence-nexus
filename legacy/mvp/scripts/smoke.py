import json, sys, logging
sys.path.insert(0, ".")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
from app.services import create_investigation
from app.agents import orchestrator
inv = create_investigation("Smoke test", sys.argv[1] if len(sys.argv) > 1 else "Iran Saudi Arabia",
                           params={"max_sources": 12, "languages": ["en"], "pdf": False})
print(orchestrator.start(inv, background=False))
from app.db import get_conn, rows
with get_conn() as c:
    for r in rows(c, "SELECT agent,status,summary,error FROM agent_runs WHERE investigation_id=?", (inv,)):
        print(r["agent"], r["status"], r["summary"], (r["error"] or "")[:1500])
