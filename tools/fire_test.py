#!/usr/bin/env python3
"""Does NASA fire data make maet's dust forecast better? One idea, decided in advance, tested on unseen days.

Idea: add one input, "smoke from fires upwind in the last 24 hours", using the same smoke score as the
app's fire warning (index.html fireRisk): fire power x cos^4(angle to the wind) x e^(-km/50) / wind speed,
for fires the wind can reach in 24 h (max 300 km). The model gets log(1 + score).

Compared with the app's current model (with upwind stations), trained on the same days (21 days before
the test) and scored on the last 9 days at the 9 PCD stations in Bangkok.

Needs a free NASA FIRMS MAP_KEY (https://firms.modaps.eosdis.nasa.gov/api/map_key), saved on one line in
tools/.firms_key (ignored by git) or in the FIRMS_MAP_KEY environment variable. The key is never printed.

    python3 tools/fire_test.py --cache /tmp/firms
    python3 tools/fire_test.py --cache /tmp/firms --export tools/trend_model.json   # only if it helps

Standard library only.
"""
import argparse
import csv
import io
import json
import math
import os
import statistics as st
import sys
import time
from calendar import timegm

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import backtest_trend as bt  # noqa: E402
import spike_test as sp      # noqa: E402

H = bt.H
API = "https://firms.modaps.eosdis.nasa.gov/api/area/csv"
SOURCES = ["VIIRS_NOAA20_NRT", "VIIRS_NOAA21_NRT", "VIIRS_SNPP_NRT"]
BOX = "92,5,110,24"                      # west,south,east,north: Thailand and neighbours
FIRE_KM, FADE_KM, CALM_KM = 300, 50, 30  # same as the app


def read_key():
    k = os.environ.get("FIRMS_MAP_KEY", "").strip()
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".firms_key")
    if not k and os.path.exists(p):
        k = open(p).read().strip()
    if not k:
        raise SystemExit("No FIRMS key: save it on one line in tools/.firms_key")
    return k


def download(key, cache, first, last):
    os.makedirs(cache, exist_ok=True)
    day = first - first % 86400
    while day <= last:
        d = time.strftime("%Y-%m-%d", time.gmtime(day))
        span = max(1, min(5, int((last - day) // 86400) + 1))   # FIRMS allows 1-5 days per request
        for src in SOURCES:
            out = os.path.join(cache, f"{src}_{d}.csv")
            if os.path.exists(out):
                continue
            try:
                text = bt.fetch(f"{API}/{key}/{src}/{BOX}/{span}/{d}")
            except Exception as e:  # never print the URL: it contains the key
                print(f"  {src} {d}: download failed ({type(e).__name__})")
                continue
            if not text.startswith("latitude"):
                print(f"  {src} {d}: FIRMS said: {text.strip()[:80]}")
                continue
            open(out, "w").write(text)
        day += 5 * 86400


def load_fires(cache):
    cells = {}
    for fn in os.listdir(cache):
        if not (fn.startswith("VIIRS_") and fn.endswith(".csv")):   # only files this script downloaded
            continue
        for r in csv.DictReader(io.StringIO(open(os.path.join(cache, fn)).read())):
            try:
                lat, lon, frp = float(r["latitude"]), float(r["longitude"]), float(r["frp"])
            except (KeyError, ValueError):
                continue
            if r.get("confidence", "").lower() in ("l", "low") or frp <= 0:
                continue
            t = timegm(time.strptime(f'{r["acq_date"]} {r["acq_time"].zfill(4)}', "%Y-%m-%d %H%M"))
            k = (round(lat / 0.004), round(lon / 0.004), r["acq_date"])   # same fire seen twice in a day: keep one
            if k not in cells or cells[k][2] < frp:
                cells[k] = (lat, lon, frp, t)
    return sorted(cells.values(), key=lambda f: f[3])


class FireScore:
    """Smoke score at a station from fires detected in the 24 h before t0."""

    def __init__(self, fires, pos):
        self.by_station = {}
        for sid, p in pos.items():
            near = []
            for lat, lon, frp, t in fires:
                if abs(lat - p[0]) > 3 or abs(lon - p[1]) > 3:
                    continue
                d = sp.km(p, (lat, lon))
                if d <= FIRE_KM:
                    near.append((t, d, sp.bearing(p, (lat, lon)), frp))
            self.by_station[sid] = near   # sorted by time

    def __call__(self, sid, t0, wd, ws):
        if ws is None:
            return 0.0
        calm = wd is None or ws < 3
        reach = CALM_KM if calm else min(FIRE_KM, ws * 24)
        u = max(ws / 3.6, 1)
        s = 0.0
        for t, d, b, frp in self.by_station[sid]:
            if t > t0:
                break
            if t <= t0 - 24 * H or d > reach:
                continue
            if calm:
                a = 0.5
            else:
                c = math.cos(math.radians(b - wd))
                a = c ** 4 if c > 0 else 0
                if a < 0.05:
                    continue
            s += frp * a * math.exp(-d / FADE_KM)
        return s / u


def build(D, L, lo, hi, P, fire):
    X, y, meta = [], [], []
    for sid, *_ in bt.STATIONS:
        o, m = D.obs.get(sid, {}), D.models[sid]
        for t0, v0 in o.items():
            v1 = o.get(t0 + L)
            if v1 is None or v1 < 1 or v0 < bt.MIN_PM or t0 < lo or t0 + L > hi:
                continue
            wd, ws = m["wd"].get(t0), m["ws"].get(t0)
            x = bt.features(t0, v0, o, m, L, P) + list(sp.upwind(t0, None, v0, wd, ws, D.others[sid], D.obs))
            if fire:
                x.append(math.log1p(fire(sid, t0, wd, ws)))
            X.append(x); y.append(math.log(v1 / v0)); meta.append((v0, v1))
    return X, y, meta


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--cache", required=True, help="folder for downloaded FIRMS files")
    ap.add_argument("--days", type=int, default=30)
    ap.add_argument("--export", metavar="FILE")
    a = ap.parse_args()
    key = read_key()

    import improve_model as im  # reuse its data loader
    D = im.Data(a.days)
    print("Downloading NASA FIRMS fire history (cached) ...")
    download(key, a.cache, D.first - 86400, D.last)
    fires = load_fires(a.cache)
    print(f"{len(fires)} fire spots near Thailand")
    fire = FireScore(fires, {sid: (lat, lon) for sid, lat, lon, _ in bt.STATIONS})

    test_lo = (D.last - 9 * 86400) // H * H
    train_lo = test_lo - 21 * 86400
    P = bt.profile({s[0]: D.obs.get(s[0], {}) for s in bt.STATIONS}, test_lo)
    nonzero = st.mean(fire(sid, t, D.models[sid]["wd"].get(t), D.models[sid]["ws"].get(t)) > 0.5
                      for sid, *_ in bt.STATIONS for t in list(D.obs.get(sid, {}))[::6])
    print(f"Hours with some smoke score upwind: {bt.pct(nonzero)}\n")
    print(f"{'Final exam (9 unseen days)':30s} {'err 1h':>7s} {'err 3h':>7s} {'err 6h':>7s}  new rises caught  false  within ±5  right dir")
    W = {}
    for name, f in (("current app model", None), ("+ fires upwind (NASA)", fire)):
        res = {}
        for L in (1, 3, 6):
            Xtr, ytr, _ = build(D, L * H, train_lo, test_lo, P, f)
            w = bt.fit(Xtr, ytr)
            if f and L == 3:
                W["fire3"] = w[-1]
            Xte, _, meta = build(D, L * H, test_lo, D.last + H, P, f)
            res[L] = [(v0, v1, bt.predict(w, x)) for x, (v0, v1) in zip(Xte, meta)]
        s = im.summary(res)
        print(f"{name:30s} {s['mae'][1]:7.2f} {s['mae'][3]:7.2f} {s['mae'][6]:7.2f}  {bt.pct(s['caught']):>16s} "
              f"{bt.pct(s['fa']):>6s} {bt.pct(s['within']):>10s} {bt.pct(s['dir']):>10s}")
    print(f"\nFire weight (3 h): {W['fire3']:+.3f} (positive = more smoke upwind, more dust later)")

    if a.export:
        Pa = bt.profile({s[0]: D.obs.get(s[0], {}) for s in bt.STATIONS}, D.last + H)
        lo = D.last - 30 * 86400
        Wa = {str(L): [round(v, 4) for v in bt.fit(*build(D, L * H, lo, D.last + H, Pa, fire)[:2])] for L in bt.HORIZONS}
        fmt = lambda t: time.strftime("%d %b", time.gmtime(t + 7 * H))
        out = {"made": time.strftime("%Y-%m-%d", time.gmtime(time.time() + 7 * H)), "from": fmt(lo), "to": fmt(D.last),
               "features": ["start"] + bt.FEATURES + ["upwind change (3 h)", "upwind dirtier than here", "fires upwind (log 1+score)"],
               "profile": [round(v, 4) for v in Pa], "w": Wa}
        with open(a.export, "w") as fh:
            json.dump(out, fh, separators=(",", ":"))
            fh.write("\n")
        print(f"Wrote {a.export}")


if __name__ == "__main__":
    main()
