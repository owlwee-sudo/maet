# maet architecture · โครงสร้างระบบ maet

How maet works inside (not the screens). Thai and English.
โครงสร้างภายในของ maet (ไม่ใช่หน้าจอ) ทั้งภาษาไทยและอังกฤษ

![maet system schematic](docs/architecture.webp)

Dashed boxes = planned, not built yet · กรอบเส้นประ = ยังไม่ได้ทำ

## Structure · โครงสร้าง

```
maet
│
├── 1. Frontend · หน้าเว็บ (เบราว์เซอร์)
│   ├── index.html ── แผนที่ หน้าจอ / map & UI
│   │                 คะแนนฝุ่นเส้นทาง / route scoring
│   │                 ค้นหาสถานที่ / search
│   │                 ตั้งค่า แจ้งเตือน / settings & alerts
│   ├── sw.js ─────── แจ้งเตือนบนมือถือ / phone notifications
│   └── (ยังไม่ทำ / planned) db.js · walk.js · stats.js
│
├── 2. External services · บริการภายนอก
│   ├── Air4Thai ──────── ค่า PM2.5 / live PM2.5
│   ├── OSRM, Photon ──── เส้นทางเดิน ค้นหา / routes, search
│   ├── Open-Meteo/CAMS ─ ลม พยากรณ์ฝุ่น / wind, dust forecast
│   ├── TomTom, OSM ───── จราจร แผนที่ / traffic, map tiles
│   └── NASA FIRMS ────── จุดไฟจากดาวเทียม / satellite fire spots
│
├── 3. Backend · หลังบ้าน (Supabase)
│   ├── Auth ──────────── ล็อกอินไม่ระบุตัวตน / anonymous sign-in
│   ├── REST + RPC API ── ทางเข้าเดียวของแอป / the app's only entry
│   ├── Edge Functions
│   │   ├── collect-pm25 ─ เก็บค่าฝุ่นทุกชั่วโมง / hourly PM2.5 collector
│   │   ├── owlwee-sync ── ใครถูกระงับ ลบ หรือเปลี่ยนบทบาทบน owlwee.co / who was suspended, deleted or given a role
│   │   ├── load-kg ────── โหลด knowledge graph / knowledge graph loader
│   │   └── fires ──────── ส่งต่อจุดไฟจาก NASA FIRMS / NASA FIRMS fire spots
│   ├── Vault ─────────── รหัสลับของตัวเก็บค่าฝุ่น / collector secret
│   ├── pg_cron ───────── งานตั้งเวลา 5 งาน / 5 scheduled jobs
│   └── Postgres
│       ├── Tables · ตาราง
│       │   ├── Air ค่าฝุ่น ────── stations, pm25_readings, pm25_health
│       │   ├── Users ผู้ใช้ ────── profiles, saved_trips
│       │   ├── Walks การเดิน ─── walks, walk_samples
│       │   └── KG ความรู้ ─────── kg_* (6 tables)
│       ├── RPC ───────── start → add_sample → pause/resume → summary → finish
│       ├── Views ─────── latest_pm25, my_totals, my_steps_by_day, ...
│       ├── private ───── ฟังก์ชันภายใน / internal helpers
│       └── Triggers ──── สร้าง profile, เติมก้าว/แคลอรี / profile, steps & kcal
│
└── 4. GitHub repo
    ├── index.html, sw.js, roads-bkk.json ── ตัวแอป / the app
    ├── supabase/ ──── migrations + Edge Functions
    └── knowledge/ ─── knowledge graph (ต้นทางของ load-kg / source for load-kg)
```

## Data flows · การไหลของข้อมูล

| | ไทย | English |
|---|---|---|
| Air · ค่าฝุ่น | pg_cron → collect-pm25 → Air4Thai → ตารางค่าฝุ่น → แอป | pg_cron → collect-pm25 → Air4Thai → air tables → app |
| Walk · การเดิน | แอปส่ง GPS และก้าว → `walk_samples` → กดจบ → `walks` → ยอดรวม | App sends GPS + steps → `walk_samples` → finish → `walks` → totals |
| Knowledge · ความรู้ | `knowledge/` บน GitHub → load-kg → ตาราง `kg_*` | GitHub `knowledge/` → load-kg → `kg_*` tables |

## Scheduled jobs · งานตั้งเวลา (pg_cron)

| Job | When · เวลา | ไทย | English |
|---|---|---|---|
| `collect-pm25-hourly` | :25 every hour | เก็บค่าฝุ่นจาก Air4Thai | Collect PM2.5 from Air4Thai |
| `check-pm25-health` | :50 every hour | เช็คว่าค่าฝุ่นเข้ามาครบไหม | Check that PM2.5 arrived |
| `finish-stale-walks` | every 15 min | ปิดการเดินที่ไม่มีจุดใหม่เกิน 2 ชม. | Close walks idle for 2 h |
| `owlwee-sync-15min` | every 15 min | อัปเดตสิทธิ์ผู้ใช้จาก owlwee.co | Apply access changes from owlwee.co |
| `prune-pm25` | daily | ลบค่าฝุ่นเก่ากว่า 1 ปี | Delete readings older than 1 year |
| `prune-walk-samples` | daily | ลบจุด GPS ดิบเก่ากว่า 7 วัน | Delete raw GPS samples older than 7 days |

## Security · ความปลอดภัย

| Role | ไทย | English |
|---|---|---|
| `anon` | อ่านค่าฝุ่นและ knowledge graph ได้อย่างเดียว | Read-only: air data and knowledge graph |
| `authenticated` (incl. anonymous users) | อ่านและเขียนได้เฉพาะข้อมูลของตัวเอง (RLS) | Read/write own rows only (RLS) |
| `service_role` | ใช้ภายใน Edge Functions เท่านั้น | Used only inside Edge Functions |
| Collector secret | อยู่ใน Vault มีแค่ pg_cron ที่ส่งได้ คนอื่นได้ 401 | In Vault; only pg_cron sends it, others get 401 |

Details of tables, functions and formulas · รายละเอียดตาราง ฟังก์ชัน และสูตร: [supabase/README.md](supabase/README.md)
