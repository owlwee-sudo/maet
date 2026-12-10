// Passes NASA FIRMS satellite fire spots (VIIRS, last 24 h) on to the maet web app.
// NASA's files do not allow requests from other websites (no CORS header), so the browser
// cannot load them itself. Public data: no key or secret needed, so anyone may call this.
// Deploy: npx supabase functions deploy fires --no-verify-jwt --project-ref etjrrshffpkjsxppbhpj
// Output: {src, made, f: [[lat, lon, frp_MW, detected_unix_s], ...]}. tools/fires_snapshot.py writes the same format.
import "jsr:@supabase/functions-js/edge-runtime.d.ts";

const BASE = "https://firms.modaps.eosdis.nasa.gov/data/active_fire/";
const FILES = [
  "noaa-20-viirs-c2/csv/J1_VIIRS_C2_SouthEast_Asia_24h.csv",
  "noaa-21-viirs-c2/csv/J2_VIIRS_C2_SouthEast_Asia_24h.csv",
  "suomi-npp-viirs-c2/csv/SUOMI_VIIRS_C2_SouthEast_Asia_24h.csv",
];
// Thailand and its neighbours: smoke can travel a few hundred km.
const BOX = { s: 5, n: 24, w: 92, e: 110 };
const CORS = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Headers": "authorization, apikey, content-type, x-client-info",
};
let cache: { at: number; body: string } | null = null;

function parse(csv: string, out: number[][]) {
  const lines = csv.trim().split("\n");
  const head = lines.shift()?.split(",") ?? [];
  const col = (n: string) => head.indexOf(n);
  const [la, lo, frp, d, tm, conf] = ["latitude", "longitude", "frp", "acq_date", "acq_time", "confidence"].map(col);
  if ([la, lo, frp, d, tm].some((i) => i < 0)) return;
  for (const line of lines) {
    const c = line.split(",");
    const lat = +c[la], lon = +c[lo], p = +c[frp];
    if (!(lat >= BOX.s && lat <= BOX.n && lon >= BOX.w && lon <= BOX.e) || !(p > 0)) continue;
    if (conf >= 0 && c[conf] === "low") continue; // skip low-confidence spots (often sun glint or hot roofs)
    const [y, m, dd] = c[d].split("-").map(Number), hhmm = c[tm].padStart(4, "0");
    const t = Date.UTC(y, m - 1, dd, +hhmm.slice(0, 2), +hhmm.slice(2)) / 1000;
    if (!isFinite(t)) continue;
    out.push([Math.round(lat * 1e4) / 1e4, Math.round(lon * 1e4) / 1e4, Math.round(p * 10) / 10, t]);
  }
}

async function build(): Promise<string> {
  const f: number[][] = [];
  const res = await Promise.allSettled(FILES.map(async (p) => {
    const r = await fetch(BASE + p, { signal: AbortSignal.timeout(20000) });
    if (!r.ok) throw new Error(`${p}: HTTP ${r.status}`);
    return r.text();
  }));
  let ok = 0;
  for (const x of res) if (x.status === "fulfilled") { ok++; parse(x.value, f); }
  if (!ok) throw new Error("no FIRMS file could be loaded");
  return JSON.stringify({ src: "NASA FIRMS VIIRS 375 m, last 24 h", made: Math.floor(Date.now() / 1000), f });
}

Deno.serve(async (req) => {
  if (req.method === "OPTIONS") return new Response(null, { headers: CORS });
  try {
    // 5 min: new satellite passes reach the "fire near you" alert sooner (push-send checks every 2 min)
    if (!cache || Date.now() - cache.at > 5 * 60e3) cache = { at: Date.now(), body: await build() };
    return new Response(cache.body, {
      headers: { ...CORS, "Content-Type": "application/json", "Cache-Control": "public, max-age=300" },
    });
  } catch (e) {
    return new Response(JSON.stringify({ error: String(e) }), {
      status: 502,
      headers: { ...CORS, "Content-Type": "application/json" },
    });
  }
});
