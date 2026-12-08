// One-shot loader: copies the Anemo knowledge graph from the GitHub repo into kg_* tables.
// Reads a pinned commit, so calling it again just reloads the same data.
import "jsr:@supabase/functions-js/edge-runtime.d.ts";
import { createClient } from "jsr:@supabase/supabase-js@2";
import { parse } from "jsr:@std/csv@1";

const SHA = "c8591c6bf8a4a3999b1a40b814f42e41299e693b"; // knowledge-map branch
const RAW = `https://raw.githubusercontent.com/owlwee-sudo/maet/${SHA}/knowledge/`;

const text = async (p: string) => {
  const r = await fetch(RAW + p);
  if (!r.ok) throw new Error(`${p}: ${r.status}`);
  return r.text();
};
const csv = async (name: string) =>
  parse(await text(`graph/${name}.csv`), { skipFirstRow: true }) as Record<string, string>[];
const arr = (v?: string) => (v ? v.split(";").map((x) => x.trim()).filter(Boolean) : null);
const int = (v?: string) => (v ? parseInt(v, 10) : null);
const clean = (r: Record<string, unknown>) =>
  Object.fromEntries(Object.entries(r).map(([k, v]) => [k, v === "" ? null : v]));

Deno.serve(async () => {
  const db = createClient(Deno.env.get("SUPABASE_URL")!, Deno.env.get("SUPABASE_SERVICE_ROLE_KEY")!);
  const up = async (table: string, rows: Record<string, unknown>[]) => {
    for (let i = 0; i < rows.length; i += 500) {
      const { error } = await db.from(table).upsert(rows.slice(i, i + 500).map(clean));
      if (error) throw new Error(`${table}: ${error.message}`);
    }
    return rows.length;
  };
  try {
    const [sources, nodes, edges, evidence, cal, facts] = await Promise.all([
      csv("sources"), csv("nodes"), csv("edges"), csv("evidence"), csv("season_calendar"),
      text("facts.json").then((t) => JSON.parse(t).facts),
    ]);
    const out = {
      kg_sources: await up("kg_sources", sources.map(({ source_id, evidence_rows, ...r }) =>
        ({ ...r, id: source_id, evidence_rows: int(evidence_rows) }))),
      kg_nodes: await up("kg_nodes", nodes.map((r) =>
        ({ ...r, degree: int(r.degree), source_ids: arr(r.source_ids) }))),
      kg_edges: await up("kg_edges", edges.map((r) => ({
        ...r, evidence_rows: int(r.evidence_rows), groups: arr(r.groups),
        source_ids: arr(r.source_ids), anemo_components: arr(r.anemo_components),
      }))),
      kg_evidence: await up("kg_evidence", evidence.map((r) => ({ ...r, source_ids: arr(r.source_ids) }))),
      kg_season_calendar: await up("kg_season_calendar", cal.map((r) => ({ ...r, source_ids: arr(r.source_ids) }))),
      kg_facts: await up("kg_facts", facts),
    };
    return Response.json(out);
  } catch (e) {
    return Response.json({ error: String(e) }, { status: 500 });
  }
});
