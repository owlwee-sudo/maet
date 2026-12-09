#!/usr/bin/env python3
"""Build maet's Bangkok dust-season outlook from past years of daily PM2.5.

Source: the free OpenAQ archive on AWS (s3://openaq-data-archive, no key needed), which keeps
Air4Thai's Bangkok stations from 2021. Its PM2.5 values are Air4Thai's rolling 24-hour average
(checked against Air4Thai: within 0.1 µg/m³), saved for about 40% of hours. That is fine for a
season pattern, but not for hour-by-hour changes (see knowledge/risk-model.md, section 4c).

For each week of the year it finds the typical daily PM2.5 (median) at 4 Pollution Control
Department stations, and the share of days at orange or worse (above 37.5 µg/m³).

    python3 tools/season_outlook.py --cache /tmp/openaq --export tools/season_bkk.json

Downloads are cached, so a second run is quick. Uses the system curl for parallel downloads.
Standard library only.
"""
import argparse
import csv
import gzip
import io
import json
import os
import re
import statistics as st
import subprocess
import time
from datetime import date

S3 = "https://openaq-data-archive.s3.amazonaws.com"
# OpenAQ location id -> Air4Thai station (Pollution Control Department, Bangkok)
STATIONS = {225612: "02t", 225653: "53t", 225673: "54t", 225650: "59t"}
ORANGE = 37.5     # Thai PCD: above this the 24-h level is orange ("starting to affect health")
WEEKS = 52


def curl(url):
    return subprocess.run(["curl", "-sS", "-L", "--max-time", "60", url], capture_output=True, check=True).stdout.decode()


def list_keys(loc, year):
    keys, token = [], None
    while True:
        url = f"{S3}/?list-type=2&prefix=records/csv.gz/locationid={loc}/year={year}/&max-keys=1000"
        if token:
            url += "&continuation-token=" + token.replace("+", "%2B").replace("/", "%2F").replace("=", "%3D")
        x = curl(url)
        keys += re.findall(r"<Key>([^<]+\.csv\.gz)</Key>", x)
        m = re.search(r"<NextContinuationToken>([^<]+)</NextContinuationToken>", x)
        if not m:
            return keys
        token = m.group(1)


def download(cache, years):
    todo = []
    for loc in STATIONS:
        for y in years:
            for k in list_keys(loc, y):
                out = os.path.join(cache, str(loc), os.path.basename(k))
                if not os.path.exists(out):
                    todo.append((f"{S3}/{k}", out))
    print(f"{len(todo)} files to download")
    if not todo:
        return
    os.makedirs(cache, exist_ok=True)
    cfg = os.path.join(cache, "curl.cfg")
    with open(cfg, "w") as f:
        for url, out in todo:
            f.write(f'url = "{url}"\noutput = "{out}"\n')
    subprocess.run(["curl", "--parallel", "--parallel-max", "48", "--create-dirs", "--fail", "-sS", "-K", cfg], check=False)


def daily_values(cache):
    """{(station, 'YYYY-MM-DD'): mean of that day's 24-h averages}"""
    acc = {}
    for loc in STATIONS:
        d = os.path.join(cache, str(loc))
        for fn in os.listdir(d) if os.path.isdir(d) else []:
            try:
                with gzip.open(os.path.join(d, fn), "rt", encoding="utf-8") as f:
                    for r in csv.DictReader(f):
                        if r.get("parameter") != "pm25":
                            continue
                        v = float(r["value"])
                        if 0 <= v < 1000:
                            acc.setdefault((loc, r["datetime"][:10]), []).append(v)  # Bangkok date
            except (OSError, ValueError, EOFError):
                continue
    return {k: st.mean(v) for k, v in acc.items() if len(v) >= 2}


def week_of(day):
    return min(WEEKS - 1, (day.timetuple().tm_yday - 1) // 7)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--cache", required=True, help="folder for downloaded OpenAQ files")
    ap.add_argument("--first-year", type=int, default=2021)
    ap.add_argument("--export", metavar="FILE", help="save the weekly outlook as JSON for the app")
    a = ap.parse_args()
    this_year = int(time.strftime("%Y", time.gmtime(time.time() + 7 * 3600)))
    download(a.cache, range(a.first_year, this_year + 1))
    days = daily_values(a.cache)
    if not days:
        raise SystemExit("no data")

    weeks = [[] for _ in range(WEEKS)]
    months = [[] for _ in range(12)]
    for (loc, ds), v in days.items():
        d = date.fromisoformat(ds)
        weeks[week_of(d)].append(v)
        months[d.month - 1].append(v)
    first, last = min(k[1] for k in days), max(k[1] for k in days)
    print(f"{len(days)} station-days at {len(STATIONS)} stations, {first} to {last}\n")
    print("Month  typical PM2.5  orange or worse  days")
    names = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
    for i, v in enumerate(months):
        if v:
            print(f"{names[i]:5s} {st.median(v):10.1f} {100 * sum(x > ORANGE for x in v) / len(v):13.0f}% {len(v):8d}")

    out = {"from": first, "to": last, "stations": sorted(STATIONS.values()),
           "w": [[round(st.median(v), 1), round(sum(x > ORANGE for x in v) / len(v), 2)] if v else [None, None] for v in weeks]}
    if a.export:
        with open(a.export, "w") as f:
            json.dump(out, f, separators=(",", ":"))
            f.write("\n")
        print(f"\nWrote {a.export}. Paste it into SEASON in index.html.")


if __name__ == "__main__":
    main()
