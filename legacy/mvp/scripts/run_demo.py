"""Live end-to-end demo through the running HTTP API (real network collection).

Usage: python scripts/run_demo.py [--base http://localhost:8077] [--max 40]
Reads the token from data/admin_token unless KOSINT_TOKEN is set. Copies the produced
reports to reports/demo/.
"""
import argparse
import json
import os
import shutil
import sys
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
ap = argparse.ArgumentParser()
ap.add_argument("--base", default="http://localhost:8077")
ap.add_argument("--max", type=int, default=40)
ap.add_argument("--query", default="Saudi Arabia Iran Houthis")
ap.add_argument("--query-ar", default="السعودية إيران الحوثيون")
a = ap.parse_args()
token = os.environ.get("KOSINT_TOKEN") or (ROOT / "data" / "admin_token").read_text().strip()
H = {"Authorization": f"Bearer {token}"}
c = httpx.Client(base_url=a.base, headers=H, timeout=60)
body = {"title": "Gulf security: Iran–Saudi–Houthi escalation (live demo)", "query": a.query, "query_ar": a.query_ar,
        "subject_type": "topic", "languages": ["en", "ar"], "max_sources": a.max, "horizon_days": 30, "counter_search": True}
r = c.post("/api/investigations", json=body)
r.raise_for_status()
inv = r.json()["id"]
print("investigation", inv, r.json()["state"], flush=True)
t0 = time.time()
while True:
    d = c.get(f"/api/investigations/{inv}").json()
    done = [x["agent"] for x in d["runs"] if x["status"] in ("succeeded", "failed", "blocked")]
    print(f"[{int(time.time() - t0)}s] {d['status']} — finished agents: {', '.join(done)}", flush=True)
    if d["status"] in ("completed", "needs_review", "failed"):
        break
    time.sleep(10)
for x in d["runs"]:
    print(f"  {x['agent']:13s} {x['status']:10s} {x['summary'] or x['error']}")
reps = c.get(f"/api/investigations/{inv}/reports").json()
out = ROOT / "reports" / "demo"
out.mkdir(parents=True, exist_ok=True)
for rep in reps:
    print(f"report #{rep['id']} {rep['language']} QC={rep['qc_status']} {json.dumps(rep['qc'].get('stats'))} issues={rep['qc'].get('issues')}")
    for k in ("markdown_path", "html_path", "docx_path", "pdf_path"):
        if rep.get(k):
            shutil.copy(rep[k], out / Path(rep[k]).name)
print("copied to", out)
sys.exit(0 if d["status"] in ("completed", "needs_review") else 1)
