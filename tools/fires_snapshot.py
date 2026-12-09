#!/usr/bin/env python3
"""Save NASA FIRMS satellite fire spots (VIIRS, last 24 h) near Thailand to fires.json.

The maet app loads fire spots live from the Supabase function `fires`. When that is not
reachable (not deployed yet, offline demo), it falls back to this saved copy.
Fire spots older than 36 h are ignored by the app, so re-run this before a demo:

    python3 tools/fires_snapshot.py

Same output format as supabase/functions/fires/index.ts. Standard library only.
"""
import csv
import io
import json
import shutil
import subprocess
import time
import urllib.error
import urllib.request
from calendar import timegm
from pathlib import Path

BASE = "https://firms.modaps.eosdis.nasa.gov/data/active_fire/"
FILES = [
    "noaa-20-viirs-c2/csv/J1_VIIRS_C2_SouthEast_Asia_24h.csv",
    "noaa-21-viirs-c2/csv/J2_VIIRS_C2_SouthEast_Asia_24h.csv",
    "suomi-npp-viirs-c2/csv/SUOMI_VIIRS_C2_SouthEast_Asia_24h.csv",
]
BOX = {"s": 5, "n": 24, "w": 92, "e": 110}  # Thailand and its neighbours
OUT = Path(__file__).resolve().parent.parent / "fires.json"


def fetch(url):
    try:
        with urllib.request.urlopen(url, timeout=30) as r:
            return r.read().decode("utf-8")
    except urllib.error.URLError as e:
        # python.org Python on Mac often has no certificate bundle: use the system curl instead.
        if "CERTIFICATE_VERIFY_FAILED" not in str(e) or not shutil.which("curl"):
            raise
        return subprocess.run(["curl", "-fsSL", "--max-time", "30", url],
                              check=True, capture_output=True, text=True).stdout


def main():
    fires, ok = [], 0
    for path in FILES:
        try:
            text = fetch(BASE + path)
        except Exception as e:  # one satellite missing is fine
            print(f"skip {path}: {e}")
            continue
        ok += 1
        for row in csv.DictReader(io.StringIO(text)):
            try:
                lat, lon, frp = float(row["latitude"]), float(row["longitude"]), float(row["frp"])
            except (KeyError, ValueError):
                continue
            if not (BOX["s"] <= lat <= BOX["n"] and BOX["w"] <= lon <= BOX["e"]) or frp <= 0:
                continue
            if row.get("confidence") == "low":
                continue
            hhmm = row["acq_time"].zfill(4)
            t = timegm(time.strptime(f'{row["acq_date"]} {hhmm}', "%Y-%m-%d %H%M"))
            fires.append([round(lat, 4), round(lon, 4), round(frp, 1), t])
    if not ok:
        raise SystemExit("no FIRMS file could be loaded")
    data = {"src": "NASA FIRMS VIIRS 375 m, last 24 h", "made": int(time.time()), "f": fires}
    OUT.write_text(json.dumps(data, separators=(",", ":")) + "\n")
    newest = time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime(max(f[3] for f in fires))) if fires else "-"
    print(f"wrote {OUT.name}: {len(fires)} fire spots, newest {newest}")


if __name__ == "__main__":
    main()
