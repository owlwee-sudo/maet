#!/usr/bin/env python3
"""Build an Obsidian vault (knowledge/vault/) from knowledge/graph/graph.json.

One note per node, [[wikilinks]] for every edge and every cited source, YAML
frontmatter + tags, map-of-content (MOC) notes, and graph-view colour groups.
Open the folder knowledge/vault/ as a vault in Obsidian.

Run: python3 knowledge/scripts/build_vault.py   (build_graph.py also calls it)
"""
import json, re, shutil, collections
from pathlib import Path

K = Path(__file__).resolve().parents[1]
V = K / "vault"
g = json.load(open(K / "graph" / "graph.json", encoding="utf-8"))
N = {n["id"]: n for n in g["nodes"]}
E = g["edges"]

FOLDER = {  # type -> (folder, tag, MOC title, colour rgb int)
 "pollutant":       ("Pollutants",      "pollutant",      "Pollutants",          0xE0592A),
 "health_effect":   ("Health effects",  "health-effect",  "Health effects",      0xD62D5B),
 "group":           ("Groups",          "group",          "Groups of people",    0x8E44AD),
 "driver":          ("Drivers",         "driver",         "Drivers",             0x7F8C8D),
 "region":          ("Regions",         "region",         "Regions and seasons", 0x27AE60),
 "aqi_band":        ("AQI bands",       "aqi-band",       "PCD PM2.5 bands",     0xF1C40F),
 "activity":        ("Activities",      "activity",       "Activities and dose", 0x16A085),
 "concept":         ("Concepts",        "concept",        "Concepts",            0x16A085),
 "protection":      ("Protection",      "protection",     "Protection",          0x2E86DE),
 "anemo_component": ("Anemo",           "anemo",          "Anemo risk score",    0x00B894),
 "source":          ("Sources",         "source",         "Sources",             0x95A5A6),
}
MOC_ORDER = ["pollutant", "health_effect", "group", "driver", "region", "aqi_band", "activity",
             "concept", "protection", "anemo_component", "source"]

def safe(s):
    s = re.sub(r'[\\/:*?"<>|#^\[\]]', "-", s)
    s = re.sub(r"\s+", " ", s).strip(" .-")
    return s[:90].strip()

# ---- note names (unique, readable)
name = {}
used = collections.Counter()
for n in sorted(g["nodes"], key=lambda n: n["id"]):
    if n["type"] == "source":
        base = n["id"].split(":", 1)[1]          # e.g. EPA_PM; title shown inside the note
    else:
        base = safe(n["label"])
    nm = base if not used[base.lower()] else f"{base} ({FOLDER[n['type']][1]})"
    used[base.lower()] += 1
    name[n["id"]] = nm
def L(nid, alias=None):
    return f"[[{name[nid]}|{alias}]]" if alias else f"[[{name[nid]}]]"
def S(sid):
    return f"[[{name['source:' + sid]}]]"
def srcs(ids):
    return ", ".join(S(s) for s in ids) if ids else "—"

def yaml_str(v):
    return json.dumps(v, ensure_ascii=False)

def fm(n, extra=None):
    t = FOLDER[n["type"]][1]
    lines = ["---", f"id: {yaml_str(n['id'])}", f"type: {t}", f"aliases: [{yaml_str(n['id'])}, {yaml_str(n['label'])}]",
             f"tags: [anemo/{t}]"]
    for k in ("category", "timeframe", "level", "colour", "range_ugm3", "url", "publisher", "kind"):
        if n.get(k) not in (None, ""):
            lines.append(f"{k}: {yaml_str(n[k])}")
    if n["type"] != "source" and n.get("source_ids"):
        lines.append(f"sources: [{', '.join(yaml_str(s) for s in n['source_ids'])}]")
    for k, v in (extra or {}).items():
        lines.append(f"{k}: {yaml_str(v)}")
    lines.append("---")
    return "\n".join(lines)

out_e = collections.defaultdict(list); in_e = collections.defaultdict(list); grp_e = collections.defaultdict(list)
for e in E:
    out_e[e["source"]].append(e); in_e[e["target"]].append(e)
    for gid in e["groups"]:
        grp_e[gid].append(e)

HEAD_OUT = {"raises": "Raises", "lowers": "Lowers", "changes": "Changes / moves", "seasonal_level": "Typical level of",
            "harms": "Health effects", "short_term_risk_for": "Short-term risk by group", "increases_dose": "Increases",
            "reduces_exposure_to": "Lowers exposure to", "variant_of": "Variant of", "feeds": "Used in Anemo"}
HEAD_IN = {"raises": "Pushed up by", "lowers": "Pushed down by", "changes": "Changed / moved by",
           "seasonal_level": "Seasonal levels by region", "harms": "Caused by", "short_term_risk_for": "Risk by PCD band",
           "increases_dose": "Raised by activity", "reduces_exposure_to": "Protection", "variant_of": "Variants",
           "feeds": "Fed by"}

def edge_item(e, other, show_groups=False):
    bits = [L(other)]
    if e["strength"]: bits.append(f"*{e['strength']}*")
    if e["numbers_from_source"]: bits.append("— " + " / ".join(e["numbers_from_source"]))
    if show_groups and e["groups"]:
        gs = [x for x in e["groups"]]
        bits.append("— groups: " + ", ".join(L(x, N[x]["label"]) for x in gs))
    if e["source_ids"]: bits.append("· src: " + srcs(e["source_ids"]))
    return "- " + " ".join(bits)

# season + band lookups from evidence (for richer notes)
import csv
ev = list(csv.DictReader(open(K / "graph" / "evidence.csv", encoding="utf-8")))
season = collections.defaultdict(dict)
band_risk = collections.defaultdict(dict)   # group -> band level -> risk
for r in ev:
    if r["relation"] == "seasonal_level":
        season[r["source"]][r["month"]] = r["level"]
    if r["relation"] == "short_term_risk_for":
        band_risk[r["target"]][N[r["source"]]["level"]] = r["risk_level"]
MONTHS = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"]

# ---- write
if V.exists():
    for p in V.iterdir():
        if p.name != ".obsidian": shutil.rmtree(p) if p.is_dir() else p.unlink()
V.mkdir(exist_ok=True)
for f, *_ in FOLDER.values(): (V / f).mkdir(exist_ok=True)
(V / "Facts").mkdir(exist_ok=True)
GEN = "%% GENERATED by knowledge/scripts/build_vault.py from graph.json. Edits here are overwritten on rebuild. %%"

for n in g["nodes"]:
    nid, t = n["id"], n["type"]
    body = [fm(n), "", GEN, f"# {n['label']}", ""]
    body.append(f"Type: {L('moc:' + t) if False else '[[' + 'MOC - ' + FOLDER[t][2] + ']]'} · id `{nid}`")
    if n.get("description"): body += ["", n["description"]]
    if t == "source":
        body += ["", f"**Link:** {n['url']}", f"**Kind:** {n['kind']} · **Publisher:** {n['publisher']}", ""]
        backs = [e for e in E if n["id"].split(":", 1)[1] in e["source_ids"]]
        byrel = collections.defaultdict(list)
        for e in backs: byrel[e["relation"]].append(e)
        body.append(f"## Backs {len(backs)} links")
        for rel, es in sorted(byrel.items()):
            body.append(f"\n### {rel}")
            body += [f"- {L(e['source'])} → {L(e['target'])}" for e in es]
        facts = [f for f in g["facts"] if n["id"].split(":", 1)[1] in f["source_ids"]]
        if facts:
            body.append("\n## Facts citing it")
            body += [f"- [[{f['id']} {safe(f['fact'])}]]" for f in facts]
    else:
        if t == "region" and season.get(nid):
            body += ["", "## Typical PM2.5 level by month", "", "| " + " | ".join(MONTHS) + " |", "|" + "---|" * 12,
                     "| " + " | ".join(season[nid].get(m, "") for m in MONTHS) + " |"]
        if t == "aqi_band":
            body += ["", f"**Range:** {n['range_ugm3']} µg/m³ (24-h) · **Colour:** {n['colour']} · **Meaning:** {n['meaning']}"]
        if t == "group" and band_risk.get(nid):
            body += ["", "## Short-term risk by PCD band", "",
                     "| " + " | ".join(L(b, f"{N[b]['level']} {N[b]['colour']}").replace("|", "\\|") for b in sorted((x for x in N if x.startswith('aqi_band:')), key=lambda x: N[x]['level'])) + " |",
                     "|" + "---|" * 5, "| " + " | ".join(band_risk[nid].get(str(i), band_risk[nid].get(i, "")) for i in range(1, 6)) + " |",
                     "", "`*` = risk higher than for the general population at the same band."]
        rels = collections.defaultdict(list)
        for e in out_e[nid]:
            rels[("out", e["relation"])].append(e)
        for e in in_e[nid]:
            rels[("in", e["relation"])].append(e)
        for (d, rel), es in sorted(rels.items(), key=lambda x: (x[0][1] == "feeds", x[0])):
            if t == "group" and rel == "short_term_risk_for":
                continue   # shown as the table above
            body += ["", f"## {(HEAD_OUT if d == 'out' else HEAD_IN)[rel]}"]
            for e in sorted(es, key=lambda e: N[e['target' if d == 'out' else 'source']]['label']):
                other = e["target"] if d == "out" else e["source"]
                body.append(edge_item(e, other, show_groups=(rel == "harms")))
        if t == "group" and grp_e.get(nid):
            harms = [e for e in grp_e[nid] if e["relation"] == "harms"]
            prot = [e for e in grp_e[nid] if e["relation"] == "reduces_exposure_to"]
            if harms:
                body += ["", "## Health effects for this group"]
                byp = collections.defaultdict(list)
                for e in harms: byp[e["source"]].append(e)
                for p in sorted(byp, key=lambda x: N[x]["label"]):
                    body.append(f"- {L(p)}: " + "; ".join(L(e["target"]) for e in byp[p]))
            if prot:
                body += ["", "## Protection advice"]
                body += sorted({f"- {L(e['source'])}" for e in prot})
            body += ["", "Sensitivity weight for the Anemo score: see [[Anemo risk model]] (team judgment)."]
        if n.get("source_ids"):
            body += ["", "## Sources", srcs(n["source_ids"])]
    path = V / FOLDER[t][0] / f"{name[nid]}.md"
    path.write_text("\n".join(body) + "\n", encoding="utf-8")

# facts
for f in g["facts"]:
    nm = f"{f['id']} {safe(f['fact'])}"
    body = ["---", f"id: {yaml_str(f['id'])}", "type: fact", f"topic: {yaml_str(f['topic'])}",
            f"confidence: {f['confidence']}", f"tags: [anemo/fact, anemo/confidence/{f['confidence']}]",
            f"sources: [{', '.join(yaml_str(s) for s in f['source_ids'])}]", "---", "", GEN,
            f"# {f['fact']}", "", f"**Value:** {f['value']}", "",
            f"**Confidence:** {f['confidence']}" + (" — our own design choice, not from a source." if f["confidence"] == "team_judgment" else ""),
            "", f"**Sources:** {srcs(f['source_ids'])}", "", "Back to [[MOC - Key facts]]"]
    (V / "Facts" / f"{nm}.md").write_text("\n".join(body) + "\n", encoding="utf-8")

# MOCs
for t in MOC_ORDER:
    folder, tag, title, _ = FOLDER[t]
    items = sorted((n for n in g["nodes"] if n["type"] == t), key=lambda n: n["label"])
    body = ["---", "type: moc", f"tags: [anemo/moc]", "---", "", GEN, f"# {title}", "",
            g["meta"]["node_types"][t], "", f"Back to [[Anemo Knowledge Map]]", ""]
    if t == "driver":
        bycat = collections.defaultdict(list)
        for n in items: bycat[n.get("category", "")].append(n)
        for c in sorted(bycat):
            body += [f"## {c}"] + [f"- {L(n['id'])}" for n in bycat[c]] + [""]
    elif t == "source":
        body += [f"- {L(n['id'])} — {n['kind']}" for n in sorted(items, key=lambda n: n["id"])]
    else:
        body += [f"- {L(n['id'])}" for n in items]
    (V / f"MOC - {title}.md").write_text("\n".join(body) + "\n", encoding="utf-8")
body = ["---", "type: moc", "tags: [anemo/moc]", "---", "", GEN, "# Key facts", "",
        "`team_judgment` = our design choice, not from a source. Back to [[Anemo Knowledge Map]]", ""]
for topic in sorted({f["topic"] for f in g["facts"]}):
    body.append(f"## {topic}")
    body += [f"- [[{f['id']} {safe(f['fact'])}]] — {f['value']} ({f['confidence']})" for f in g["facts"] if f["topic"] == topic]
    body.append("")
(V / "MOC - Key facts.md").write_text("\n".join(body) + "\n", encoding="utf-8")

# risk model note (copied from the hand-written file, ids turned into wikilinks)
rm = (K / "risk-model.md").read_text(encoding="utf-8")
rm = re.sub(r"`((?:group|aqi_band|activity|protection|region|driver|pollutant|concept):[a-z0-9-]+)\*?`",
            lambda m: L(m.group(1)) if m.group(1) in N else m.group(0), rm)
rm = re.sub(r"`([A-Z][A-Z0-9_]+)`", lambda m: S(m.group(1)) if f"source:{m.group(1)}" in N else m.group(0), rm)
rm = re.sub(r"\[([^\]]+)\]\((?:concepts/)?[^)]+\.md\)", r"\1", rm)
(V / "Anemo risk model.md").write_text("---\ntype: moc\ntags: [anemo/moc, anemo/anemo]\n---\n\n" + GEN +
    "\n" + rm + "\n\nSee [[MOC - Anemo risk score]] · [[Anemo Knowledge Map]]\n", encoding="utf-8")

# home
st = g["meta"]["stats"]
home = ["---", "type: moc", "tags: [anemo/moc]", "---", "", GEN, "# Anemo Knowledge Map", "",
        "What makes the air dirty, how it hurts health, who is most at risk, what protects you, and which source says so.",
        "Open **Graph view** (Ctrl/Cmd+G) to see it. Colours: pollutants orange, health effects red, groups purple, drivers grey, protection blue, sources light grey.", "",
        "## Start here",
        "- [[Anemo risk model]] — how all of this feeds the Anemo score",
        "- [[MOC - Key facts]] — numbers to quote, with sources", "",
        "## Browse"] + [f"- [[MOC - {FOLDER[t][2]}]] ({st['nodes_by_type'].get(t, 0)})" for t in MOC_ORDER] + [
        "", "## How the pieces connect", "",
        "```mermaid", "flowchart LR",
        '  D[Drivers] -->|raise / lower| P((Pollutants))', '  R[Regions x months] --> P',
        '  P -->|harm| H[Health effects]', '  H --> G[Groups]', '  B[PCD bands] --> G',
        '  A[Activity] --> DOSE[Inhaled dose]', '  X[Protection] -->|lowers exposure| P',
        '  G --> AN[Anemo score]', '  B --> AN', '  DOSE --> AN', '  X --> AN', "```", "",
        f"{st['nodes']} notes · {st['edges']} links · {st['evidence_rows']} research rows · {st['sources']} sources.",
        "Generated from `knowledge/graph/graph.json`. Student research aid, not medical advice."]
(V / "Anemo Knowledge Map.md").write_text("\n".join(home) + "\n", encoding="utf-8")

# Obsidian graph colours (only written if missing, so the user's own settings survive)
ob = V / ".obsidian"; ob.mkdir(exist_ok=True)
gp = ob / "graph.json"
if not gp.exists():
    groups = [{"query": f"tag:#anemo/{FOLDER[t][1]}", "color": {"a": 1, "rgb": FOLDER[t][3]}} for t in MOC_ORDER]
    groups.insert(0, {"query": "tag:#anemo/moc", "color": {"a": 1, "rgb": 0x2D3436}})
    groups.append({"query": "tag:#anemo/fact", "color": {"a": 1, "rgb": 0xFDCB6E}})
    json.dump({"colorGroups": groups, "showTags": False, "showAttachments": False, "showOrphans": True,
               "linkDistance": 250, "repelStrength": 12}, open(gp, "w"), indent=1)
app = ob / "app.json"
if not app.exists():
    json.dump({"useMarkdownLinks": False, "newLinkFormat": "shortest"}, open(app, "w"), indent=1)

# link check
notes = {p.stem for p in V.rglob("*.md")}
bad = set()
for p in V.rglob("*.md"):
    for m in re.finditer(r"\[\[([^\]|#\\]+)", p.read_text(encoding="utf-8")):
        if m.group(1) not in notes: bad.add((p.name, m.group(1)))
assert not bad, sorted(bad)[:10]
print(f"vault: {len(notes)} notes, all wikilinks resolve")
