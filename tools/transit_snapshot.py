#!/usr/bin/env python3
"""Make transit-bkk.json: the bus and boat lines maet uses to plan trips with other vehicles.

Bus routes (BMTA, TSB, smart bus, ...) and boat routes (Chao Phraya Express, Khlong Saen Saep, ...)
come from OpenStreetMap route relations around Bangkok (Overpass API). For each route:

- its track: the route's ways in order, joined end to end, simplified to about 12 m;
- its stops in travel order: the stops listed in the route, or else the bus stops / piers that lie
  within 25 m of the track, in the order the track passes them.

Train lines are in rail-bkk.json (tools/rail_snapshot.py).

    python3 tools/transit_snapshot.py                 # download from Overpass
    python3 tools/transit_snapshot.py --cache <dir>   # keep (and reuse) the Overpass answers in <dir>

If Python says CERTIFICATE_VERIFY_FAILED on macOS:

    SSL_CERT_FILE=/etc/ssl/cert.pem python3 tools/transit_snapshot.py
"""
import argparse
import json
import math
import pathlib
import re
import time
import urllib.error
import urllib.parse
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
BBOX = (13.45, 100.15, 14.15, 101.0)  # south, west, north, east: Bangkok and the provinces around it
OVERPASS = ['https://overpass.kumi.systems/api/interpreter', 'https://overpass-api.de/api/interpreter']
SNAP_M = 25        # a stop this close to a route's track counts as one of its stops (when the route lists none)
SAME_STOP_M = 35   # stops of one route closer than this are one stop
SIMPLIFY_M = 12    # track simplification
MIN_STOPS = 4
SCALE = 1e5        # coordinates are stored as whole numbers of 0.00001 degree


def q_routes():
    s, w, n, e = BBOX
    return (f'[out:json][timeout:300];(relation["route"="bus"]({s},{w},{n},{e});'
            f'relation["route"="ferry"]({s},{w},{n},{e});relation["route"="boat"]({s},{w},{n},{e}););out geom;')


def q_stops():
    s, w, n, e = BBOX
    b = f'({s},{w},{n},{e})'
    return (f'[out:json][timeout:180];(node["highway"="bus_stop"]{b};node["public_transport"="platform"]["bus"="yes"]{b};'
            f'node["public_transport"="stop_position"]["bus"="yes"]{b};node["amenity"="ferry_terminal"]{b};'
            f'node["public_transport"="platform"]["ferry"="yes"]{b};node["public_transport"="stop_position"]["ferry"="yes"]{b};'
            f'node["man_made"="pier"]["name"]{b};relation["route"~"^(bus|ferry|boat)$"]{b};node(r););out body;')


def overpass(query, cache, name):
    path = cache / name if cache else None
    if path and path.exists():
        return json.loads(path.read_text(encoding='utf-8'))['elements']
    body = urllib.parse.urlencode({'data': query}).encode()
    for wait in (0, 10, 30, 60):
        time.sleep(wait)
        for url in OVERPASS:
            try:
                req = urllib.request.Request(url, body, headers={'User-Agent': 'maet-transit-snapshot'})
                with urllib.request.urlopen(req, timeout=320) as r:
                    raw = r.read()
                data = json.loads(raw)
                if 'elements' not in data:
                    raise ValueError(str(data)[:200])
                if path:
                    path.write_bytes(raw)
                return data['elements']
            except (urllib.error.URLError, TimeoutError, ValueError) as err:
                if 'CERTIFICATE_VERIFY_FAILED' in str(err):
                    raise SystemExit('Python cannot check HTTPS certificates. Run it as:\n'
                                     '  SSL_CERT_FILE=/etc/ssl/cert.pem python3 tools/transit_snapshot.py')
                print(f'{url} did not answer ({err}), trying another')
    raise SystemExit('Overpass is busy. Try again later.')


def m_between(a, b):
    x = (b[1] - a[1]) * math.cos(math.radians((a[0] + b[0]) / 2)) * 111320
    y = (b[0] - a[0]) * 111320
    return math.hypot(x, y)


def track(rel):
    """The route's ways in order, joined end to end into one line (gaps are bridged with a straight piece)."""
    out, ways = [], 0
    for m in rel['members']:
        if m['type'] != 'way' or m['role'] not in ('', 'forward', 'backward', 'route') or 'geometry' not in m:
            continue  # stops and platforms
        pts = [(g['lat'], g['lon']) for g in m['geometry']]
        if not out:
            out, ways = pts, 1
            continue
        if ways == 1 and min(m_between(out[0], pts[0]), m_between(out[0], pts[-1])) < 20 < min(m_between(out[-1], pts[0]), m_between(out[-1], pts[-1])):
            out.reverse()  # the first way was drawn the other way round
        if m_between(out[-1], pts[-1]) < m_between(out[-1], pts[0]):
            pts.reverse()
        out.extend(pts[1:] if m_between(out[-1], pts[0]) < 20 else pts)
        ways += 1
    return out


def simplify(pts, tol):
    """Douglas-Peucker on a flat local map, tolerance in metres."""
    if len(pts) < 3:
        return pts
    lat0 = pts[0][0]
    xy = [((p[1]) * math.cos(math.radians(lat0)) * 111320, p[0] * 111320) for p in pts]
    keep = [False] * len(pts)
    keep[0] = keep[-1] = True
    stack = [(0, len(pts) - 1)]
    while stack:
        i, j = stack.pop()
        (ax, ay), (bx, by) = xy[i], xy[j]
        dx, dy = bx - ax, by - ay
        L2 = dx * dx + dy * dy or 1e-9
        best, k = -1, -1
        for m in range(i + 1, j):
            px, py = xy[m]
            t = max(0, min(1, ((px - ax) * dx + (py - ay) * dy) / L2))
            d = math.hypot(px - ax - t * dx, py - ay - t * dy)
            if d > best:
                best, k = d, m
        if best > tol:
            keep[k] = True
            stack += [(i, k), (k, j)]
    return [p for p, k in zip(pts, keep) if k]


def cumulative(pts):
    out = [0.0]
    for a, b in zip(pts, pts[1:]):
        out.append(out[-1] + m_between(a, b))
    return out


def locate(p, pts, cum):
    """(metres from p to the line, metres along the line) for the closest place on the line."""
    best = (math.inf, 0.0)
    c = math.cos(math.radians(p[0]))
    for i, (a, b) in enumerate(zip(pts, pts[1:])):
        ax, ay = (a[1] - p[1]) * c * 111320, (a[0] - p[0]) * 111320
        dx, dy = (b[1] - a[1]) * c * 111320, (b[0] - a[0]) * 111320
        L2 = dx * dx + dy * dy
        t = max(0, min(1, -(ax * dx + ay * dy) / L2)) if L2 else 0
        d = math.hypot(ax + t * dx, ay + t * dy)
        if d < best[0]:
            best = (d, cum[i] + t * (cum[i + 1] - cum[i]))
    return best


class Grid:
    """Stops in ~1 km cells, to find the ones near a track quickly."""
    def __init__(self, stops):
        self.cells = {}
        for s in stops:
            self.cells.setdefault((int(s['lat'] / 0.01), int(s['lon'] / 0.01)), []).append(s)

    def near_line(self, pts):
        seen, out = set(), []
        for p in pts:
            i, j = int(p[0] / 0.01), int(p[1] / 0.01)
            for di in (-1, 0, 1):
                for dj in (-1, 0, 1):
                    for s in self.cells.get((i + di, j + dj), ()):
                        if s['id'] not in seen:
                            seen.add(s['id'])
                            out.append(s)
        return out


def encode(pts):
    """[lat0, lon0, dlat1, dlon1, ...] in whole 0.00001 degrees."""
    out, plat, plon = [], 0, 0
    for lat, lon in pts:
        a, b = round(lat * SCALE), round(lon * SCALE)
        out += [a - plat, b - plon]
        plat, plon = a, b
    return out


def clean_name(tags, mode):
    ref = (tags.get('ref') or '').strip()
    name = (tags.get('name') or tags.get('name:th') or '').strip()
    if re.match(r'^Bus line XY', name):
        name = ''
    if ref and name.startswith(ref):
        name = name[len(ref):].strip(' :-')
    name = re.sub(r'^(Boat|รถโดยสารประจำทาง(ด่วนพิเศษ)?)\s*:?\s*', '', name)
    name = re.sub(r'^\d+[A-Za-z]?\s*(\([^)]*\))?\s*:?\s*', '', name) if mode == 'bus' else name
    return ref, name.replace('=>', '→').strip()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--cache', type=pathlib.Path, help='folder to keep the Overpass answers in')
    a = ap.parse_args()
    if a.cache:
        a.cache.mkdir(parents=True, exist_ok=True)

    rels = overpass(q_routes(), a.cache, 'transit-routes.json')
    nodes = overpass(q_stops(), a.cache, 'transit-stops.json')
    named = {n['id']: n for n in nodes if n.get('type') == 'node'}
    for n in named.values():
        n.setdefault('tags', {})
        n['ferry'] = n['tags'].get('amenity') == 'ferry_terminal' or n['tags'].get('ferry') == 'yes' or n['tags'].get('man_made') == 'pier'
    bus_grid = Grid([n for n in named.values() if not n['ferry'] and n['tags'].get('public_transport') != 'stop_position'])
    pier_grid = Grid([n for n in named.values() if n['ferry']])
    name_grid = Grid([n for n in named.values() if n['tags'].get('name')])

    def stop_name(sid, p, ferry):
        n = named.get(sid)
        if n and n['tags'].get('name'):
            return n['tags']['name']
        best = min(((m_between(p, (s['lat'], s['lon'])), s['tags']['name']) for s in name_grid.near_line([p])
                    if s['ferry'] == ferry), default=(math.inf, ''))
        return best[1] if best[0] < 80 else ''

    stops, stop_ix, lines, skipped = [], {}, [], 0

    def stop_index(sid, p, ferry):
        if sid not in stop_ix:
            stop_ix[sid] = len(stops)
            row = [round(p[0] * SCALE), round(p[1] * SCALE), stop_name(sid, p, ferry)]
            en = (named.get(sid) or {}).get('tags', {}).get('name:en', '')
            if en and en != row[2]:
                row.append(en)
            stops.append(row)
        return stop_ix[sid]

    for rel in sorted(rels, key=lambda r: r['id']):
        tags = rel.get('tags', {})
        mode = 'bus' if tags.get('route') == 'bus' else 'boat'
        line = track(rel)
        if len(line) < 2:
            skipped += 1
            continue
        line = simplify(line, SIMPLIFY_M)
        cum = cumulative(line)
        if cum[-1] < 800:
            skipped += 1
            continue
        listed = []
        for m in rel['members']:
            if m['type'] != 'node' or not (m['role'].startswith(('stop', 'platform')) or (mode == 'boat' and m['role'] == '')):
                continue
            n = m if 'lat' in m else named.get(m['ref'])  # members may come without a position
            if n and 'lat' in n:
                listed.append((m['ref'], (n['lat'], n['lon'])))
        found = []
        for sid, p in listed:
            d, at = locate(p, line, cum)
            if d < 150:
                found.append((at, sid, p))
        if len(found) < MIN_STOPS:  # the route does not list its stops: take the ones beside its track
            grid = pier_grid if mode == 'boat' else bus_grid
            snap = SNAP_M * (4 if mode == 'boat' else 1)
            found = []
            for s in grid.near_line(line[::max(1, len(line) // 400)] + line):
                p = (s['lat'], s['lon'])
                d, at = locate(p, line, cum)
                if d <= snap:
                    found.append((at, s['id'], p))
            found.sort()
        seq = []
        for at, sid, p in found:
            if seq and (m_between(seq[-1][2], p) < SAME_STOP_M or at - seq[-1][0] < SAME_STOP_M):
                continue
            seq.append((at, sid, p))
        if len(seq) < MIN_STOPS:
            skipped += 1
            continue
        ref, name = clean_name(tags, mode)
        en = clean_name({'ref': tags.get('ref', ''), 'name': tags.get('name:en', '')}, mode)[1]
        lines.append({'m': mode, 'ref': ref, 'name': name, 'en': en, 'op': tags.get('operator:en') or tags.get('operator', ''), 'colour': tags.get('colour', ''),
                      'g': encode(line), 's': [[stop_index(sid, p, mode == 'boat'), round(at)] for at, sid, p in seq]})

    # Routes mapped twice (same line, same stops) are kept once.
    seen, uniq = set(), []
    for ln in lines:
        key = (ln['m'], ln['ref'], tuple(s[0] for s in ln['s']))
        if key not in seen:
            seen.add(key)
            uniq.append(ln)
    data = {'source': 'OpenStreetMap contributors (ODbL): bus and boat route relations, bus stops and piers',
            'made': time.strftime('%Y-%m-%d'), 'scale': SCALE, 'stops': stops, 'lines': uniq}
    out = ROOT / 'transit-bkk.json'
    out.write_text(json.dumps(data, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    n_bus = sum(1 for ln in uniq if ln['m'] == 'bus')
    print(f'{n_bus} bus lines, {len(uniq) - n_bus} boat lines, {len(stops)} stops; {skipped} routes skipped (no track or too few stops)')
    print(f'wrote {out.name}: {out.stat().st_size / 1e6:.2f} MB')


if __name__ == '__main__':
    main()
