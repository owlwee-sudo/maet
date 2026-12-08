#!/usr/bin/env python3
"""Tiny CLI to explore the Anemo knowledge graph (standard library only).

  python3 knowledge/scripts/query.py stats
  python3 knowledge/scripts/query.py search asthma          # find nodes by text
  python3 knowledge/scripts/query.py node pollutant:pm25    # node + all its edges
  python3 knowledge/scripts/query.py path driver:forest-fires group:people-with-asthma   # causal chain
  python3 knowledge/scripts/query.py source NASA_TH         # what a source backs
  python3 knowledge/scripts/query.py evidence E0212         # raw research rows behind an edge
  python3 knowledge/scripts/query.py facts [topic]

Add --json to any command for machine-readable output.
"""
import json, sys, csv, collections
from pathlib import Path

K = Path(__file__).resolve().parents[1]
g = json.load(open(K / "graph" / "graph.json", encoding="utf-8"))
N = {n["id"]: n for n in g["nodes"]}
E = g["edges"]
AS_JSON = "--json" in sys.argv
args = [a for a in sys.argv[1:] if a != "--json"]

def out(obj, text):
    print(json.dumps(obj, ensure_ascii=False, indent=1) if AS_JSON else text)

def edge_line(e, me=None):
    other = e["target"] if e["source"] == me else e["source"]
    arrow = f"--{e['relation']}-->" if e["source"] == me else f"<--{e['relation']}--"
    extra = f" [{e['strength']}]" if e["strength"] else ""
    src = f" src={','.join(e['source_ids'])}" if e["source_ids"] else ""
    return f"  {e['id']} {arrow} {other} ({N[other]['label']}){extra}{src}"

def resolve(q):
    if q in N: return q
    hits = [i for i in N if q.lower() in i.lower() or q.lower() in N[i]["label"].lower()]
    if len(hits) == 1: return hits[0]
    sys.exit(f"'{q}' matches {len(hits)} nodes: {hits[:15]}  (use the full id)")

if not args or args[0] in ("-h", "--help", "help"):
    print(__doc__); sys.exit()
cmd = args[0]
if cmd == "stats":
    out(g["meta"]["stats"], json.dumps(g["meta"]["stats"], indent=1))
elif cmd == "search":
    q = " ".join(args[1:]).lower()
    hits = [n for n in g["nodes"] if q in n["id"].lower() or q in n["label"].lower() or q in n.get("description", "").lower()]
    out(hits, "\n".join(f"{n['id']:60} {n['type']:16} {n['label']}" for n in hits) or "no match")
elif cmd == "node":
    nid = resolve(args[1]); n = N[nid]
    es = [e for e in E if nid in (e["source"], e["target"]) or nid in e["groups"]]
    text = [json.dumps({k: v for k, v in n.items()}, ensure_ascii=False, indent=1), f"edges ({len(es)}):"]
    text += [edge_line(e, nid) if nid in (e["source"], e["target"]) else f"  {e['id']} (group of) {e['source']} --{e['relation']}--> {e['target']}" for e in es]
    out({"node": n, "edges": es}, "\n".join(text))
elif cmd == "path":
    a, b = resolve(args[1]), resolve(args[2])
    adj = collections.defaultdict(list)
    # Directed, causal edges only: driver -> pollutant -> health_effect -> group
    for e in E:
        if e["relation"] in ("feeds", "variant_of", "reduces_exposure_to"):
            continue
        adj[e["source"]].append((e["target"], e))
        if e["relation"] == "harms":   # health effect reaches the groups the research lists
            for gid in e["groups"]:
                adj[e["target"]].append((gid, e))
    rank = {"Strong": 4, "Official guidance": 3, "Moderate": 2, "Limited": 1}
    for k in adj:   # explore strongest, best-evidenced links first
        adj[k].sort(key=lambda t: (-rank.get(t[1]["strength"], 0), -t[1]["evidence_rows"], -N[t[0]].get("degree", 0)))
    prev, q = {a: None}, collections.deque([a])
    while q:
        x = q.popleft()
        if x == b: break
        for y, e in adj[x]:
            if y not in prev and not y.startswith("anemo_component:"):
                prev[y] = (x, e); q.append(y)
    if b not in prev: sys.exit("no path")
    steps, x = [], b
    while prev[x]:
        p, e = prev[x]; steps.append((p, e, x)); x = p
    steps.reverse()
    out([{"from": p, "edge": e["id"], "relation": e["relation"], "to": t, "source_ids": e["source_ids"]} for p, e, t in steps],
        "\n".join(f"{N[p]['label']}  --{'affects group' if t.startswith('group:') and e['relation'] == 'harms' else e['relation']} ({e['id']}; {','.join(e['source_ids'])})-->  {N[t]['label']}" for p, e, t in steps))
elif cmd == "source":
    sid = args[1].upper(); s = N.get(f"source:{sid}") or sys.exit(f"unknown source {sid}")
    es = [e for e in E if sid in e["source_ids"]]
    out({"source": s, "edges": es}, f"{sid}: {s['label']}\n{s['url']}\nbacks {len(es)} edges:\n" +
        "\n".join(f"  {e['id']} {e['source']} --{e['relation']}--> {e['target']}" for e in es))
elif cmd == "evidence":
    eid = args[1]
    rows = [r for r in csv.DictReader(open(K / "graph" / "evidence.csv", encoding="utf-8")) if r["edge_id"] == eid or r["row_id"] == eid]
    out(rows, "\n\n".join("\n".join(f"{k}: {v}" for k, v in r.items() if v) for r in rows) or "no rows")
elif cmd == "facts":
    fs = [f for f in g["facts"] if len(args) < 2 or args[1].lower() in f["topic"]]
    out(fs, "\n".join(f"{f['id']} [{f['confidence']}] {f['fact']}: {f['value']}  src={','.join(f['source_ids'])}" for f in fs))
else:
    print(__doc__); sys.exit(1)
