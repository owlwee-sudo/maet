#!/usr/bin/env python3
"""Make rail-bkk.json, the train lines the map draws.

Station places and line colours come from the database migration (OpenStreetMap data).
The order of stations along each line is written here. English names come from the
public `places` table. The track of each line comes from its route in OpenStreetMap
(Overpass API): the route's ways, in order, joined end to end.

    python3 tools/rail_snapshot.py

To use a saved Overpass answer instead of downloading it again (the public server is often busy):

    python3 tools/rail_snapshot.py saved-overpass.json

If Python says CERTIFICATE_VERIFY_FAILED on macOS:

    SSL_CERT_FILE=/etc/ssl/cert.pem python3 tools/rail_snapshot.py
"""
import json
import math
import pathlib
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
SQL = ROOT / 'supabase/migrations/20261209153652_places_tables.sql'
SB_URL = 'https://etjrrshffpkjsxppbhpj.supabase.co'
SB_KEY = 'sb_publishable_aUZZESVRasOTkjpwGG02kw_vdnf-E2Q'  # publishable: safe to share

# Not in transit_stations; places taken from the `places` table (OpenStreetMap).
EXTRA = {'BTS-SIL': {'ราชดำริ': (13.73947, 100.53945), 'ศาลาแดง': (13.72857, 100.53434), 'ช่องนนทรี': (13.72380, 100.52933)}}
# In the table but not built yet, so not drawn.
NOT_OPEN = {('BTS-SUK', 'เสนาร่วม')}

OVERPASS = 'https://overpass-api.de/api/interpreter'
# One direction of each line's route in OpenStreetMap (relation ids). The track is taken from these routes.
ROUTES = {
    'BTS-SUK': [444651],                # BTS Sukhumvit Line (Khu Khot → Kheha)
    'BTS-SIL': [2067854],               # BTS Silom Line (National Stadium → Bang Wa)
    'BTS-GOLD': [11681439],             # Gold Line (Krung Thon Buri → Khlong San)
    'MRT-BLUE': [444659],               # MRT Blue Line (Tha Phra → Lak Song)
    'MRT-PURPLE': [6988563],            # MRT Purple Line (Khlong Bang Phai → Tao Poon)
    'MRT-YELLOW': [15806897],           # MRT Yellow Line (Lat Phrao → Samrong)
    'MRT-PINK': [16740886, 19149752],   # MRT Pink Line (Nonthaburi Civic Center → Min Buri), and its branch to the lake
    'ARL': [2148241],                   # Airport Rail Link
    'SRT-DRED': [13058384],             # SRT Dark Red Line (Bang Sue → Rangsit)
    'SRT-LRED': [13178788],             # SRT Light Red Line (Bang Sue → Taling Chan)
}
STATION_MAX_M = 250  # every station must be this close to its line's track, or the route id is wrong

# Stations in travel order, separated by "|". A line with a branch has more than one part.
ORDER = {
    'BTS-SUK': ['คูคต|แยก คปอ.|พิพิธภัณฑ์กองทัพอากาศ|โรงพยาบาลภูมิพลอดุลยเดช|สะพานใหม่|สายหยุด|พหลโยธิน 59|วัดพระศรีมหาธาตุ|กรมทหารราบที่ 11|บางบัว|กรมป่าไม้|มหาวิทยาลัยเกษตรศาสตร์|เสนานิคม|รัชโยธิน|พหลโยธิน 24|ห้าแยกลาดพร้าว|หมอชิต|สะพานควาย|อารีย์|สนามเป้า|อนุสาวรีย์ชัยสมรภูมิ|พญาไท|ราชเทวี|สยาม|ชิดลม|เพลินจิต|นานา|อโศก|พร้อมพงษ์|ทองหล่อ|เอกมัย|พระโขนง|อ่อนนุช|บางจาก|ปุณณวิถี|อุดมสุข|บางนา|แบริ่ง|สำโรง|ปู่เจ้า|ช้างเอราวัณ|โรงเรียนนายเรือ|ปากน้ำ|ศรีนครินทร์|แพรกษา|สายลวด|เคหะฯ'],
    'BTS-SIL': ['สนามกีฬาแห่งชาติ|สยาม|ราชดำริ|ศาลาแดง|ช่องนนทรี|เซนต์หลุยส์|สุรศักดิ์|สะพานตากสิน|กรุงธนบุรี|วงเวียนใหญ่|โพธิ์นิมิตร|ตลาดพลู|วุฒากาศ|บางหว้า'],
    'BTS-GOLD': ['กรุงธนบุรี|เจริญนคร|คลองสาน'],
    'MRT-BLUE': ['ท่าพระ|จรัญฯ 13|ไฟฉาย|บางขุนนนท์|บางยี่ขัน|สิรินธร|บางพลัด|บางอ้อ|บางโพ|เตาปูน|บางซื่อ|กำแพงเพชร|สวนจตุจักร|พหลโยธิน|ลาดพร้าว|รัชดาภิเษก|สุทธิสาร|ห้วยขวาง|ศูนย์วัฒนธรรมแห่งประเทศไทย|พระราม 9|เพชรบุรี|สุขุมวิท|ศูนย์การประชุมแห่งชาติสิริกิติ์|คลองเตย|ลุมพินี|สีลม|สามย่าน|หัวลำโพง|วัดมังกร|สามยอด|สนามไชย|อิสรภาพ|ท่าพระ|บางไผ่|บางหว้า|เพชรเกษม 48|ภาษีเจริญ|บางแค|หลักสอง'],
    'MRT-PURPLE': ['คลองบางไผ่|ตลาดบางใหญ่|สามแยกบางใหญ่|บางพลู|บางรักใหญ่|บางรักน้อยท่าอิฐ|ไทรม้า|สะพานพระนั่งเกล้า|แยกนนทบุรี 1|บางกระสอ|ศูนย์ราชการนนทบุรี|กระทรวงสาธารณสุข|แยกติวานนท์|วงศ์สว่าง|บางซ่อน|เตาปูน'],
    'MRT-YELLOW': ['ลาดพร้าว|ภาวนา|โชคชัย 4|ลาดพร้าว 71|ลาดพร้าว 83|มหาดไทย|ลาดพร้าว 101|บางกะปิ|แยกลำสาลี|ศรีกรีฑา|หัวหมาก|กลันตัน|ศรีนุช|ศรีนครินทร์ 38|สวนหลวง ร.9|ศรีอุดม|ศรีเอี่ยม|ศรีลาซาล|ศรีแบริ่ง|ศรีด่าน|ศรีเทพา|ทิพวัล|สำโรง'],
    'MRT-PINK': ['ศูนย์ราชการนนทบุรี|แคราย|สนามบินน้ำ|สามัคคี|กรมชลประทาน|แยกปากเกร็ด|เลี่ยงเมืองปากเกร็ด|แจ้งวัฒนะ-ปากเกร็ด 28|ศรีรัช|เมืองทองธานี|แจ้งวัฒนะ 14|ศูนย์ราชการเฉลิมพระเกียรติ|โทรคมนาคมแห่งชาติ|หลักสี่|ราชภัฏพระนคร|วัดพระศรีมหาธาตุ|รามอินทรา 3|ลาดปลาเค้า|รามอินทรา กม.4|มัยลาภ|วัชรพล|รามอินทรา กม.6|คู้บอน|รามอินทรา กม.9|วงแหวนรามอินทรา|นพรัตน์|บางชัน|เศรษฐบุตรบำเพ็ญ|ตลาดมีนบุรี|มีนบุรี',
                 'เมืองทองธานี|อิมแพ็ค เมืองทองธานี|ทะเลสาบเมืองทองธานี'],
    'ARL': ['พญาไท|ราชปรารภ|มักกะสัน|รามคำแหง|หัวหมาก|บ้านทับช้าง|ลาดกระบัง|สุวรรณภูมิ'],
    'SRT-DRED': ['กรุงเทพอภิวัฒน์|จตุจักร|วัดเสมียนนารี|บางเขน|ทุ่งสองห้อง|หลักสี่|การเคหะ|ดอนเมือง|หลักหก (ม.รังสิต)|รังสิต'],
    'SRT-LRED': ['กรุงเทพอภิวัฒน์|บางซ่อน|บางบำหรุ|ชุมทางตลิ่งชัน'],
}


def km(a, b):
    return math.hypot((a[0] - b[0]) * 111.2, (a[1] - b[1]) * 111.2 * math.cos(math.radians(a[0])))


def overpass_routes():
    """Route relations with the shape of every way in them, from Overpass (or a saved answer)."""
    if len(sys.argv) > 1:
        return {e['id']: e for e in json.loads(pathlib.Path(sys.argv[1]).read_text())['elements']}
    ids = ','.join(str(i) for ids in ROUTES.values() for i in ids)
    body = urllib.parse.urlencode({'data': f'[out:json][timeout:120];relation(id:{ids});out geom;'}).encode()
    for wait in (0, 10, 20, 40, 80):
        time.sleep(wait)
        try:
            req = urllib.request.Request(OVERPASS, body, headers={'User-Agent': 'maet-rail-snapshot'})
            with urllib.request.urlopen(req, timeout=180) as r:
                return {e['id']: e for e in json.load(r)['elements']}
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as err:
            print(f'Overpass did not answer ({err}), trying again')
    raise SystemExit('Overpass is busy. Try again later.')


def track(rel):
    """The track of one route: its ways in order, joined end to end. A gap starts a new piece."""
    parts, ways = [], 0
    for m in rel['members']:
        if m['type'] != 'way' or m['role'] not in ('', 'forward', 'backward') or 'geometry' not in m:
            continue  # stops and platforms
        pts = [(g['lat'], g['lon']) for g in m['geometry']]
        if parts:
            cur = parts[-1]
            if ways == 1 and min(km(cur[0], pts[0]), km(cur[0], pts[-1])) < 0.02:
                cur.reverse()  # the first way was drawn the other way round
            if km(cur[-1], pts[0]) < 0.02:
                cur.extend(pts[1:]); ways += 1; continue
            if km(cur[-1], pts[-1]) < 0.02:
                cur.extend(pts[-2::-1]); ways += 1; continue
        parts.append(pts); ways = 1
    return [[[round(a, 5), round(b, 5)] for a, b in part] for part in parts]


def km_to_track(p, parts):
    """Shortest distance (km) from a point to a track, on a flat local map."""
    cos = math.cos(math.radians(p[0]))
    xy = lambda q: ((q[1] - p[1]) * 111.2 * cos, (q[0] - p[0]) * 111.2)
    best = math.inf
    for part in parts:
        for a, b in zip(part, part[1:]):
            (ax, ay), (bx, by) = xy(a), xy(b)
            dx, dy = bx - ax, by - ay
            t = max(0, min(1, -(ax * dx + ay * dy) / (dx * dx + dy * dy or 1)))
            best = min(best, math.hypot(ax + t * dx, ay + t * dy))
    return best


def english_names():
    url = (f'{SB_URL}/rest/v1/places?select=name,name_en,lat,lon&kind=eq.station&name_en=not.is.null'
           '&lat=gte.13.5&lat=lte.14.05&lon=gte.100.35&lon=lte.100.8&limit=1000')
    with urllib.request.urlopen(urllib.request.Request(url, headers={'apikey': SB_KEY}), timeout=30) as r:
        return json.load(r)


def main():
    sql = SQL.read_text(encoding='utf-8')
    lines = {m[0]: dict(code=m[0], sys=m[1], th=m[2], en=m[3], colour=m[4])
             for m in re.findall(r"\('([A-Z-]+)', '([A-Z]+)', '([^']+)', '([^']+)', '(#[0-9A-Fa-f]{6})'\)", sql)}
    block = sql.split('insert into public.transit_stations (line, name, lat, lon) values', 1)[1].split(';', 1)[0]
    pos = {(line, name): (float(lat), float(lon))
           for line, name, lat, lon in re.findall(r"\('([A-Z-]+)','([^']+)',([\d.]+),([\d.]+)\)", block)}
    for line, stops in EXTRA.items():
        pos.update({(line, name): p for name, p in stops.items()})

    used = {(code, n) for code, parts in ORDER.items() for part in parts for n in part.split('|')}
    left = set(pos) - used - NOT_OPEN
    assert not left, f'stations in the table but not in ORDER: {left}'
    assert set(ORDER) == set(lines), 'ORDER and transit_lines do not match'

    names = english_names()
    routes = overpass_routes()

    def en(name, p):
        near = [r for r in names if km(p, (r['lat'], r['lon'])) < 0.35]
        near.sort(key=lambda r: (name not in r['name'], km(p, (r['lat'], r['lon']))))
        return near[0]['name_en'] if near and name in near[0]['name'] else ''

    out = []
    for code, parts in ORDER.items():
        rows = []
        for part in parts:
            row = [[round(pos[code, n][0], 5), round(pos[code, n][1], 5), n, en(n, pos[code, n])] for n in part.split('|')]
            for a, b in zip(row, row[1:]):
                assert km(a, b) < 8, f'{code}: {a[2]} -> {b[2]} is {km(a, b):.1f} km, check the order'
            rows.append(row)
        tr = [part for rid in ROUTES[code] for part in track(routes[rid])]
        far = max((km_to_track(s, tr) * 1000, s[2]) for part in rows for s in part)
        assert far[0] < STATION_MAX_M, f'{code}: station {far[1]} is {far[0]:.0f} m from the track, check ROUTES'
        print(f'{code}: {sum(len(p) for p in tr)} track points in {len(tr)} piece(s), farthest station {far[0]:.0f} m ({far[1]})')
        out.append({**lines[code], 'track': tr, 'parts': rows})
    data = {'source': 'OpenStreetMap contributors (station places and route tracks)', 'lines': out}
    (ROOT / 'rail-bkk.json').write_text(json.dumps(data, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    stops = [s for line in out for part in line['parts'] for s in part]
    print(f'{len(out)} lines, {len(stops)} stops, {sum(1 for s in stops if s[3])} with an English name')


if __name__ == '__main__':
    main()
