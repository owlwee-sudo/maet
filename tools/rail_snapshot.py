#!/usr/bin/env python3
"""Make rail-bkk.json, the train lines the map draws.

Station places and line colours come from the database migration (OpenStreetMap data).
The order of stations along each line is written here. English names come from the
public `places` table. Lines are drawn from station to station, so they are close to
the real track but not exact.

    python3 tools/rail_snapshot.py

If Python says CERTIFICATE_VERIFY_FAILED on macOS:

    SSL_CERT_FILE=/etc/ssl/cert.pem python3 tools/rail_snapshot.py
"""
import json
import math
import pathlib
import re
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
SQL = ROOT / 'supabase/migrations/20261209153652_places_tables.sql'
SB_URL = 'https://etjrrshffpkjsxppbhpj.supabase.co'
SB_KEY = 'sb_publishable_aUZZESVRasOTkjpwGG02kw_vdnf-E2Q'  # publishable: safe to share

# Not in transit_stations; places taken from the `places` table (OpenStreetMap).
EXTRA = {'BTS-SIL': {'ราชดำริ': (13.73947, 100.53945), 'ศาลาแดง': (13.72857, 100.53434), 'ช่องนนทรี': (13.72380, 100.52933)}}
# In the table but not built yet, so not drawn.
NOT_OPEN = {('BTS-SUK', 'เสนาร่วม')}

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
        out.append({**lines[code], 'parts': rows})
    data = {'source': 'OpenStreetMap contributors (station places); lines drawn station to station', 'lines': out}
    (ROOT / 'rail-bkk.json').write_text(json.dumps(data, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    stops = [s for line in out for part in line['parts'] for s in part]
    print(f'{len(out)} lines, {len(stops)} stops, {sum(1 for s in stops if s[3])} with an English name')


if __name__ == '__main__':
    main()
