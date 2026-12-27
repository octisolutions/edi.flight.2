#!/usr/bin/env python3
"""
Collects the two Volt Watch feeds that browsers are not allowed to read directly
(Sheffield Solar and National Grid Electricity Distribution) and publishes them on the
`grid-data` branch, where the web page can load them. The Fire TV app does not need this.

usage: volt_relay.py <seconds to run>
"""
import csv, io, json, os, re, shutil, subprocess, sys, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

NG = "https://connecteddata.nationalgrid.co.uk/api/3/action/package_show?id=live-gsp-data-"
REGIONS = ["west-midlands", "east-midlands", "south-west", "south-wales"]
OUT = "relay"


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "VoltWatch/1.0 (github.com/%s)" % os.environ["GITHUB_REPOSITORY"]})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8-sig")


def num(row, key):
    try:
        return float(row.get(key) or 0)
    except ValueError:
        return 0.0


def site(res):
    name = re.sub(r"(_[a-z]+)?\.csv$", "", res["name"], flags=re.I)
    rows = []
    try:
        for r in csv.DictReader(io.StringIO(get(res["url"]))):
            if r.get("Timestamp") and r.get("Net Demand"):
                rows.append({"t": r["Timestamp"].replace(" ", "T"), "nd": num(r, "Net Demand"), "gen": num(r, "Generation"),
                             "solar": num(r, "Solar"), "wind": num(r, "Wind")})
    except Exception as e:
        print("  ", name, e)
    return {"name": name, "rows": sorted(rows, key=lambda x: x["t"])[-72:]}


def save(name, data):
    with open(os.path.join(OUT, name), "w") as f:
        json.dump(data, f, separators=(",", ":"))


def collect():
    n = 0
    now = datetime.now(timezone.utc)
    try:
        f = "%Y-%m-%dT%H:%M:%S"
        d = json.loads(get("https://api.pvlive.uk/pvlive/api/v4/gsp/0?start=%s&end=%s" % ((now - timedelta(days=1)).strftime(f), now.strftime(f))))["data"]
        if d:
            save("solar.json", d)
            n += 1
    except Exception as e:
        print("solar:", e)
    for reg in REGIONS:
        try:
            res = [r for r in json.loads(get(NG + reg))["result"]["resources"] if r["format"] == "CSV"]
            with ThreadPoolExecutor(4) as p:
                sites = list(p.map(site, res))
            good = sum(bool(s["rows"]) for s in sites)
            print(reg, good, "of", len(sites), "sites, latest", max([s["rows"][-1]["t"] for s in sites if s["rows"]] or ["-"]))
            if good:
                save("gsp-%s.json" % reg, sites)
                n += 1
        except Exception as e:
            print(reg, e)
    return n


def publish():
    g = lambda *a: subprocess.run(["git", "-C", OUT, *a], check=True, capture_output=True, text=True)
    shutil.rmtree(os.path.join(OUT, ".git"), ignore_errors=True)  # one commit only, so the branch never grows
    g("init", "-q", "-b", "grid-data")
    g("add", "-A")
    g("-c", "user.name=volt-watch", "-c", "user.email=actions@users.noreply.github.com", "commit", "-qm", "Volt Watch feeds")
    try:
        g("push", "-qf", "https://x-access-token:%s@github.com/%s" % (os.environ["GH_TOKEN"], os.environ["GITHUB_REPOSITORY"]), "grid-data")
        print("published", datetime.now(timezone.utc).strftime("%H:%M"), flush=True)
    except subprocess.CalledProcessError:
        print("push failed, will try again next round", flush=True)


os.makedirs(OUT, exist_ok=True)
end = time.time() + int(sys.argv[1])
while True:
    if collect():
        publish()
    if time.time() + 600 > end:
        break
    time.sleep(600)
