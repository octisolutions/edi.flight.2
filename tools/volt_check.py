#!/usr/bin/env python3
"""Opens the Volt Watch page in a real browser with live data and prints what it shows."""
import subprocess, sys, time
from playwright.sync_api import sync_playwright
srv = subprocess.Popen([sys.executable, "-m", "http.server", "8123", "-d", "grid-web"], stderr=subprocess.DEVNULL)
time.sleep(1)
errs = []
with sync_playwright() as p:
    b = p.chromium.launch()
    g = b.new_page(viewport={"width": 390, "height": 844}, device_scale_factor=2)
    g.on("pageerror", lambda e: errs.append(str(e)))
    g.goto("http://localhost:8123/")
    g.wait_for_timeout(45000)
    for s in ("#state", "#head", "#figs", "#scotcut", "#consnote", "#srcs", "#gsps"):
        print(s, "|", g.inner_text(s).replace("\n", " / ")[:1500])
    for r in ("east-midlands", "south-west", "south-wales"):
        g.click('[data-k="r:%s"]' % r)
        g.wait_for_timeout(5000)
        print(r, "|", g.inner_text("#gsps").replace("\n", " / ")[:500])
    g.click('[data-k="f:WIND"]')
    g.wait_for_timeout(500)
    print("wind |", g.inner_text("#sheet").replace("\n", " / "))
    g.keyboard.press("Escape")
    g.evaluate("scrollTo(0,0)")
    g.screenshot(path="volt.png", full_page=True)
    b.close()
srv.kill()
print("page errors:", errs or "none")
sys.exit(bool(errs))
