// Keeps maet in step with owlwee.co, which decides who may use maet and with which role.
//   POST (pg_cron, every 15 min, x-collector-secret header) -> asks owlwee.co what has changed and applies it:
//        account deleted              -> the maet user and their data are deleted
//        suspended, blocked, not let in -> banned and signed out; their data stays
//        let in again, or a new role  -> ban lifted, role saved in app_metadata
// Asking for what comes after change 12 makes owlwee.co forget 1 to 12, so the bookmark moves only together with the
// change itself (owlwee_apply_change, one transaction). If anything fails the run stops there and the next one retries.
// Uses the OWLWEE_CLIENT_SECRET that auth-owlwee has. The last result is in the table owlwee_sync.
// Deploy: npx supabase functions deploy owlwee-sync --no-verify-jwt --project-ref etjrrshffpkjsxppbhpj
import "jsr:@supabase/functions-js/edge-runtime.d.ts";
import { createClient } from "jsr:@supabase/supabase-js@2";

const db = createClient(Deno.env.get("SUPABASE_URL")!, Deno.env.get("SUPABASE_SERVICE_ROLE_KEY")!, {
  auth: { autoRefreshToken: false, persistSession: false },
});
const CHANGES_URL = `${Deno.env.get("OWLWEE_ORIGIN") ?? "https://owlwee.co"}/account/api/changes`;
const ROLES = ["user", "tester", "admin"];

type Change = { id: number; sub: string; change: string; active?: boolean; role?: string };

async function changesAfter(after: number): Promise<{ changes: Change[]; more: boolean }> {
  const r = await fetch(CHANGES_URL, {
    method: "POST",
    body: new URLSearchParams({ client_id: "maet", client_secret: Deno.env.get("OWLWEE_CLIENT_SECRET") ?? "", after: String(after) }),
    signal: AbortSignal.timeout(20000),
  });
  if (!r.ok) throw new Error(`owlwee.co answered ${r.status}`);
  const d = await r.json();
  if (!Array.isArray(d.changes) || typeof d.more !== "boolean") throw new Error("owlwee.co sent something unexpected");
  return d;
}

async function apply(c: Change): Promise<string> {
  const { data, error } = await db.rpc("owlwee_apply_change", {
    p_id: c.id,
    p_sub: c.sub,
    p_change: c.change,
    p_active: c.active ?? null,
    // a role this version doesn't know yet gets no extra rights
    p_role: c.active ? (ROLES.includes(c.role ?? "") ? c.role : "user") : null,
  });
  if (error) throw new Error(`change ${c.id}: ${error.message}`);
  return data;
}

async function run() {
  const { data, error } = await db.from("owlwee_sync").select("last_id").eq("id", 1).single();
  if (error) throw new Error(`reading the bookmark: ${error.message}`);
  let after: number = data.last_id;
  const done: Record<string, number> = {};
  for (let more = true; more;) {
    const page = await changesAfter(after);
    for (const c of page.changes) {
      const what = await apply(c);
      done[what] = (done[what] ?? 0) + 1;
      after = c.id;
    }
    more = page.more && page.changes.length > 0;
  }
  return done;
}

Deno.serve(async (req) => {
  if (req.method !== "POST") return Response.json({ error: "not found" }, { status: 404 });
  const secret = req.headers.get("x-collector-secret") ?? "";
  const { data: ok } = await db.rpc("check_collector_secret", { p_secret: secret });
  if (!secret || ok !== true) return Response.json({ error: "unauthorized" }, { status: 401 });
  try {
    const done = await run();
    await db.from("owlwee_sync").update({ checked_at: new Date().toISOString(), error: null }).eq("id", 1);
    return Response.json(done);
  } catch (e) {
    const error = e instanceof Error ? e.message : String(e);
    console.error("owlwee-sync stopped:", error);
    await db.from("owlwee_sync").update({ error }).eq("id", 1);
    return Response.json({ error }, { status: 500 });
  }
});
