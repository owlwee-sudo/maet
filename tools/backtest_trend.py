#!/usr/bin/env python3
"""Check maet's short-range dust prediction against real Air4Thai readings.

The app predicts (index.html, buildModel):
    PM2.5 later = station PM2.5 now x trend(later)
    trend = average of
        CAMS PM2.5 forecast later / CAMS now                    (Open-Meteo air-quality API)
        1 + 0.5 x (stagnant-air index later - index now)        (wind, mixing height, pressure)
    kept between 0.5 and 2.
    stagnant-air index = 0.45 x low mixing height + 0.35 x calm wind + 0.2 x high / rising pressure

This replays that formula hour by hour over the last N days at the Pollution Control Department
stations in Bangkok and compares it with what really happened, and with two simple guesses:
  - "no change" (PM2.5 in 3 hours = PM2.5 now)
  - "usual daily pattern" (the typical 3-hour change for that hour of the day, from the same data)

Caveat: weather and CAMS values here are Open-Meteo's past values (stitched short-range
forecasts), not the exact forecasts the app saw at that moment. So this is a best case.

    python3 tools/backtest_trend.py              # last 30 days
    python3 tools/backtest_trend.py --days 14
    python3 tools/backtest_trend.py --export tools/trend_model.json   # retrain the app's model
    python3 tools/backtest_trend.py --days 69 --all-bkk               # learn from ~70 Bangkok stations

Air4Thai's history service only keeps about 2-3 months, so longer training needs the data saved
over time (the Supabase collector keeps hourly PM2.5 for a year). Tests always use the 9 PCD stations.

Standard library only.
"""
import argparse
import json
import math
import shutil
import statistics as st
import subprocess
import time
import urllib.error
import urllib.request
from calendar import timegm

A4T = "https://air4thai.com/forweb/getHistoryData.php"
A4T_LIST = "https://air4thai.com/forweb/getAQI_JSON.php"
OM = "https://api.open-meteo.com/v1/forecast"
OMAQ = "https://air-quality-api.open-meteo.com/v1/air-quality"
# Pollution Control Department reference stations in Bangkok: id, lat, lon, name
STATIONS = [
    ("02t", 13.7328, 100.4877, "Bansomdejchaopraya Rajabhat University"),
    ("05t", 13.6662, 100.6057, "Thai Meteorological Department"),
    ("12t", 13.7081, 100.5473, "Nonsi Witthaya School"),
    ("50t", 13.7299, 100.5365, "Chulalongkorn Hospital"),
    ("52t", 13.7276, 100.4866, "Thonburi Power Sub-Station"),
    ("53t", 13.7954, 100.5930, "Chokchai Police Station"),
    ("54t", 13.7625, 100.5502, "National Housing Authority Din Daeng"),
    ("59t", 13.7832, 100.5405, "Government Public Relations Department"),
    ("61t", 13.7696, 100.6146, "Bodindecha Sing Singhaseni School"),
]
H = 3600
STEADY = 0.03     # the app says "about steady" when the predicted change is under 3%
MIN_PM = 5.0      # skip hours with very low PM2.5 (ratios jump around)


def fetch(url):
    try:
        with urllib.request.urlopen(url, timeout=60) as r:
            return r.read().decode("utf-8")
    except urllib.error.URLError as e:
        # python.org Python on Mac often has no certificate bundle: use the system curl instead.
        if "CERTIFICATE_VERIFY_FAILED" not in str(e) or not shutil.which("curl"):
            raise
        return subprocess.run(["curl", "-fsSL", "--max-time", "60", url],
                              check=True, capture_output=True, text=True).stdout


def clamp(v, a, b):
    return min(b, max(a, v))


def bkk_date(offset_days):
    return time.strftime("%Y-%m-%d", time.gmtime(time.time() + 7 * H + offset_days * 86400))


def bangkok_stations():  # every Air4Thai station in central Bangkok (PCD and city sensors)
    out = []
    for s in json.loads(fetch(A4T_LIST)).get("stations", []):
        try:
            lat, lon = float(s["lat"]), float(s["long"])
        except (TypeError, ValueError, KeyError):
            continue
        if 13.6 < lat < 13.95 and 100.4 < lon < 100.75:
            out.append((s["stationID"], lat, lon, s.get("nameEN", "")))
    return out


def load_stations(days, stations):
    out = {}
    for i in range(0, len(stations), 10):
        ids = ",".join(x[0] for x in stations[i:i + 10])
        url = f"{A4T}?stationID={ids}&param=PM25&type=hr&sdate={bkk_date(-days)}&edate={bkk_date(0)}&stime=00&etime=23"
        out.update(parse_history(fetch(url)))
    return out


def parse_history(text):
    out = {}
    for s in json.loads(text).get("stations", []):
        obs = {}
        for r in s.get("data", []):
            try:
                v = float(r["PM25"])
            except (TypeError, ValueError, KeyError):
                continue
            if v < 0:
                continue
            t = timegm(time.strptime(r["DATETIMEDATA"], "%Y-%m-%d %H:%M:%S")) - 7 * H  # Bangkok time -> UTC
            obs[t] = v
        out[s["stationID"]] = obs
    return out


_model_cache = {}


def load_model(lat, lon, days):  # weather and CAMS are coarse grids: share one download per ~10 km cell
    key = (round(lat, 1), round(lon, 1))
    if key not in _model_cache:
        _model_cache[key] = _load_model(*key, days)
    return _model_cache[key]


def _load_model(lat, lon, days):
    q = f"latitude={lat}&longitude={lon}&timeformat=unixtime&past_days={min(days + 1, 92)}&forecast_days=1"
    met = json.loads(fetch(f"{OM}?{q}&hourly=boundary_layer_height,wind_speed_10m,surface_pressure"))["hourly"]
    aq = json.loads(fetch(f"{OMAQ}?{q}&hourly=pm2_5"))["hourly"]
    col = lambda h, k: {t: v for t, v in zip(h["time"], h[k]) if v is not None}
    return {"blh": col(met, "boundary_layer_height"), "ws": col(met, "wind_speed_10m"),
            "p": col(met, "surface_pressure"), "cams": col(aq, "pm2_5")}


def stag(m, t):  # same as stag() in index.html (wind in km/h)
    w, b = m["ws"].get(t), m["blh"].get(t)
    if w is None or b is None:
        return None
    p, p3 = m["p"].get(t), m["p"].get(t - 3 * H)
    sp = 0.5 if p is None else clamp((p - 1006) / 10 + (0 if p3 is None else (p - p3) / 4), 0, 1)
    return 0.45 * clamp((800 - b) / 700, 0, 1) + 0.35 * clamp((8 - w) / 8, 0, 1) + 0.2 * sp


def trend(m, t0, t, use=("cams", "stag")):  # same as trend() in index.html
    parts = []
    c0, c = m["cams"].get(t0), m["cams"].get(t)
    if "cams" in use and c0 and c0 > 0 and c is not None:
        parts.append(c / c0)
    s0, s = stag(m, t0), stag(m, t)
    if "stag" in use and s0 is not None and s is not None:
        parts.append(1 + 0.5 * (s - s0))
    return clamp(sum(parts) / len(parts), 0.5, 2) if parts else None


def cls(ratio):
    return 0 if abs(ratio - 1) < STEADY else (1 if ratio > 1 else -1)


def pct(x):
    return f"{100 * x:.0f}%"


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--days", type=int, default=30)
    ap.add_argument("--hours", type=int, default=3, help="how far ahead to check (default 3, as in the app)")
    ap.add_argument("--export", metavar="FILE", help="also learn from all days and save the model for the app as JSON")
    ap.add_argument("--all-bkk", action="store_true", help="learn from all ~70 Bangkok stations, not only the 9 PCD ones")
    ap.add_argument("--test-days", type=int, default=9, help="last N days are kept for testing (default 9)")
    a = ap.parse_args()
    L = a.hours * H

    train_st = bangkok_stations() if a.all_bkk else STATIONS
    ids = {x[0] for x in train_st}
    train_st += [x for x in STATIONS if x[0] not in ids]
    print(f"Loading {a.days} days of hourly PM2.5 for {len(train_st)} Bangkok stations ...")
    obs = load_stations(a.days, train_st)
    models = {sid: load_model(lat, lon, a.days) for sid, lat, lon, _ in train_st}

    rows = []  # one row per station-hour
    for sid, *_ in STATIONS:
        o, m = obs.get(sid, {}), models[sid]
        for t0, v0 in o.items():
            v1 = o.get(t0 + L)
            if v1 is None or v1 < 1 or v0 < MIN_PM:
                continue
            full, cams, stg = trend(m, t0, t0 + L), trend(m, t0, t0 + L, ("cams",)), trend(m, t0, t0 + L, ("stag",))
            if full is None:
                continue
            hod = time.gmtime(t0 + 7 * H).tm_hour
            rows.append({"sid": sid, "t0": t0, "hod": hod, "v0": v0, "v1": v1, "act": v1 / v0,
                         "full": full, "cams": cams, "stag": stg})
    if not rows:
        raise SystemExit("no usable hours")

    # "Usual daily pattern": median actual ratio for each hour of the day (all days, all stations).
    by_hod = {}
    for r in rows:
        by_hod.setdefault(r["hod"], []).append(r["act"])
    daily = {h: st.median(v) for h, v in by_hod.items()}
    for r in rows:
        r["daily"] = daily[r["hod"]]
        r["none"] = 1.0

    n = len(rows)
    first, last = min(r["t0"] for r in rows), max(r["t0"] for r in rows)
    print(f"\n{n} station-hours, {time.strftime('%d %b', time.gmtime(first + 7 * H))} to "
          f"{time.strftime('%d %b %Y', time.gmtime(last + 7 * H))}, predicting {a.hours} h ahead\n")

    def score(key):
        rs = [r for r in rows if r[key] is not None]
        mae = st.mean(abs(r["v0"] * r[key] - r["v1"]) for r in rs)
        acc = st.mean(cls(r[key]) == cls(r["act"]) for r in rs)
        moved = [r for r in rs if abs(r["act"] - 1) >= 0.10]           # real change of 10% or more
        dir_ok = st.mean((r[key] > 1) == (r["act"] > 1) for r in moved) if moved else float("nan")
        x = [math.log(r[key]) for r in rs]
        y = [math.log(r["act"]) for r in rs]
        corr = st.correlation(x, y) if len(set(x)) > 1 else float("nan")
        return mae, acc, dir_ok, corr, len(rs)

    print(f"{'Prediction':34s} {'error µg/m³':>11s} {'up/steady/down':>15s} {'direction*':>11s} {'correlation':>11s}")
    for key, name in [("full", "maet (CAMS + stagnant air)"), ("cams", "  CAMS part only"), ("stag", "  stagnant-air part only"),
                      ("none", "guess: no change"), ("daily", "guess: usual daily pattern")]:
        mae, acc, dir_ok, corr, k = score(key)
        c = "—" if math.isnan(corr) else f"{corr:.2f}"
        print(f"{name:34s} {mae:11.1f} {pct(acc):>15s} {pct(dir_ok):>11s} {c:>11s}")
    print("* direction: share of hours with a real change of 10% or more where the prediction "
          "pointed the same way (up or down).")

    # What the user sees: "dust up / down" lines and the build-up warning.
    shown = [r for r in rows if cls(r["full"]) != 0]
    if shown:
        right = st.mean((r["full"] > 1) == (r["act"] > 1) for r in shown)
        print(f"\nWhen maet says 'dust up' or 'dust down' ({pct(len(shown) / n)} of hours), the real change "
              f"went the same way {pct(right)} of the time.")
    warn = [r for r in rows if r["full"] - 1 > 0.15]
    if warn:
        rose = st.mean(r["act"] > 1 for r in warn)
        print(f"Build-up warning (predicted rise over 15%): {len(warn)} hours; PM2.5 really rose in {pct(rose)} of them "
              f"(average real change {st.mean(r['act'] - 1 for r in warn):+.0%}).")
    big = [r for r in rows if r["act"] >= 1.2]
    if big:
        caught = st.mean(r["full"] > 1 + STEADY for r in big)
        print(f"Big rises (20% or more in {a.hours} h): {len(big)} hours; maet predicted a rise for {pct(caught)} of them.")

    # "Best time to leave in the next 6 hours" (bestTime in index.html, for a single point).
    tips, helped, real_save, pred_save = 0, 0, [], []
    for sid, *_ in STATIONS:
        o, m = obs.get(sid, {}), models[sid]
        for t0, v0 in o.items():
            if v0 < MIN_PM:
                continue
            opts = [(0, 1.0)] + [(k, trend(m, t0, t0 + k * H)) for k in range(1, 6)]
            opts = [(k, p) for k, p in opts if p is not None]
            k, p = min(opts, key=lambda x: x[1])
            if k == 0 or 1 - p < 0.05 or o.get(t0 + k * H) is None:
                continue
            tips += 1
            s = 1 - o[t0 + k * H] / v0
            real_save.append(s); pred_save.append(1 - p); helped += s > 0
    if tips:
        print(f"\n'Leave later' tips: {tips}. Waiting really meant less dust {pct(helped / tips)} of the time; "
              f"predicted saving {st.mean(pred_save):.0%} on average, real saving {st.median(real_save):+.0%} (median).")

    learned(obs, models, a.export, [x[0] for x in train_st if x[0] in obs], a.test_days)


# ---------------- a small learned model (linear regression), checked on days it never saw ----------------
FEATURES = ["usual change at this hour", "CAMS change", "stagnant-air change", "stagnant air now", "PM2.5 now (log)",
            "change in the last hour", "change in the last 3 hours", "mixing-height change", "wind change"]
HORIZONS = range(1, 7)  # hours ahead; the app blends between them


def bkk_hour(t):
    return time.gmtime(t + 7 * H).tm_hour


def profile(obs, until):
    """Typical log PM2.5 at each hour of the day (Bangkok time), minus each station's mean, averaged over stations."""
    acc = [[] for _ in range(24)]
    for o in obs.values():
        by = {}
        for t, v in o.items():
            if t < until and v >= MIN_PM:
                by.setdefault(bkk_hour(t), []).append(math.log(v))
        if len(by) < 24:
            continue
        mean = st.mean(st.mean(v) for v in by.values())
        for h, v in by.items():
            acc[h].append(st.mean(v) - mean)
    return [st.mean(x) if x else 0.0 for x in acc]


def prof_at(P, h):
    h %= 24
    i = int(h)
    f = h - i
    return P[i] * (1 - f) + P[(i + 1) % 24] * f


def features(t0, v0, o, m, L, P):  # same order and maths as mlLog() in index.html
    T = t0 + L
    c0, c1 = m["cams"].get(t0), m["cams"].get(T)
    s0, s1 = stag(m, t0), stag(m, T)
    b0, b1 = m["blh"].get(t0), m["blh"].get(T)
    w0, w1 = m["ws"].get(t0), m["ws"].get(T)
    p1, p3 = o.get(t0 - H), o.get(t0 - 3 * H)
    hod = bkk_hour(t0)
    return [1.0,
            prof_at(P, hod + L / H) - prof_at(P, hod),
            math.log(c1 / c0) if c0 and c1 and c0 > 0 and c1 > 0 else 0.0,
            (s1 - s0) if s0 is not None and s1 is not None else 0.0,
            s0 if s0 is not None else 0.5,
            math.log(v0) - 3.5,
            math.log(v0 / p1) if p1 and p1 >= MIN_PM else 0.0,
            math.log(v0 / p3) if p3 and p3 >= MIN_PM else 0.0,
            math.log(max(b1, 10) / max(b0, 10)) if b0 and b1 else 0.0,
            (w1 - w0) / 10 if w0 is not None and w1 is not None else 0.0]


def samples(obs, models, L, P, lo, hi, ids):
    X, y, meta = [], [], []
    for sid in ids:
        o, m = obs.get(sid, {}), models[sid]
        for t0, v0 in o.items():
            v1 = o.get(t0 + L)
            if v1 is None or v1 < 1 or v0 < MIN_PM or t0 < lo or t0 + L > hi:  # some city sensors report 0
                continue
            X.append(features(t0, v0, o, m, L, P))
            y.append(math.log(v1 / v0))
            meta.append((sid, t0, v0, v1))
    return X, y, meta


def fit(X, y, ridge=1.0):  # least squares with a little ridge, solved by Gaussian elimination
    k = len(X[0])
    A = [[sum(x[i] * x[j] for x in X) + (ridge if i == j and i > 0 else 0) for j in range(k)] for i in range(k)]
    b = [sum(x[i] * v for x, v in zip(X, y)) for i in range(k)]
    for c in range(k):
        p = max(range(c, k), key=lambda r: abs(A[r][c]))
        A[c], A[p], b[c], b[p] = A[p], A[c], b[p], b[c]
        for r in range(k):
            if r != c and A[c][c]:
                f = A[r][c] / A[c][c]
                A[r] = [a - f * cc for a, cc in zip(A[r], A[c])]
                b[r] -= f * b[c]
    return [b[i] / A[i][i] for i in range(k)]


def predict(w, x):
    return clamp(math.exp(sum(a * b for a, b in zip(w, x))), 0.5, 2)

# ---------------- error rate and false alarms, on test days only ----------------
NAMES = [("learned", "learned model (in the app)"), ("old", "old hand-made formula"),
         ("daily", "guess: usual daily pattern"), ("none", "guess: no change")]
BAND_MAX = [15, 25, 37.5, 75, float("inf")]   # Thai PCD colour bands


def band(v):
    v = round(v, 1)
    return next(i for i, m in enumerate(BAND_MAX) if v <= m)


def error_report(rec):
    print("\n=== Error report: test days only (the model never saw them) ===")
    for L in (1, 3, 6):
        rows = rec.get(L, [])
        if not rows:
            continue
        print(f"\n{L} h ahead, {len(rows)} station-hours")
        print(f"{'':30s} {'avg error':>9s} {'big-miss':>9s} {'9 in 10 under':>14s} {'within 5':>9s} {'off 10+':>8s} {'right colour':>13s}")
        for k, name in NAMES:
            errs = sorted(abs(v0 * p[k] - v1) for v0, v1, p in rows)
            n = len(errs)
            rmse = math.sqrt(sum(x * x for x in errs) / n)
            colour = st.mean(band(v0 * p[k]) == band(v1) for v0, v1, p in rows)
            print(f"{name:30s} {sum(errs) / n:9.1f} {rmse:9.1f} {errs[int(0.9 * n)]:14.1f} "
                  f"{pct(sum(x <= 5 for x in errs) / n):>9s} {pct(sum(x > 10 for x in errs) / n):>8s} {pct(colour):>13s}")
    print("  avg error = mean absolute error; big-miss = RMSE (punishes large misses more)")

    rows = rec.get(3, [])
    if not rows:
        return
    print("\nWarnings 3 h ahead: does PM2.5 go above the warning level?")
    for thr in (37.5, 25):
        print(f"  level {thr} µg/m³:")
        for k, name in NAMES[:3]:
            tp = sum(v0 * p[k] > thr and v1 > thr for v0, v1, p in rows)
            fp = sum(v0 * p[k] > thr and v1 <= thr for v0, v1, p in rows)
            fn = sum(v0 * p[k] <= thr and v1 > thr for v0, v1, p in rows)
            # "crossing": below the level now, predicted above it in 3 h (a new warning)
            ctp = sum(v0 <= thr < v0 * p[k] and v1 > thr for v0, v1, p in rows)
            cfp = sum(v0 <= thr < v0 * p[k] and v1 <= thr for v0, v1, p in rows)
            cfn = sum(v0 <= thr < v1 and v0 * p[k] <= thr for v0, v1, p in rows)
            fa = f"{pct(fp / (tp + fp))}" if tp + fp else "—"
            miss = f"{pct(fn / (tp + fn))}" if tp + fn else "—"
            cfa = f"{pct(cfp / (ctp + cfp))} of {ctp + cfp}" if ctp + cfp else "none made"
            cmiss = f"{pct(cfn / (ctp + cfn))} of {ctp + cfn}" if ctp + cfn else "—"
            print(f"    {name:30s} false alarms {fa:>4s}, misses {miss:>4s} · new warnings: false {cfa}, missed {cmiss}")

    up = [(v0, v1, p["learned"]) for v0, v1, p in rows if p["learned"] > 1.03]
    down = [(v0, v1, p["learned"]) for v0, v1, p in rows if p["learned"] < 0.97]
    if up:
        print(f"\n'Dust up' said {len(up)} times: really went down {pct(st.mean(v1 < v0 for v0, v1, _ in up))}")
    if down:
        print(f"'Dust down' said {len(down)} times: really went up {pct(st.mean(v1 > v0 for v0, v1, _ in down))}")
    edge = st.mean(p["learned"] in (0.5, 2) for _, _, p in rows)
    print(f"Predictions stuck at the safety limits (x0.5 or x2): {pct(edge)}")


def learned(obs, models, export, train_ids, test_days):
    test_ids = [s[0] for s in STATIONS if s[0] in obs]   # always test on the 9 PCD reference stations
    ts = sorted({t for o in obs.values() for t in o})
    first, last = ts[0], ts[-1]
    cut = (last - test_days * 86400) // H * H            # the last test_days days are only for testing
    P = profile(obs, cut)
    fmt = lambda t: time.strftime("%d %b", time.gmtime(t + 7 * H))
    print(f"\nLearned model: trained on {fmt(first)}–{fmt(cut)} at {len(train_ids)} stations, "
          f"tested on {fmt(cut)}–{fmt(last)} at the {len(test_ids)} PCD stations (days it never saw)")
    print("Average error on test days, µg/m³")
    print(f"{'hours ahead':>11s} {'maet now':>9s} {'no change':>10s} {'daily pattern':>14s} {'learned':>8s}")
    W, dirs, rec = {}, {}, {}
    for L in HORIZONS:
        Xtr, ytr, _ = samples(obs, models, L * H, P, first, cut, train_ids)
        if L == 1:
            print(f"(training rows per range: {len(Xtr)})")
        w = W[L] = fit(Xtr, ytr)
        Xte, yte, meta = samples(obs, models, L * H, P, cut, last + H, test_ids)
        e = {"f": [], "n": [], "d": [], "m": []}
        hit = {"d": [], "m": []}
        for x, (sid, t0, v0, v1) in zip(Xte, meta):
            fr = trend(models[sid], t0, t0 + L * H) or 1.0
            dr, mr = clamp(math.exp(x[1]), 0.5, 2), predict(w, x)
            e["f"].append(abs(v0 * fr - v1)); e["n"].append(abs(v0 - v1))
            e["d"].append(abs(v0 * dr - v1)); e["m"].append(abs(v0 * mr - v1))
            rec.setdefault(L, []).append((v0, v1, {"none": 1.0, "daily": dr, "learned": mr, "old": fr}))
            if abs(v1 / v0 - 1) >= 0.10:
                hit["d"].append((dr > 1) == (v1 > v0)); hit["m"].append((mr > 1) == (v1 > v0))
        dirs[L] = (st.mean(hit["d"]), st.mean(hit["m"]))
        print(f"{L:>11d} {st.mean(e['f']):9.1f} {st.mean(e['n']):10.1f} {st.mean(e['d']):14.1f} {st.mean(e['m']):8.1f}")
    print(f"Right direction 3 h ahead (real change 10%+): daily pattern {pct(dirs[3][0])}, learned {pct(dirs[3][1])}")
    error_report(rec)

    # "Leave later" tips from the learned model, on test days.
    tips, helped, real_save, pred_save = 0, 0, [], []
    for sid in test_ids:
        o, m = obs.get(sid, {}), models[sid]
        for t0, v0 in o.items():
            if t0 < cut or v0 < MIN_PM:
                continue
            opts = [(0, 1.0)] + [(k, predict(W[k], features(t0, v0, o, m, k * H, P))) for k in range(1, 6)]
            k, p = min(opts, key=lambda x: x[1])
            if k == 0 or 1 - p < 0.05 or o.get(t0 + k * H) is None:
                continue
            tips += 1
            sv = 1 - o[t0 + k * H] / v0
            real_save.append(sv); pred_save.append(1 - p); helped += sv > 0
    if tips:
        print(f"'Leave later' tips (learned, test days): {tips}. Waiting really meant less dust {pct(helped / tips)} "
              f"of the time; predicted saving {st.mean(pred_save):.0%}, real saving {st.median(real_save):+.0%} (median).")

    print("\nLearned weights, 3 hours ahead (log of the change):")
    for name, v in zip(["start"] + FEATURES, W[3]):
        print(f"  {name:28s} {v:+.3f}")

    if export:  # final model: learn from all days, for the app
        Pa = profile(obs, last + H)
        Wa = {L: fit(*samples(obs, models, L * H, Pa, first, last + H, train_ids)[:2]) for L in HORIZONS}
        out = {"made": time.strftime("%Y-%m-%d", time.gmtime(time.time() + 7 * H)), "from": fmt(first), "to": fmt(last),
               "stations": len(train_ids), "profile": [round(x, 4) for x in Pa],
               "w": {str(L): [round(x, 4) for x in Wa[L]] for L in HORIZONS}}
        with open(export, "w") as f:
            json.dump(out, f, separators=(",", ":"))
            f.write("\n")
        print(f"\nWrote {export} (trained on all {fmt(first)}–{fmt(last)}). Paste it into TREND_ML in index.html.")


if __name__ == "__main__":
    main()
