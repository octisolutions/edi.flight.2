#!/usr/bin/env python3
"""
Rolling 24-hour log of emergency squawks (7700 / 7600 / 7500) worldwide.

Run by .github/workflows/squawk-log.yml every 5 minutes. Each run polls for a few
minutes (one request every ~10 s), updates the log and drops anything older than
24 hours. Squawk Watch downloads the result on launch.

Usage: squawk_log.py <log.json> <seconds_to_poll>
"""
import json, os, sys, time, urllib.request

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


def main():
    path, seconds = sys.argv[1], int(sys.argv[2])
    try:
        with open(path) as f:
            log = json.load(f)
    except Exception:  # noqa: BLE001
        log = {"events": []}
    events = log.get("events", [])
    active = {}                     # code -> set of hex seen in the latest successful poll
    start = time.time()
    prov = 0
    polls = ok = 0
    cursor = 0
    while time.time() - start < seconds:
        code = CODES[cursor % len(CODES)]
        cursor += 1
        aircraft, prov = fetch(code, prov)
        polls += 1
        if aircraft is not None:
            ok += 1
            active[code] = update(events, code, aircraft, now_ms())
        time.sleep(POLL_EVERY_S)

    t = now_ms()
    events = [e for e in events if t - e["lastSeen"] < WINDOW_MS]
    for e in events:
        e["active"] = e["hex"] in active.get(e["squawk"], set()) and t - e["lastSeen"] < 5 * 60 * 1000
    events.sort(key=lambda e: e["lastSeen"], reverse=True)
    log = {"updated": t, "source": PROVIDERS[prov][0], "polls": polls, "ok": ok, "events": events}
    with open(path, "w") as f:
        json.dump(log, f, separators=(",", ":"))
    print(f"polls {polls} ok {ok} via {PROVIDERS[prov][0]}; {len(events)} events in last 24 h "
          f"({sum(1 for e in events if e['active'])} active)", flush=True)
    if ok == 0:
        sys.exit("No data source reachable this run")


if __name__ == "__main__":
    main()
