-- maet places search, moved from the old project on 2026-12-09 (consolidated final state of 19 earlier migrations).
-- Extensions, tables, indexes, rail lines and stations, copy bookkeeping.

create extension if not exists pg_trgm with schema extensions;

create extension if not exists pg_prewarm with schema extensions;

create table public.places (
  id          text primary key,                 -- OSM id (n123 / w123 / r123) or team:<slug>
  name        text not null,                    -- OSM default name (usually Thai)
  name_th     text,
  name_en     text,
  alt_names   text[] not null default '{}',     -- from OSM: alt/old/short/official name, brand; station prefixes
  aliases     text[] not null default '{}',     -- added by the team (nicknames, abbreviations); the loader never overwrites these
  kind        text not null,                    -- station, school, cafe, ... (see places_kind)
  osm_key     text,
  osm_val     text,
  lat         double precision not null,
  lon         double precision not null,
  info        jsonb not null default '{}',      -- opening_hours, phone, website, street, network, religion, cuisine, brand, wikidata
  rank        real not null default 0,          -- how well known, 0..1 (orders results)
  search      text not null default '',         -- '|name|alias|...|' normalised (no spaces, lower case); set by trigger
  src         text not null default 'osm',      -- osm | team
  updated_at  timestamptz not null default now()
);

comment on table public.places is 'Named places for search (OpenStreetMap, Bangkok area) + team aliases. Read by everyone; written by places_import / the team.';

create index places_search_trgm on public.places using gin (search extensions.gin_trgm_ops);

create index places_kind_lat on public.places (kind, lat);

alter table public.places enable row level security;

create policy "places are public" on public.places for select to anon, authenticated using (true);

create table public.places_load (
  grp         text primary key,
  request_id  bigint,
  status      text not null default 'todo',   -- todo | waiting | done | failed
  tries       int not null default 0,
  rows        int,
  note        text,
  updated_at  timestamptz not null default now()
);

alter table public.places_load enable row level security;

create index if not exists places_lat on public.places (lat);

create index if not exists places_src_id on public.places (src, id);

create table public.transit_lines (
  code text primary key, sys text not null, name_th text not null, name_en text not null, colour text not null);

create table public.transit_stations (
  line text not null references public.transit_lines (code), name text not null,
  lat double precision not null, lon double precision not null, primary key (line, name));

alter table public.transit_lines enable row level security;

alter table public.transit_stations enable row level security;

create policy "lines are public" on public.transit_lines for select to anon, authenticated using (true);

create policy "line stations are public" on public.transit_stations for select to anon, authenticated using (true);

insert into public.transit_lines values
  ('BTS-SUK', 'BTS', 'สายสุขุมวิท', 'Sukhumvit Line', '#65B724'), ('BTS-SIL', 'BTS', 'สายสีลม', 'Silom Line', '#02817D'),
  ('BTS-GOLD', 'BTS', 'สายสีทอง', 'Gold Line', '#A58704'), ('MRT-BLUE', 'MRT', 'สายสีน้ำเงิน', 'Blue Line', '#1E398D'),
  ('MRT-PURPLE', 'MRT', 'สายสีม่วง', 'Purple Line', '#893B90'), ('MRT-YELLOW', 'MRT', 'สายสีเหลือง', 'Yellow Line', '#FFD400'),
  ('MRT-PINK', 'MRT', 'สายสีชมพู', 'Pink Line', '#E76589'), ('ARL', 'ARL', 'แอร์พอร์ต เรล ลิงก์', 'Airport Rail Link', '#59191F'),
  ('SRT-DRED', 'SRT', 'สายสีแดงเข้ม', 'Dark Red Line', '#B5191E'), ('SRT-LRED', 'SRT', 'สายสีแดงอ่อน', 'Light Red Line', '#FC5353');

insert into public.transit_stations (line, name, lat, lon) values
('ARL','บ้านทับช้าง',13.73289,100.69081),('ARL','พญาไท',13.75668,100.53509),('ARL','มักกะสัน',13.75091,100.561),('ARL','ราชปรารภ',13.75508,100.54219),('ARL','รามคำแหง',13.743,100.60018),('ARL','ลาดกระบัง',13.72768,100.74858),('ARL','สุวรรณภูมิ',13.69457,100.75136),('ARL','หัวหมาก',13.73802,100.64522),('BTS-GOLD','กรุงธนบุรี',13.72117,100.50371),('BTS-GOLD','คลองสาน',13.73033,100.50773),('BTS-GOLD','เจริญนคร',13.72646,100.50907),('BTS-SIL','กรุงธนบุรี',13.72093,100.50272),('BTS-SIL','ตลาดพลู',13.71423,100.47669),('BTS-SIL','บางหว้า',13.72079,100.45778),('BTS-SIL','วงเวียนใหญ่',13.72109,100.49516),('BTS-SIL','วุฒากาศ',13.71303,100.46891),('BTS-SIL','สนามกีฬาแห่งชาติ',13.74651,100.52909),('BTS-SIL','สยาม',13.74555,100.53421),('BTS-SIL','สะพานตากสิน',13.71881,100.51422),('BTS-SIL','สุรศักดิ์',13.71927,100.52146),('BTS-SIL','เซนต์หลุยส์',13.72082,100.52669),('BTS-SIL','โพธิ์นิมิตร',13.71925,100.48597),('BTS-SUK','กรมทหารราบที่ 11',13.86758,100.59197),('BTS-SUK','กรมป่าไม้',13.85033,100.58182),('BTS-SUK','คูคต',13.93237,100.64652),('BTS-SUK','ชิดลม',13.7441,100.54307),('BTS-SUK','ช้างเอราวัณ',13.62154,100.59015),('BTS-SUK','ทองหล่อ',13.72424,100.57851),('BTS-SUK','นานา',13.74054,100.55543),('BTS-SUK','บางจาก',13.69676,100.60534),('BTS-SUK','บางนา',13.66814,100.60466),('BTS-SUK','บางบัว',13.85605,100.58518),('BTS-SUK','ปากน้ำ',13.60209,100.59712),('BTS-SUK','ปุณณวิถี',13.68928,100.609),('BTS-SUK','ปู่เจ้า',13.63728,100.59201),('BTS-SUK','พญาไท',13.75697,100.53383),('BTS-SUK','พระโขนง',13.71517,100.59124),('BTS-SUK','พร้อมพงษ์',13.73043,100.56971),('BTS-SUK','พหลโยธิน 24',13.82412,100.56643),('BTS-SUK','พหลโยธิน 59',13.88245,100.60073),('BTS-SUK','พิพิธภัณฑ์กองทัพอากาศ',13.91797,100.62169),('BTS-SUK','มหาวิทยาลัยเกษตรศาสตร์',13.84231,100.5771),('BTS-SUK','รัชโยธิน',13.82975,100.56972),('BTS-SUK','ราชเทวี',13.75188,100.53155),('BTS-SUK','วัดพระศรีมหาธาตุ',13.87528,100.59675),('BTS-SUK','ศรีนครินทร์',13.59202,100.60901),('BTS-SUK','สนามเป้า',13.77263,100.54207),('BTS-SUK','สยาม',13.74569,100.53423),('BTS-SUK','สะพานควาย',13.79383,100.54971),('BTS-SUK','สะพานใหม่',13.89661,100.60908),('BTS-SUK','สายลวด',13.57787,100.60547),('BTS-SUK','สายหยุด',13.88845,100.60427),('BTS-SUK','สำโรง',13.6465,100.59578),('BTS-SUK','หมอชิต',13.80261,100.55379),('BTS-SUK','ห้าแยกลาดพร้าว',13.81668,100.56204),('BTS-SUK','อนุสาวรีย์ชัยสมรภูมิ',13.76276,100.53705),('BTS-SUK','อารีย์',13.77971,100.54462),('BTS-SUK','อุดมสุข',13.67988,100.60947),('BTS-SUK','อโศก',13.73705,100.56035),('BTS-SUK','อ่อนนุช',13.70563,100.601),('BTS-SUK','เคหะฯ',13.5677,100.60771),('BTS-SUK','เพลินจิต',13.74307,100.54898),('BTS-SUK','เสนานิคม',13.83641,100.57363),('BTS-SUK','เสนาร่วม',13.78594,100.54686),('BTS-SUK','เอกมัย',13.71954,100.58511),('BTS-SUK','แบริ่ง',13.66119,100.60181),('BTS-SUK','แพรกษา',13.58423,100.60787),('BTS-SUK','แยก คปอ.',13.92501,100.62584),('BTS-SUK','โรงพยาบาลภูมิพลอดุลยเดช',13.91071,100.6174),('BTS-SUK','โรงเรียนนายเรือ',13.60843,100.59493),('MRT-BLUE','กำแพงเพชร',13.79796,100.54789),('MRT-BLUE','คลองเตย',13.72213,100.55434),('MRT-BLUE','จรัญฯ 13',13.74018,100.47071),('MRT-BLUE','ท่าพระ',13.72965,100.47404),('MRT-BLUE','บางขุนนนท์',13.76332,100.4733),('MRT-BLUE','บางซื่อ',13.80239,100.54104),('MRT-BLUE','บางพลัด',13.79241,100.50488),('MRT-BLUE','บางยี่ขัน',13.7774,100.48525),('MRT-BLUE','บางหว้า',13.72029,100.45702),('MRT-BLUE','บางอ้อ',13.79899,100.50979),('MRT-BLUE','บางแค',13.71194,100.42233),('MRT-BLUE','บางโพ',13.80642,100.52102),('MRT-BLUE','บางไผ่',13.72462,100.46508),('MRT-BLUE','พระราม 9',13.75786,100.56529),('MRT-BLUE','พหลโยธิน',13.81289,100.56146),('MRT-BLUE','ภาษีเจริญ',13.71292,100.43433),('MRT-BLUE','รัชดาภิเษก',13.79901,100.57455),('MRT-BLUE','ลาดพร้าว',13.80651,100.57287),('MRT-BLUE','ลุมพินี',13.72561,100.54573),('MRT-BLUE','วัดมังกร',13.74221,100.50991),('MRT-BLUE','ศูนย์การประชุมแห่งชาติสิริกิติ์',13.72266,100.55993),('MRT-BLUE','ศูนย์วัฒนธรรมแห่งประเทศไทย',13.76617,100.57012),('MRT-BLUE','สนามไชย',13.74433,100.49462),('MRT-BLUE','สวนจตุจักร',13.80297,100.5533),('MRT-BLUE','สามยอด',13.747,100.5023),('MRT-BLUE','สามย่าน',13.73206,100.53012),('MRT-BLUE','สิรินธร',13.78387,100.49332),('MRT-BLUE','สีลม',13.7292,100.53707),('MRT-BLUE','สุขุมวิท',13.73748,100.56152),('MRT-BLUE','สุทธิสาร',13.78949,100.57409),('MRT-BLUE','หลักสอง',13.71088,100.40949),('MRT-BLUE','หัวลำโพง',13.73754,100.51712),('MRT-BLUE','ห้วยขวาง',13.77869,100.57358),('MRT-BLUE','อิสรภาพ',13.73836,100.4857),('MRT-BLUE','เตาปูน',13.80617,100.53077),('MRT-BLUE','เพชรบุรี',13.74919,100.56341),('MRT-BLUE','เพชรเกษม 48',13.71556,100.44545),('MRT-BLUE','ไฟฉาย',13.7558,100.46932),('MRT-PINK','กรมชลประทาน',13.89854,100.50708),('MRT-PINK','คู้บอน',13.84061,100.65878),('MRT-PINK','ตลาดมีนบุรี',13.81249,100.72583),('MRT-PINK','ทะเลสาบเมืองทองธานี',13.91838,100.54565),('MRT-PINK','นพรัตน์',13.81652,100.68564),('MRT-PINK','บางชัน',13.8127,100.70293),('MRT-PINK','มัยลาภ',13.855,100.63221),('MRT-PINK','มีนบุรี',13.8084,100.73267),('MRT-PINK','ราชภัฏพระนคร',13.87993,100.58928),('MRT-PINK','รามอินทรา 3',13.87094,100.6026),('MRT-PINK','รามอินทรา กม.4',13.85829,100.62612),('MRT-PINK','รามอินทรา กม.6',13.84524,100.65023),('MRT-PINK','รามอินทรา กม.9',13.83377,100.66756),('MRT-PINK','ลาดปลาเค้า',13.86278,100.6178),('MRT-PINK','วงแหวนรามอินทรา',13.82444,100.67719),('MRT-PINK','วัชรพล',13.84925,100.64287),('MRT-PINK','วัดพระศรีมหาธาตุ',13.87441,100.59717),('MRT-PINK','ศรีรัช',13.90057,100.54001),('MRT-PINK','ศูนย์ราชการนนทบุรี',13.8597,100.51811),('MRT-PINK','ศูนย์ราชการเฉลิมพระเกียรติ',13.89075,100.56734),('MRT-PINK','สนามบินน้ำ',13.8741,100.51631),('MRT-PINK','สามัคคี',13.88926,100.51056),('MRT-PINK','หลักสี่',13.88405,100.58268),('MRT-PINK','อิมแพ็ค เมืองทองธานี',13.91044,100.54425),('MRT-PINK','เมืองทองธานี',13.89747,100.54846),('MRT-PINK','เลี่ยงเมืองปากเกร็ด',13.90648,100.51556),('MRT-PINK','เศรษฐบุตรบำเพ็ญ',13.81268,100.71263),('MRT-PINK','แคราย',13.86264,100.52064),('MRT-PINK','แจ้งวัฒนะ 14',13.89328,100.56014),('MRT-PINK','แจ้งวัฒนะ-ปากเกร็ด 28',13.90414,100.52927),('MRT-PINK','แยกปากเกร็ด',13.90615,100.5054),('MRT-PINK','โทรคมนาคมแห่งชาติ',13.88756,100.57571),('MRT-PURPLE','กระทรวงสาธารณสุข',13.84853,100.51472),('MRT-PURPLE','คลองบางไผ่',13.89243,100.40822),('MRT-PURPLE','ตลาดบางใหญ่',13.88101,100.40929),('MRT-PURPLE','บางกระสอ',13.86166,100.50465),('MRT-PURPLE','บางซ่อน',13.82009,100.53246),('MRT-PURPLE','บางพลู',13.87577,100.4338),('MRT-PURPLE','บางรักน้อยท่าอิฐ',13.87481,100.45597),('MRT-PURPLE','บางรักใหญ่',13.87661,100.44494),('MRT-PURPLE','วงศ์สว่าง',13.82987,100.52649),('MRT-PURPLE','ศูนย์ราชการนนทบุรี',13.86017,100.51306),('MRT-PURPLE','สะพานพระนั่งเกล้า',13.87029,100.48013),('MRT-PURPLE','สามแยกบางใหญ่',13.87467,100.41936),('MRT-PURPLE','เตาปูน',13.8061,100.53077),('MRT-PURPLE','แยกติวานนท์',13.83953,100.51497),('MRT-PURPLE','แยกนนทบุรี 1',13.86596,100.49408),('MRT-PURPLE','ไทรม้า',13.87051,100.46669),('MRT-YELLOW','กลันตัน',13.72534,100.6418),('MRT-YELLOW','ทิพวัล',13.63674,100.60992),('MRT-YELLOW','บางกะปิ',13.7691,100.63976),('MRT-YELLOW','ภาวนา',13.80017,100.58422),('MRT-YELLOW','มหาดไทย',13.77838,100.62319),('MRT-YELLOW','ลาดพร้าว',13.80699,100.57481),('MRT-YELLOW','ลาดพร้าว 101',13.77468,100.6298),('MRT-YELLOW','ลาดพร้าว 71',13.7871,100.60759),('MRT-YELLOW','ลาดพร้าว 83',13.78375,100.6136),('MRT-YELLOW','ศรีกรีฑา',13.75043,100.64481),('MRT-YELLOW','ศรีด่าน',13.63312,100.6301),('MRT-YELLOW','ศรีนครินทร์ 38',13.70111,100.64648),('MRT-YELLOW','ศรีนุช',13.71114,100.64416),('MRT-YELLOW','ศรีลาซาล',13.65496,100.64214),('MRT-YELLOW','ศรีอุดม',13.67664,100.64617),('MRT-YELLOW','ศรีเทพา',13.62988,100.62268),('MRT-YELLOW','ศรีเอี่ยม',13.66766,100.64508),('MRT-YELLOW','ศรีแบริ่ง',13.64347,100.63624),('MRT-YELLOW','สวนหลวง ร.9',13.69086,100.6471),('MRT-YELLOW','สำโรง',13.64504,100.59662),('MRT-YELLOW','หัวหมาก',13.73615,100.64114),('MRT-YELLOW','แยกลำสาลี',13.76184,100.64555),('MRT-YELLOW','โชคชัย 4',13.79443,100.59447),('SRT-DRED','กรุงเทพอภิวัฒน์',13.80402,100.54139),('SRT-DRED','การเคหะ',13.89866,100.58887),('SRT-DRED','จตุจักร',13.82662,100.54947),('SRT-DRED','ดอนเมือง',13.91469,100.59787),('SRT-DRED','ทุ่งสองห้อง',13.86021,100.56753),('SRT-DRED','บางเขน',13.84937,100.56167),('SRT-DRED','รังสิต',13.99054,100.60216),('SRT-DRED','วัดเสมียนนารี',13.8416,100.5575),('SRT-DRED','หลักสี่',13.88631,100.58194),('SRT-DRED','หลักหก (ม.รังสิต)',13.96572,100.60538),('SRT-LRED','กรุงเทพอภิวัฒน์',13.80381,100.54193),('SRT-LRED','ชุมทางตลิ่งชัน',13.78927,100.44008),('SRT-LRED','บางซ่อน',13.82213,100.53421),('SRT-LRED','บางบำหรุ',13.79219,100.47744);

create index if not exists places_search_trgm_major on public.places using gin (search extensions.gin_trgm_ops)
  where rank >= 0.3::real;

create table if not exists public.places_copy (
  page int primary key, from_id text not null, to_id text, request_id bigint,
  status text not null default 'todo', rows int, tries int not null default 0, note text, updated_at timestamptz not null default now());

create table if not exists public.places_copy_src (
  one boolean primary key default true check (one), url text not null, key text not null, bounds_request bigint);

alter table public.places_copy enable row level security;

alter table public.places_copy_src enable row level security;
