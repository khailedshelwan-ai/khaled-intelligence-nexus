"""Capture UI screenshots with Playwright + system Chrome. Usage: python scripts/screenshots.py [base] [investigation_id]"""
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
base = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8077"
inv = sys.argv[2] if len(sys.argv) > 2 else "1"
token = (ROOT / "data" / "admin_token").read_text().strip()
out = ROOT / "screenshots"
out.mkdir(exist_ok=True)
views = ["dashboard", "new", "projects", "agents", "map", "entities", "graph", "timeline", "narratives", "evidence", "risk", "reports", "kb", "settings"]
with sync_playwright() as p:
    b = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
    pg = b.new_page(viewport={"width": 1440, "height": 900})
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.goto(f"{base}/#token={token}")
    pg.evaluate(f"localStorage.setItem('kosint_inv','{inv}'); localStorage.setItem('kosint_lang','en')")
    pg.goto(base)
    pg.wait_for_selector("#whoami:not(:empty)", timeout=15000)
    for i, v in enumerate(views, 1):
        pg.click(f".sidebar a[data-view='{v}']")
        if v == "kb":
            pg.fill("#view input", "Hormuz")
            pg.keyboard.press("Enter")
        if v == "entities":
            time.sleep(1.5)
            pg.click("#view table tbody tr >> nth=0")
        time.sleep({"graph": 7, "map": 5, "reports": 4}.get(v, 2.5))
        pg.screenshot(path=str(out / f"{i:02d}_{v}.png"), full_page=v not in ("graph", "map"))
        print("saved", v)
    pg.click("#langBtn")
    for v in ("dashboard", "risk", "reports"):
        pg.click(f".sidebar a[data-view='{v}']")
        if v == "reports":
            time.sleep(1.5)
            pg.select_option("#view select", "ar")
        time.sleep(3)
        pg.screenshot(path=str(out / f"ar_{v}.png"), full_page=False)
        print("saved ar", v)
    pg.click("#langBtn")
    pg.set_viewport_size({"width": 390, "height": 844})
    pg.click("#menuBtn")
    time.sleep(1)
    pg.screenshot(path=str(out / "mobile_menu.png"))
    b.close()
    print("page errors:", errors)
