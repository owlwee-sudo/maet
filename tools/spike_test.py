#!/usr/bin/env python3
"""Can extra inputs help maet's forecast catch dust spikes? Tested on days the model never saw.

Starts from the app's learned model (tools/backtest_trend.py) and adds, one group at a time:
  - upwind stations: Air4Thai stations 25-150 km away in the direction the wind comes from.
    If their dust is rising, or higher than here, smoke (for example from crop burning) may be on the way.
  - weekday: Saturday/Sunday flag (less traffic).
  - rain: rain forecast between now and the target hour (rain washes dust out).
Each version is trained on the same first days and scored on the same last days, at the 9 PCD stations in Bangkok.

    python3 tools/spike_test.py              # last 30 days, test on the last 9
    python3 tools/spike_test.py --days 60

Standard library only.
"""
import argparse
import json
import math
import os
import statistics as st
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import backtest_trend as bt  # noqa: E402

H = bt.H
BKK = (13.7466, 100.5480)
_wx = {}


def km(a, b):
    x = (b[1] - a[1]) * math.cos(math.radians((a[0] + b[0]) / 2)) * 111.32
    return math.hypot(x, (b[0] - a[0]) * 110.57)


def bearing(a, b):  # degrees from a to b, 0 = north
    y = (b[1] - a[1]) * math.cos(math.radians((a[0] + b[0]) / 2))
    return (math.degrees(math.atan2(y, b[0] - a[0])) + 360) % 360


def load_wx(lat, lon, days):  # weather + CAMS, shared per ~10 km cell, with wind direction and rain
    key = (round(lat, 1), round(lon, 1))
    if key not in _wx:
        q = f"latitude={key[0]}&longitude={key[1]}&timeformat=unixtime&past_days={min(days + 1, 92)}&forecast_days=1"
        met = json.loads(bt.fetch(f"{bt.OM}?{q}&hourly=boundary_layer_height,wind_speed_10m,wind_direction_10m,surface_pressure,precipitation"))["hourly"]
        aq = json.loads(bt.fetch(f"{bt.OMAQ}?{q}&hourly=pm2_5"))["hourly"]
        col = lambda h, k: {t: v for t, v in zip(h["time"], h[k]) if v is not None}
        _wx[key] = {"blh": col(met, "boundary_layer_height"), "ws": col(met, "wind_speed_10m"), "wd": col(met, "wind_direction_10m"),
                    "p": col(met, "surface_pressure"), "rain": col(met, "precipitation"), "cams": col(aq, "pm2_5")}
    return _wx[key]


def nearby_stations():
    out = []
    for s in json.loads(bt.fetch(bt.A4T_LIST)).get("stations", []):
        try:
            p = (float(s["lat"]), float(s["long"]))
        except (TypeError, ValueError, KeyError):
            continue
        if km(BKK, p) <= 170:
            out.append((s["stationID"], p[0], p[1], s.get("nameEN", "")))
    return out


def upwind(t0, here, v0, wd, ws, others, obs):
    """Weighted upwind signals: dust change over the last 3 h, and how much dirtier the upwind air is than here."""
    if wd is None or ws is None or ws < 3:
        return 0.0, 0.0
    sw = sc = se = 0.0
    for sid, pos, d, b in others:
        a = math.cos(math.radians(b - wd))
        if a < 0.5:                      # more than 60° off the wind
            continue
        o = obs.get(sid, {})
        vn, vp = o.get(t0), o.get(t0 - 3 * H)
        if vn is None or vn < bt.MIN_PM:
            continue
        w = a * a * math.exp(-d / 60)
        sw += w
        se += w * math.log(vn / v0)
        if vp is not None and vp >= bt.MIN_PM:
            sc += w * math.log(vn / vp)
    if not sw:
        return 0.0, 0.0
    return sc / sw, (se / sw) * min(ws / 10, 1)


def extra(t0, L, sid, pos, v0, m, others, obs, groups):
    x = []
    if "upwind" in groups:
        x += list(upwind(t0, pos, v0, m["wd"].get(t0), m["ws"].get(t0), others[sid], obs))
    if "weekday" in groups:
        x.append(1.0 if time.gmtime(t0 + 7 * H).tm_wday >= 5 else 0.0)
    if "rain" in groups:
        x.append(math.log1p(sum(m["rain"].get(t0 + k * H, 0) or 0 for k in range(1, int(L / H) + 1))))
    return x


def build(obs, models, pos, others, P, L, lo, hi, groups):
    X, y, meta = [], [], []
    for sid, *_ in bt.STATIONS:
        o, m = obs.get(sid, {}), models[sid]
        for t0, v0 in o.items():
            v1 = o.get(t0 + L)
            if v1 is None or v1 < 1 or v0 < bt.MIN_PM or t0 < lo or t0 + L > hi:
                continue
            X.append(bt.features(t0, v0, o, m, L, P) + extra(t0, L, sid, pos[sid], v0, m, others, obs, groups))
            y.append(math.log(v1 / v0))
            meta.append((v0, v1))
    return X, y, meta


def scores(rows):
    """rows: (v0, v1, predicted ratio). Average error, and spike catching at the 37.5 warning level."""
    mae = st.mean(abs(v0 * p - v1) for v0, v1, p in rows)
    cross = [(v0, v1, p) for v0, v1, p in rows if v0 <= 37.5]
    real = [r for r in cross if r[1] > 37.5]
    said = [r for r in cross if r[0] * r[2] > 37.5]
    caught = sum(r[0] * r[2] > 37.5 for r in real) / len(real) if real else float("nan")
    false = sum(r[1] <= 37.5 for r in said) / len(said) if said else float("nan")
    big = [r for r in rows if r[1] / r[0] >= 1.2]
    bigc = sum(r[2] > 1.03 for r in big) / len(big) if big else float("nan")
    return mae, caught, false, len(said), bigc, len(real), len(big)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--days", type=int, default=30)
    ap.add_argument("--test-days", type=int, default=9)
    ap.add_argument("--export", metavar="FILE", help="also save the upwind model (trained on all days) for the app")
    a = ap.parse_args()

    near = nearby_stations()
    print(f"Loading {a.days} days of hourly PM2.5 for {len(near)} stations within 170 km of Bangkok ...")
    obs = bt.load_stations(a.days, near + [s for s in bt.STATIONS if s[0] not in {n[0] for n in near}])
    pos = {s[0]: (s[1], s[2]) for s in near + bt.STATIONS}
    models = {sid: load_wx(lat, lon, a.days) for sid, lat, lon, _ in bt.STATIONS}
    others = {}
    for sid, lat, lon, _ in bt.STATIONS:
        here = (lat, lon)
        others[sid] = [(j, pos[j], km(here, pos[j]), bearing(here, pos[j])) for j in obs if j in pos and 25 <= km(here, pos[j]) <= 150]
    print("upwind candidates per Bangkok station:", round(st.mean(len(v) for v in others.values())))

    ts = sorted({t for s in bt.STATIONS for t in obs.get(s[0], {})})
    first, last = ts[0], ts[-1]
    cut = (last - a.test_days * 86400) // H * H
    P = bt.profile({s[0]: obs.get(s[0], {}) for s in bt.STATIONS}, cut)
    fmt = lambda t: time.strftime("%d %b", time.gmtime(t + 7 * H))
    print(f"Train {fmt(first)}–{fmt(cut)}, test {fmt(cut)}–{fmt(last)} (days the model never saw), 9 PCD stations in Bangkok\n")

    versions = [("app model now", []), ("+ upwind stations", ["upwind"]), ("+ weekday", ["weekday"]), ("+ rain", ["rain"]),
                ("+ all three", ["upwind", "weekday", "rain"])]
    print(f"{'':22s} {'error 1h':>8s} {'error 3h':>8s} {'error 6h':>8s} | 3 h ahead: {'new rises >37.5 caught':>22s} {'false':>6s} {'big rises seen':>15s}")
    for name, groups in versions:
        errs, spike = {}, None
        for L in (1, 3, 6):
            Xtr, ytr, _ = build(obs, models, pos, others, P, L * H, first, cut, groups)
            w = bt.fit(Xtr, ytr)
            Xte, _, meta = build(obs, models, pos, others, P, L * H, cut, last + H, groups)
            rows = [(v0, v1, bt.predict(w, x)) for x, (v0, v1) in zip(Xte, meta)]
            errs[L] = scores(rows)[0]
            if L == 3:
                spike = scores(rows)
        mae, caught, false, nsaid, bigc, nreal, nbig = spike
        print(f"{name:22s} {errs[1]:8.2f} {errs[3]:8.2f} {errs[6]:8.2f} | {bt.pct(caught):>12s} of {nreal:<4d}      "
              f"{bt.pct(false) if nsaid else '—':>6s} {bt.pct(bigc):>8s} of {nbig}")
    print("\nnew rises: below 37.5 now, above it 3 h later. false: share of predicted new rises that did not happen.")
    print("big rises seen: PM2.5 rose 20%+ in 3 h and the model predicted a rise.")
    if a.export:
        export_upwind(obs, models, pos, others, P, first, cut, last, a.export)


def export_upwind(obs, models, pos, others, P, first, cut, last, path):
    """Full accuracy of the upwind model on the test days (for the app's 'How sure' line), then train on all days and save."""
    g = ["upwind"]
    W = {L: bt.fit(*build(obs, models, pos, others, P, L * H, first, cut, g)[:2]) for L in bt.HORIZONS}
    Xte, _, meta = build(obs, models, pos, others, P, 3 * H, cut, last + H, g)
    rows = [(v0, v1, bt.predict(W[3], x)) for x, (v0, v1) in zip(Xte, meta)]
    within = st.mean(abs(v0 * p - v1) <= 5 for v0, v1, p in rows)
    moved = [r for r in rows if abs(r[1] / r[0] - 1) >= 0.10]
    right_dir = st.mean((p > 1) == (v1 > v0) for v0, v1, p in moved)
    colour = st.mean(bt.band(v0 * p) == bt.band(v1) for v0, v1, p in rows)
    said = [r for r in rows if r[0] * r[2] > 37.5]
    real = [r for r in rows if r[1] > 37.5]
    fa = st.mean(r[1] <= 37.5 for r in said) if said else float("nan")
    miss = st.mean(r[0] * r[2] <= 37.5 for r in real) if real else float("nan")
    # 'Leave later' tips: best of now and the next 5 hours.
    tips = helped = 0
    saves = []
    for sid, *_ in bt.STATIONS:
        o, m = obs.get(sid, {}), models[sid]
        for t0, v0 in o.items():
            if t0 < cut or v0 < bt.MIN_PM:
                continue
            opts = [(0, 1.0)]
            for k in range(1, 6):
                x = bt.features(t0, v0, o, m, k * H, P) + extra(t0, k * H, sid, pos[sid], v0, m, others, obs, g)
                opts.append((k, bt.predict(W[k], x)))
            k, p = min(opts, key=lambda z: z[1])
            if k == 0 or 1 - p < 0.05 or o.get(t0 + k * H) is None:
                continue
            tips += 1
            sv = 1 - o[t0 + k * H] / v0
            saves.append(sv); helped += sv > 0
    print(f"\nUpwind model, 3 h ahead on test days: within 5 µg/m³ {bt.pct(within)}, right direction {bt.pct(right_dir)}, "
          f"right colour {bt.pct(colour)}, above-37.5 false alarms {bt.pct(fa)}, misses {bt.pct(miss)}; "
          f"leave-later tips {tips}, waiting helped {bt.pct(helped / tips) if tips else '—'}, real saving {st.median(saves):+.0%}")
    print("Upwind weights (3 h): upwind change in last 3 h %+.3f, upwind dirtier than here %+.3f" % tuple(W[3][-2:]))

    Pa = bt.profile({s[0]: obs.get(s[0], {}) for s in bt.STATIONS}, last + H)
    Wa = {L: bt.fit(*build(obs, models, pos, others, Pa, L * H, first, last + H, g)[:2]) for L in bt.HORIZONS}
    fmt = lambda t: time.strftime("%d %b", time.gmtime(t + 7 * H))
    out = {"made": time.strftime("%Y-%m-%d", time.gmtime(time.time() + 7 * H)), "from": fmt(first), "to": fmt(last),
           "features": ["start"] + bt.FEATURES + ["upwind change (3 h)", "upwind dirtier than here"],
           "acc": {"within5": round(within, 2), "dir": round(right_dir, 2), "colour": round(colour, 2),
                   "falseAlarm375": round(fa, 2), "miss375": round(miss, 2), "waitHelps": round(helped / tips, 2) if tips else None},
           "profile": [round(x, 4) for x in Pa], "w": {str(L): [round(x, 4) for x in Wa[L]] for L in bt.HORIZONS}}
    with open(path, "w") as f:
        json.dump(out, f, separators=(",", ":"))
        f.write("\n")
    print(f"Wrote {path} (trained on all {fmt(first)}–{fmt(last)}). Paste profile and w into TREND_ML in index.html.")


if __name__ == "__main__":
    main()
