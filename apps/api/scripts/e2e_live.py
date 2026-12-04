"""Run one live public-source investigation through the HTTP API and print what persisted.

Usage (API already listening):
  KOSINT_API_KEYS=... python scripts/e2e_live.py
"""
from __future__ import annotations

import json
import os
import time

import httpx

BASE = os.environ.get("KIN_BASE", "http://127.0.0.1:8000")
TOKEN = os.environ["KIN_TOKEN"]
H = {"Authorization": f"Bearer {TOKEN}"}


def main() -> None:
    body = {
        "title": "Red Sea: Saudi Arabia, Iran, and the Houthis",
        "query": "Saudi Arabia Iran Houthis Red Sea",
        "query_ar": "السعودية إيران الحوثيون البحر الأحمر",
        "languages": ["en", "ar"],
        "collectors": ["rss", "bing_news", "un_news", "worldbank"],
        "max_sources": 10,
        "pdf": False,
        "auto_run": True,
        "require_publish_approval": False,
    }
    with httpx.Client(timeout=60) as client:
        created = client.post(f"{BASE}/api/investigations", json=body, headers=H)
        created.raise_for_status()
        inv = created.json()["id"]
        print("created", inv, created.json().get("state"), flush=True)
        status = ""
        detail: dict = {}
        deadline = time.time() + int(os.environ.get("KIN_E2E_TIMEOUT", "240"))
        while time.time() < deadline:
            detail = client.get(f"{BASE}/api/investigations/{inv}", headers=H).json()
            status = detail["status"]
            runs = {r["agent"]: r["status"] for r in detail.get("runs", [])}
            print(status, runs, flush=True)
            if status in ("completed", "needs_review", "failed"):
                break
            time.sleep(4)
        sources = client.get(f"{BASE}/api/investigations/{inv}/sources", headers=H).json()
        claims = client.get(f"{BASE}/api/investigations/{inv}/claims", headers=H).json()
        graph = client.get(f"{BASE}/api/investigations/{inv}/graph", headers=H).json()
        evidence = client.get(f"{BASE}/api/investigations/{inv}/evidence", headers=H).json()
        reports = client.get(f"{BASE}/api/investigations/{inv}/reports", headers=H).json()
        summary = {
            "id": inv,
            "status": status,
            "error": detail.get("error"),
            "runs": {r["agent"]: r["status"] for r in detail.get("runs", [])},
            "sources": len(sources),
            "source_sample": [{"publisher": s.get("publisher"), "url": s.get("url"), "origin_group": s.get("origin_group")} for s in sources[:8]],
            "claims": len(claims),
            "evidence": len(evidence),
            "graph_nodes": len(graph.get("nodes") or []),
            "graph_edges": len(graph.get("edges") or []),
            "reports": [{"id": r["id"], "language": r["language"], "qc_status": r["qc_status"]} for r in reports],
        }
        ar = next((r for r in reports if r["language"] == "ar"), None)
        if ar:
            md = client.get(f"{BASE}/api/reports/{ar['id']}/download", params={"fmt": "md"}, headers=H).text
            summary["arabic_report_chars"] = len(md)
            summary["arabic_has_rtl_heading"] = "تقرير" in md or "استخبار" in md or md.startswith("#")
            summary["arabic_excerpt"] = md[:400]
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        out = os.environ.get("KIN_E2E_OUT", "/tmp/kin-e2e.json")
        with open(out, "w", encoding="utf-8") as f:
            json.dump(summary, f, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()
