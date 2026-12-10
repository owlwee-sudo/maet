// Web Push for maet: sends dust alerts to phones even when the app is closed.
//   GET  ?key            -> {key}: the public VAPID key for pushManager.subscribe (anyone may ask).
//   POST {test: endpoint} -> sends one test alert to that phone now (the endpoint is a long secret URL; once a minute).
//   POST (pg_cron, every 2 min, x-collector-secret header) -> checks every saved phone and sends what is due:
//        morning, evening, dust spike, fire smoke (F22, hourly 06–21) and a fire within 10 km (F29, any hour).
// The server knows only a rounded location, days/times and warning levels (table push_subs). The push carries the
// alert kind and dust numbers; the phone's service worker writes the personal sentence from data kept on the phone.
// Deploy: npx supabase functions deploy push-send --no-verify-jwt --project-ref etjrrshffpkjsxppbhpj
import "jsr:@supabase/functions-js/edge-runtime.d.ts";
import { createClient } from "jsr:@supabase/supabase-js@2";
import * as webpush from "jsr:@negrel/webpush@0.5.0";

const SB_URL = Deno.env.get("SUPABASE_URL")!;
const db = createClient(SB_URL, Deno.env.get("SUPABASE_SERVICE_ROLE_KEY")!);
const CONTACT = "https://github.com/owlwee-sudo/maet";
const CORS = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Headers": "authorization, apikey, content-type, x-client-info",
};
const json = (b: unknown, status = 200) => Response.json(b, { status, headers: CORS });

// ---------- VAPID keys: made once, kept in private.push_vapid ----------
let server: webpush.ApplicationServer | null = null, publicKey = "";
async function appServer() {
  if (server) return server;
  let { data } = await db.rpc("push_vapid_get");
  if (!data) {
    const k = await webpush.generateVapidKeys({ extractable: true });
    await db.rpc("push_vapid_set", { p_public: await webpush.exportApplicationServerKey(k), p_keys: await webpush.exportVapidKeys(k) });
    ({ data } = await db.rpc("push_vapid_get")); // if two runs raced, both use the one that was stored
  }
  publicKey = data.public_key;
  server = await webpush.ApplicationServer.new({ contactInformation: CONTACT, vapidKeys: await webpush.importVapidKeys(data.keys) });
  return server;
}

// ---------- dust: same rules as the app (index.html) ----------
const LV_MAX = [15, 25, 37.5, 75];
const lvIdx = (v: number) => { const r = Math.round(v * 10) / 10; const i = LV_MAX.findIndex((m) => r <= m); return i < 0 ? 4 : i; };
const RAD = Math.PI / 180;
type P = { lat: number; lon: number };
function dist(a: P, b: P) { // metres, equirectangular
  const x = (b.lon - a.lon) * RAD * Math.cos((a.lat + b.lat) / 2 * RAD), y = (b.lat - a.lat) * RAD;
  return Math.hypot(x, y) * 6371e3;
}
function bearing(a: P, b: P) {
  const y = (b.lon - a.lon) * Math.cos((a.lat + b.lat) / 2 * RAD), x = b.lat - a.lat;
  return (Math.atan2(y, x) / RAD + 360) % 360;
}
type St = P & { id: string; v: number };
function idw(p: P, st: St[]) { // distance-weighted station average within 10 km
  let n = 0, d = 0;
  for (const s of st) { const r = dist(p, s); if (r > 10000) continue; const w = 1 / Math.max(r, 150) ** 2; n += w * s.v; d += w; }
  return d ? n / d : null;
}
async function stations(): Promise<St[]> {
  const { data } = await db.from("latest_pm25").select("station_id,lat,lon,pm25,measured_at");
  const rows = (data ?? []).filter((r) => r.pm25 != null && r.lat != null);
  const newest = Math.max(...rows.map((r) => +new Date(r.measured_at)));
  return rows.filter((r) => newest - +new Date(r.measured_at) <= 3 * 3600e3).map((r) => ({ id: r.station_id, lat: r.lat, lon: r.lon, v: r.pm25 }));
}
async function dayMax(since: string, st: St[]): Promise<St[]> { // highest reading of each station since local midnight
  const { data } = await db.from("pm25_readings").select("station_id,pm25").gte("measured_at", since).limit(5000);
  const mx = new Map<string, number>();
  for (const r of data ?? []) if (r.pm25 != null) mx.set(r.station_id, Math.max(mx.get(r.station_id) ?? 0, r.pm25));
  return st.map((s) => ({ ...s, v: Math.max(s.v, mx.get(s.id) ?? 0) }));
}

// ---------- fire smoke (team estimate, facts F22): same formula as fireRisk() in index.html ----------
const FIRE_KM = 300, FIRE_FADE_KM = 50, FIRE_CALM_KM = 30, FIRE_SOME = 5, FIRE_HIGH = 25, FIRE_MAX_AGE = 36 * 3600e3;
let fireList: { lat: number; lon: number; frp: number; t: number }[] | null = null;
async function loadFires() {
  if (fireList) return fireList;
  const d = await (await fetch(`${SB_URL}/functions/v1/fires`)).json();
  const now = Date.now(), cells = new Map<number, { lat: number; lon: number; frp: number; t: number }>();
  for (const [lat, lon, frp, ts] of d.f ?? []) {
    if (!(frp > 0) || now - ts * 1000 > FIRE_MAX_AGE) continue;
    const k = Math.round(lat / 0.004) * 1e5 + Math.round(lon / 0.004), c = cells.get(k);
    if (!c) cells.set(k, { lat, lon, frp, t: ts * 1000 }); else { c.frp = Math.max(c.frp, frp); c.t = Math.max(c.t, ts * 1000); }
  }
  return (fireList = [...cells.values()]);
}
async function fireAt(p: P) {
  const list = await loadFires();
  const w = await (await fetch(`https://api.open-meteo.com/v1/forecast?latitude=${p.lat}&longitude=${p.lon}&current=wind_speed_10m,wind_direction_10m`)).json();
  const kmh = w.current?.wind_speed_10m, from = w.current?.wind_direction_10m;
  if (kmh == null) return null;
  const calm = from == null || kmh < 3, reach = calm ? FIRE_CALM_KM : Math.min(FIRE_KM, kmh * 24), u = Math.max(kmh / 3.6, 1);
  let sum = 0, n = 0, near = Infinity, sx = 0, sy = 0;
  for (const f of list) {
    if (Math.abs(f.lat - p.lat) > reach / 100 || Math.abs(f.lon - p.lon) > reach / 100) continue;
    const km = dist(p, f) / 1000; if (km > reach) continue;
    const b = bearing(p, f);
    let a = 0.5;
    if (!calm) { const c = Math.cos((b - from) * RAD); a = c > 0 ? c ** 4 : 0; }
    if (a < 0.05) continue;
    const wt = f.frp * a * Math.exp(-km / FIRE_FADE_KM);
    sum += wt; n++; near = Math.min(near, km); sx += wt * Math.sin(b * RAD); sy += wt * Math.cos(b * RAD);
  }
  const score = sum / u, lvl = score >= FIRE_HIGH ? 2 : score >= FIRE_SOME ? 1 : 0;
  return { lvl, n, near: Math.round(near), dir: n ? Math.round((Math.atan2(sx, sy) / RAD + 360) % 360) : null, calm };
}

// Fires within 10 km seen in the last 6 h, any wind (team judgment, F29). Satellite data is hours behind the real fire.
const NEAR_KM = 10, NEAR_AGE = 6 * 3600e3;
async function nearFires(p: P) {
  const now = Date.now(), near = (await loadFires()).filter((f) => now - f.t <= NEAR_AGE && dist(p, f) <= NEAR_KM * 1000);
  if (!near.length) return null;
  const c = near.reduce((a, f) => (dist(p, f) < dist(p, a) ? f : a));
  return { lvl: 2, n: near.length, near: Math.max(1, Math.round(dist(p, c) / 1000)), dir: Math.round(bearing(p, c)), t: Math.max(...near.map((f) => f.t)) };
}

// ---------- sending ----------
type Sub = {
  endpoint: string; p256dh: string; auth: string; lat: number; lon: number; days: number[];
  morning: string | null; evening: string | null; only_high: boolean; spike: boolean; fire: boolean;
  leave_at: string; back_at: string; thr: number; eve_thr: number; last: Record<string, unknown>; fails: number;
};
const TTL: Record<string, number> = { morning: 3600, evening: 3 * 3600, spike: 3600, fire: 3 * 3600, near: 3 * 3600, test: 600 };
async function send(s: Sub, msg: Record<string, unknown>) {
  const app = await appServer();
  try {
    await app.subscribe({ endpoint: s.endpoint, keys: { p256dh: s.p256dh, auth: s.auth } })
      .pushTextMessage(JSON.stringify({ ...msg, t: Date.now() }), {
        ttl: TTL[msg.k as string] ?? 3600, topic: String(msg.k),
        urgency: msg.k === "evening" ? webpush.Urgency.Normal : webpush.Urgency.High,
      });
    return "sent";
  } catch (e) {
    const status = e instanceof webpush.PushMessageError ? e.response.status : 0;
    if (status === 404 || status === 410 || s.fails >= 20) { await db.rpc("push_delete", { p_endpoint: s.endpoint }); return "gone"; }
    await db.from("push_subs").update({ fails: s.fails + 1 }).eq("endpoint", s.endpoint);
    return `error ${status || String(e).slice(0, 80)}`;
  }
}
const toMin = (t: string) => { const [h, m] = t.split(":").map(Number); return h * 60 + m; };
const inWin = (now: number, at: string, len: number) => ((now - toMin(at)) % 1440 + 1440) % 1440 < len;
const r1 = (v: number) => Math.round(v * 10) / 10;

async function run() {
  const bkk = new Date(Date.now() + 7 * 3600e3), mins = bkk.getUTCHours() * 60 + bkk.getUTCMinutes(), dow = bkk.getUTCDay();
  const today = bkk.toISOString().slice(0, 10), midnight = new Date(Date.UTC(bkk.getUTCFullYear(), bkk.getUTCMonth(), bkk.getUTCDate()) - 7 * 3600e3).toISOString();
  fireList = null; // a warm function keeps module state: load fresh fire spots every run
  const { data: subs } = await db.from("push_subs").select("*");
  if (!subs?.length) return { subs: 0 };
  const st = await stations();
  let mx: St[] | null = null;
  const out: Record<string, number> = {};
  const count = (k: string) => { out[k] = (out[k] ?? 0) + 1; };
  for (const s of subs as Sub[]) {
    const p = { lat: s.lat, lon: s.lon }, last = { ...s.last }, work = s.days.includes(dow);
    const pm = idw(p, st);
    let msg: Record<string, unknown> | null = null;
    if (s.fire) { // a new fire near home: sent on its own, at any hour
      const nf = await nearFires(p).catch(() => null);
      if (nf && nf.t > Number(last.near_t ?? 0)) { last.near_t = nf.t; count(`near:${await send(s, { k: "near", pm: pm == null ? null : r1(pm), f: nf })}`); }
    }
    if (s.morning && work && last.morning !== today && inWin(mins, s.morning, 15)) {
      last.morning = today;
      if (pm != null && !(s.only_high && pm <= s.thr)) msg = { k: "morning", pm: r1(pm) };
    } else if (s.evening && work && last.evening !== today && inWin(mins, s.evening, 15)) {
      last.evening = today;
      mx ??= await dayMax(midnight, st);
      const m = idw(p, mx);
      if (m != null && (m > s.eve_thr || lvIdx(m) >= 3)) msg = { k: "evening", pm: r1(m) };
    } else if (s.fire && last.fire !== today && mins >= 360 && mins <= 1260 && Date.now() - Number(last.fire_check ?? 0) > 55 * 60e3) {
      last.fire_check = Date.now();
      const f = await fireAt(p).catch(() => null);
      if (f && f.lvl >= 1) { last.fire = today; msg = { k: "fire", pm: pm == null ? null : r1(pm), f }; }
    } else if (s.spike && last.spike !== today && pm != null && pm > s.thr) {
      const [a, b] = work ? [toMin(s.leave_at), toMin(s.back_at)] : [480, 1200];
      if (mins >= a && mins <= b) { last.spike = today; msg = { k: "spike", pm: r1(pm) }; }
    }
    if (JSON.stringify(last) !== JSON.stringify(s.last)) await db.from("push_subs").update({ last }).eq("endpoint", s.endpoint);
    if (msg) count(`${msg.k}:${await send(s, msg)}`);
  }
  return { subs: subs.length, ...out };
}

Deno.serve(async (req) => {
  if (req.method === "OPTIONS") return new Response(null, { headers: CORS });
  const url = new URL(req.url);
  try {
    if (req.method === "GET" && url.searchParams.has("key")) { await appServer(); return json({ key: publicKey }); }
    if (req.method !== "POST") return json({ error: "not found" }, 404);
    const body = await req.json().catch(() => ({}));
    if (typeof body.test === "string") { // one test alert to this phone
      const { data: s } = await db.from("push_subs").select("*").eq("endpoint", body.test).maybeSingle();
      if (!s) return json({ error: "not subscribed" }, 404);
      if (Date.now() - Number(s.last?.test ?? 0) < 60e3) return json({ error: "wait a minute" }, 429);
      await db.from("push_subs").update({ last: { ...s.last, test: Date.now() } }).eq("endpoint", s.endpoint);
      const pm = idw({ lat: s.lat, lon: s.lon }, await stations());
      return json({ result: await send(s, { k: "morning", pm: pm == null ? null : r1(pm), test: true }) });
    }
    const secret = req.headers.get("x-collector-secret") ?? "";
    const { data: ok } = await db.rpc("check_collector_secret", { p_secret: secret });
    if (!secret || ok !== true) return json({ error: "unauthorized" }, 401);
    return json(await run());
  } catch (e) {
    console.error(e);
    return json({ error: "failed" }, 500);
  }
});
