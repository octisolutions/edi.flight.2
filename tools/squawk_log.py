#!/usr/bin/env python3
"""
Rolling 24-hour log of emergency squawks (7700 / 7600 / 7500) worldwide.

Run by .github/workflows/squawk-log.yml. Each run polls for up to ~5 hours (one
request every ~10 s), publishes the log to the `squawk-data` branch every 5 minutes,
and drops anything older than 24 hours. Squawk Watch downloads the result on launch.

Usage: squawk_log.py <log.json> <seconds_to_poll>
"""
import json, os, shutil, subprocess, sys, tempfile, time, urllib.request

CODES = ["7700", "7600", "7500"]
PROVIDERS = [
    ("adsb.lol",       "https://api.adsb.lol/v2/sqk/{code}"),
    ("airplanes.live", "https://api.airplanes.live/v2/squawk/{code}"),
    ("adsb.fi",        "https://opendata.adsb.fi/api/v2/sqk/{code}"),
]
if os.environ.get("SQUAWK_TEST_URL"):                      # local testing only
    PROVIDERS = [("test", os.environ["SQUAWK_TEST_URL"])]

WINDOW_MS = 24 * 3600 * 1000
SAME_EVENT_GAP_MS = 30 * 60 * 1000      # same aircraft + code within 30 min = same event
TRAIL_EVERY_MS = 60 * 1000
TRAIL_MAX = 90
POLL_EVERY_S = int(os.environ.get("SQUAWK_POLL_S", "10"))                      # one request every 10 s, cycling the three codes
UA = "SquawkWatch-logger/1.0 (personal TV app; github.com/octisolutions/edi.flight.2)"


def now_ms():
    return int(time.time() * 1000)


def fetch(code, start_at):
    """Try providers starting from the last one that worked. Returns (aircraft list, provider index)."""
    for k in range(len(PROVIDERS)):
        i = (start_at + k) % len(PROVIDERS)
        name, url = PROVIDERS[i]
        try:
            req = urllib.request.Request(url.replace("{code}", code), headers={"User-Agent": UA, "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=10) as r:
                data = json.loads(r.read().decode("utf-8"))
            return (data.get("ac") or data.get("aircraft") or []), i
        except Exception as e:  # noqa: BLE001
            print(f"  {name} {code}: {e}", flush=True)
    return None, start_at


def diagnose():
    """One-off format check printed in the Actions log (squawk lists + adsb.fi v3 location search)."""
    for label, url in [("adsb.fi sqk 7700", "https://opendata.adsb.fi/api/v2/sqk/7700"),
                       ("adsb.fi v3 point EDI 25nm", "https://opendata.adsb.fi/api/v3/lat/55.95/lon/-3.37/dist/25"),
                       ("adsb.fi v2 point EDI 25nm", "https://opendata.adsb.fi/api/v2/lat/55.95/lon/-3.37/dist/25")]:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=10) as r:
                d = json.loads(r.read().decode("utf-8"))
            lst = d.get("ac") or d.get("aircraft") or []
            print(f"DIAG {label}: keys={sorted(d.keys())} count={len(lst)} sample_keys={sorted(lst[0].keys())[:25] if lst else []}", flush=True)
        except Exception as e:  # noqa: BLE001
            print(f"DIAG {label}: {e}", flush=True)
        time.sleep(1.2)


def update(events, code, aircraft, t):
    seen = set()
    for a in aircraft:
        if not isinstance(a.get("lat"), (int, float)) or not isinstance(a.get("lon"), (int, float)) or not a.get("hex"):
            continue
        if a.get("squawk") and a["squawk"] != code:
            continue
        hexid = a["hex"]
        seen.add(hexid)
        ev = next((e for e in events if e["hex"] == hexid and e["squawk"] == code and t - e["lastSeen"] < SAME_EVENT_GAP_MS), None)
        if ev is None:
            ev = {"id": f"{hexid}-{code}-{t}", "hex": hexid, "squawk": code, "firstSeen": t, "trail": [],
                  "startAlt": None, "startTrack": None}
            events.append(ev)
            print(f"  NEW {code} {(a.get('flight') or '').strip() or hexid} {a.get('t', '')}", flush=True)
        ground = a.get("alt_baro") == "ground"
        alt = 0 if ground else (a["alt_baro"] if isinstance(a.get("alt_baro"), (int, float)) else a.get("alt_geom", ev.get("alt", 0)) or 0)
        ev.update({
            "lastSeen": t, "lat": round(a["lat"], 4), "lon": round(a["lon"], 4), "ground": ground, "alt": alt,
            "gs": round(a.get("gs") or 0), "track": a.get("track", ev.get("track")),
            "vr": a.get("baro_rate", a.get("geom_rate", 0)) or 0,
            "cs": (a.get("flight") or "").strip() or ev.get("cs", ""),
            "reg": a.get("r") or ev.get("reg", ""), "type": a.get("t") or ev.get("type", ""),
        })
        if a.get("emergency") and a["emergency"] != "none":
            ev["emergency"] = a["emergency"]
        if isinstance(a.get("dbFlags"), int) and a["dbFlags"] & 1:
            ev["mil"] = True
        if a.get("ownOp"):
            ev["ownOp"] = a["ownOp"]
        if ev["startAlt"] is None and not ground:
            ev["startAlt"] = alt
        if ev["startTrack"] is None and isinstance(ev.get("track"), (int, float)):
            ev["startTrack"] = ev["track"]
        ev["minAlt"] = min(ev.get("minAlt", alt), alt)
        trail = ev["trail"]
        if not trail or t - trail[-1][0] >= TRAIL_EVERY_MS:
            trail.append([t, round(a["lat"], 3), round(a["lon"], 3), round(alt), round(ev.get("track") or 0)])
            del trail[:-TRAIL_MAX]
    return seen


PUBLISH_EVERY_S = int(os.environ.get("SQUAWK_PUBLISH_S", "300"))


def save(path, events, active, prov, polls, ok):
    t = now_ms()
    events[:] = [e for e in events if t - e["lastSeen"] < WINDOW_MS]
    for e in events:
        e["active"] = e["hex"] in active.get(e["squawk"], set()) and t - e["lastSeen"] < 5 * 60 * 1000
    events.sort(key=lambda e: e["lastSeen"], reverse=True)
    log = {"updated": t, "source": PROVIDERS[prov][0], "polls": polls, "ok": ok, "events": events}
    with open(path, "w") as f:
        json.dump(log, f, separators=(",", ":"))
    print(f"saved: polls {polls} ok {ok} via {PROVIDERS[prov][0]}; {len(events)} events in last 24 h "
          f"({sum(1 for e in events if e['active'])} active)", flush=True)


def publish(path):
    """Force-push the log as a single commit on the squawk-data branch (needs PUBLISH_REPO + GH_TOKEN)."""
    repo, token = os.environ.get("PUBLISH_REPO"), os.environ.get("GH_TOKEN")
    if not repo or not token:
        return
    d = tempfile.mkdtemp()
    try:
        shutil.copy(path, os.path.join(d, "squawks.json"))
        git = ["git", "-C", d, "-c", "user.name=squawk-log",
               "-c", "user.email=41898282+github-actions[bot]@users.noreply.github.com"]
        subprocess.run(git + ["init", "-q", "-b", "squawk-data"], check=True)
        subprocess.run(git + ["add", "squawks.json"], check=True)
        subprocess.run(git + ["commit", "-qm", "Rolling 24 h squawk log"], check=True)
        r = subprocess.run(git + ["push", "-qf", f"https://x-access-token:{token}@github.com/{repo}", "squawk-data"],
                           capture_output=True, text=True)
        print("published" if r.returncode == 0 else "publish failed (will retry next time)", flush=True)
    finally:
        shutil.rmtree(d, ignore_errors=True)


def main():
    path, seconds = sys.argv[1], int(sys.argv[2])
    if os.environ.get("SQUAWK_DIAG"):
        diagnose()
    try:
        with open(path) as f:
            log = json.load(f)
    except Exception:  # noqa: BLE001
        log = {"events": []}
    events = log.get("events", [])
    active = {}                     # code -> set of hex seen in the latest successful poll
    start = time.time()
    # start with the source that worked last run (GitHub's servers can't reach every provider)
    prov = next((i for i, p in enumerate(PROVIDERS) if p[0] == log.get("source")), 0)
    polls = ok = 0
    cursor = 0
    last_pub = time.time()
    while time.time() - start < seconds:
        code = CODES[cursor % len(CODES)]
        cursor += 1
        aircraft, prov = fetch(code, prov)
        polls += 1
        if aircraft is not None:
            ok += 1
            active[code] = update(events, code, aircraft, now_ms())
        if time.time() - last_pub >= PUBLISH_EVERY_S and ok:
            save(path, events, active, prov, polls, ok)
            publish(path)
            last_pub = time.time()
        time.sleep(POLL_EVERY_S)

    save(path, events, active, prov, polls, ok)
    if ok == 0:
        sys.exit("No data source reachable this run")
    publish(path)


if __name__ == "__main__":
    main()
