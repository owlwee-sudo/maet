#!/usr/bin/env python3
"""Try ways to make maet's dust forecast more accurate, without fooling ourselves.

Like a practice exam and a final exam:
  - train on earlier days, compare the ideas on 6 "practice" days (validation) and pick the best,
  - then check the chosen version ONCE on the last 9 "final exam" days (test), against the app's current model.
Choosing on the final-exam days would let us overfit them, so we don't.

Ideas tried (each alone, then the useful ones together):
  - training window: 15 days, 21 days (current), or every day Air4Thai still has (from about 1 Oct)
  - ridge: how strongly the weights are pulled toward zero (less = fit harder, more = play safer)
  - each station's own daily pattern instead of the city average
  - more upwind detail: near (25-60 km) and far (60-150 km) stations, changes over 1, 3 and 6 hours
  - night and day behaving differently (every input gets a night copy)
  - blending the model with the usual daily pattern

    python3 tools/improve_model.py --days 69
    python3 tools/improve_model.py --days 69 --export tools/trend_model.json   # save the winner for the app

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
import spike_test as sp      # noqa: E402

H = bt.H
TARGETS = [s[0] for s in bt.STATIONS]


def station_profiles(obs, until):
    """Each station's own typical log PM2.5 by hour of day (minus its mean)."""
    out = {}
    for sid in TARGETS:
        by = {}
        for t, v in obs.get(sid, {}).items():
            if t < until and v >= bt.MIN_PM:
                by.setdefault(bt.bkk_hour(t), []).append(math.log(v))
        if len(by) == 24:
            mean = st.mean(st.mean(v) for v in by.values())
            out[sid] = [st.mean(by[h]) - mean for h in range(24)]
    return out


def upwind_more(t0, v0, wd, ws, others, obs):
    """Near/far upwind signals and changes over 1, 3 and 6 hours."""
    if wd is None or ws is None or ws < 3:
        return [0.0] * 6
    acc = {k: [0.0, 0.0] for k in ("n3", "f3", "ne", "fe", "c1", "c6")}
    for sid, pos, d, b in others:
        a = math.cos(math.radians(b - wd))
        if a < 0.5:
            continue
        o = obs.get(sid, {})
        vn = o.get(t0)
        if vn is None or vn < bt.MIN_PM:
            continue
        w = a * a * math.exp(-d / 60)
        band = "n" if d < 60 else "f"
        acc[band + "e"][0] += w * math.log(vn / v0); acc[band + "e"][1] += w
        for lag, key in ((3, band + "3"), (1, "c1"), (6, "c6")):
            vp = o.get(t0 - lag * H)
            if vp is not None and vp >= bt.MIN_PM:
                acc[key][0] += w * math.log(vn / vp); acc[key][1] += w
    f = min(ws / 10, 1)
    val = lambda k: acc[k][0] / acc[k][1] if acc[k][1] else 0.0
    return [val("n3"), val("f3"), val("ne") * f, val("fe") * f, val("c1"), val("c6")]


class Data:
    def __init__(self, days):
        near = sp.nearby_stations()
        print(f"Loading {days} days of hourly PM2.5 for {len(near)} stations within 170 km of Bangkok ...")
        self.obs = bt.load_stations(days, near + [s for s in bt.STATIONS if s[0] not in {n[0] for n in near}])
        self.pos = {s[0]: (s[1], s[2]) for s in near + bt.STATIONS}
        self.models = {sid: sp.load_wx(lat, lon, days) for sid, lat, lon, _ in bt.STATIONS}
        self.others = {}
        for sid, lat, lon, _ in bt.STATIONS:
            here = (lat, lon)
            self.others[sid] = [(j, self.pos[j], sp.km(here, self.pos[j]), sp.bearing(here, self.pos[j]))
                                for j in self.obs if j in self.pos and 25 <= sp.km(here, self.pos[j]) <= 150]
        ts = sorted({t for s in TARGETS for t in self.obs.get(s, {})})
        self.first, self.last = ts[0], ts[-1]


def rows(D, cfg, L, lo, hi, P, PS):
    """Feature rows for the 9 Bangkok PCD stations, t0 in [lo, hi - L]."""
    X, y, meta = [], [], []
    for sid in TARGETS:
        o, m = D.obs.get(sid, {}), D.models[sid]
        for t0, v0 in o.items():
            v1 = o.get(t0 + L)
            if v1 is None or v1 < 1 or v0 < bt.MIN_PM or t0 < lo or t0 + L > hi:
                continue
            x = bt.features(t0, v0, o, m, L, P)
            hod = bt.bkk_hour(t0)
            if cfg.get("station_profile") and sid in PS:
                x[1] = bt.prof_at(PS[sid], hod + L / H) - bt.prof_at(PS[sid], hod)
            wd, ws = m["wd"].get(t0), m["ws"].get(t0)
            if cfg.get("upwind") == "more":
                x += upwind_more(t0, v0, wd, ws, D.others[sid], D.obs)
            elif cfg.get("upwind", "basic") == "basic":
                x += list(sp.upwind(t0, None, v0, wd, ws, D.others[sid], D.obs))
            if cfg.get("night"):
                night = 1.0 if hod >= 18 or hod < 6 else 0.0
                x += [xi * night for xi in x]
            X.append(x); y.append(math.log(v1 / v0)); meta.append((v0, v1, x[1]))
    return X, y, meta


def evaluate(D, cfg, train_lo, train_hi, test_lo, test_hi, horizons=(1, 3, 6)):
    P = bt.profile({s: D.obs.get(s, {}) for s in TARGETS}, train_hi)
    PS = station_profiles(D.obs, train_hi)
    out = {}
    for L in horizons:
        Xtr, ytr, _ = rows(D, cfg, L * H, train_lo, train_hi, P, PS)
        w = bt.fit(Xtr, ytr, ridge=cfg.get("ridge", 1.0))
        Xte, _, meta = rows(D, cfg, L * H, test_lo, test_hi, P, PS)
        a = cfg.get("blend", 0.0)
        res = []
        for x, (v0, v1, daily) in zip(Xte, meta):
            lg = (1 - a) * sum(p * q for p, q in zip(w, x)) + a * daily
            res.append((v0, v1, bt.clamp(math.exp(lg), 0.5, 2)))
        out[L] = res
    return out


def summary(res):
    mae = {L: st.mean(abs(v0 * p - v1) for v0, v1, p in r) for L, r in res.items()}
    r3 = res.get(3, [])
    cross = [x for x in r3 if x[0] <= 37.5 < x[1]]
    caught = st.mean(x[0] * x[2] > 37.5 for x in cross) if cross else float("nan")
    said = [x for x in r3 if x[0] * x[2] > 37.5]
    fa = st.mean(x[1] <= 37.5 for x in said) if said else float("nan")
    within = st.mean(abs(v0 * p - v1) <= 5 for v0, v1, p in r3) if r3 else float("nan")
    moved = [x for x in r3 if abs(x[1] / x[0] - 1) >= 0.10]
    direction = st.mean((p > 1) == (v1 > v0) for v0, v1, p in moved) if moved else float("nan")
    return {"mae": mae, "caught": caught, "fa": fa, "within": within, "dir": direction}


def show(name, s):
    m = s["mae"]
    print(f"{name:34s} {m.get(1, float('nan')):6.2f} {m.get(3, float('nan')):6.2f} {m.get(6, float('nan')):6.2f}   "
          f"new rises caught {bt.pct(s['caught']):>4s}  false {bt.pct(s['fa']):>4s}")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--days", type=int, default=69)
    ap.add_argument("--test-days", type=int, default=9)
    ap.add_argument("--val-days", type=int, default=6)
    ap.add_argument("--export", metavar="FILE")
    a = ap.parse_args()
    D = Data(a.days)
    day = 86400
    test_lo = (D.last - a.test_days * day) // H * H
    val_lo = test_lo - a.val_days * day
    fmt = lambda t: time.strftime("%d %b", time.gmtime(t + 7 * H))
    print(f"Data {fmt(D.first)}–{fmt(D.last)} · practice days {fmt(val_lo)}–{fmt(test_lo)} · final-exam days {fmt(test_lo)}–{fmt(D.last)}\n")

    current = {"upwind": "basic", "ridge": 1.0, "window": 21}
    ideas = [
        ("current app model", {}),
        ("train on 15 days", {"window": 15}),
        ("train on every day since Oct", {"window": 999}),
        ("ridge 0.1 (fit harder)", {"ridge": 0.1}),
        ("ridge 10 (play safer)", {"ridge": 10.0}),
        ("ridge 50", {"ridge": 50.0}),
        ("each station's own daily pattern", {"station_profile": True}),
        ("more upwind detail", {"upwind": "more"}),
        ("night and day separately", {"night": True}),
        ("blend 20% daily pattern", {"blend": 0.2}),
        ("blend 40% daily pattern", {"blend": 0.4}),
    ]
    print("PRACTICE EXAM (choose here)        error 1h   3h     6h")
    base = None
    better = {}
    for name, change in ideas:
        cfg = dict(current, **change)
        lo = max(D.first, val_lo - cfg["window"] * day)
        s = summary(evaluate(D, cfg, lo, val_lo, val_lo, test_lo))
        show(name, s)
        score = st.mean(s["mae"].values())
        if base is None:
            base = score
        elif score < base * 0.99:                    # helps by at least 1% on average
            better[name] = (change, score)

    # Combine the ideas that helped, best first, keeping each only if it still helps together.
    combo = dict(current)
    best = base
    for name, (change, _) in sorted(better.items(), key=lambda kv: kv[1][1]):
        trial = dict(combo, **change)
        lo = max(D.first, val_lo - trial["window"] * day)
        s = summary(evaluate(D, trial, lo, val_lo, val_lo, test_lo))
        score = st.mean(s["mae"].values())
        kept = score < best * 0.995
        print(f"  together with '{name}': {score:.3f} vs {best:.3f} -> {'keep' if kept else 'drop'}")
        if kept:
            combo, best = trial, score
    print(f"\nChosen on practice days: {json.dumps({k: v for k, v in combo.items()})}")

    # FINAL EXAM: train on everything before the test days, check once.
    print("\nFINAL EXAM (9 days never used for choosing)   error 1h   3h     6h")
    final = {}
    for name, cfg in (("current app model", current), ("improved model", combo)):
        lo = max(D.first, test_lo - (cfg["window"] + 0) * day) if cfg["window"] < 999 else D.first
        s = summary(evaluate(D, cfg, lo, test_lo, test_lo, D.last + H))
        final[name] = s
        show(name, s)
        print(f"{'':34s} within ±5: {bt.pct(s['within'])}, right direction: {bt.pct(s['dir'])}")

    if a.export:
        cfg = combo
        lo = D.first if cfg["window"] >= 999 else max(D.first, D.last - cfg["window"] * day)
        P = bt.profile({s: D.obs.get(s, {}) for s in TARGETS}, D.last + H)
        PS = station_profiles(D.obs, D.last + H)
        W = {}
        for L in bt.HORIZONS:
            X, y, _ = rows(D, cfg, L * H, lo, D.last + H, P, PS)
            W[str(L)] = [round(v, 4) for v in bt.fit(X, y, ridge=cfg.get("ridge", 1.0))]
        s = final["improved model"]
        out = {"made": time.strftime("%Y-%m-%d", time.gmtime(time.time() + 7 * H)), "cfg": cfg,
               "from": fmt(lo), "to": fmt(D.last), "acc": {"mae3": round(s["mae"][3], 2), "within5": round(s["within"], 2),
                                                          "dir": round(s["dir"], 2)},
               "profile": [round(v, 4) for v in P], "stationProfiles": {k: [round(v, 4) for v in p] for k, p in PS.items()},
               "stations": {sid: [lat, lon] for sid, lat, lon, _ in bt.STATIONS}, "w": W}
        with open(a.export, "w") as f:
            json.dump(out, f, separators=(",", ":"))
            f.write("\n")
        print(f"\nWrote {a.export}")


if __name__ == "__main__":
    main()
