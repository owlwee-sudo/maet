# Anemo knowledge base

What makes the air dirty, how it hurts health, who is most at risk, what protects you, and **which source says so**. Built for the Elemental Hackathon (Wind track) by team Anemo. Every claim links to a source id.

**Agents: start with [../AGENTS.md](../AGENTS.md).**

## What is here

| Path | What it is | Edit? |
|---|---|---|
| [vault/](vault/) | **Obsidian vault**: one note per node, [[wikilinks]] for every link and source, tags, map-of-content notes, coloured graph view. Open this folder as a vault; start at `Anemo Knowledge Map` | generated |
| [map.md](map.md) | Mermaid overview diagrams + node/edge counts | generated |
| [risk-model.md](risk-model.md) | How the knowledge feeds the Anemo risk score | by hand |
| [facts.md](facts.md) | Key numbers (standards, Thai stats, effect sizes, our design weights) | generated from `facts.json` |
| [facts.json](facts.json) | Source of truth for key facts | by hand |
| [sources.md](sources.md) | Sources map: every source, its id, link, and what it backs | generated |
| [concepts/](concepts/) | One page per node type: pollutants, health effects, groups, drivers, protection, regions/seasons, dose/bands | generated |
| [graph/graph.json](graph/graph.json) | Whole graph in one file: `meta`, `nodes`, `edges`, `sources`, `facts` | generated |
| [graph/nodes.csv](graph/nodes.csv) | Nodes (id, type, label, source_ids, ...) | generated |
| [graph/edges.csv](graph/edges.csv) | Concept edges (one per source-relation-target) with strength, groups, source_ids | generated |
| [graph/evidence.csv](graph/evidence.csv) | All 1,071 research rows, each mapped to its edge (`edge_id`) | generated |
| [graph/sources.csv](graph/sources.csv) | Source registry | generated |
| [graph/season_calendar.csv](graph/season_calendar.csv) | Region x month typical PM2.5 level | generated |
| [research/](research/) | Original research: the 1,071-row dataset (.csv/.xlsx), summary, the script that built it, and the interview form | input |
| [scripts/build_graph.py](scripts/build_graph.py) | Rebuilds everything generated | code |
| [scripts/build_vault.py](scripts/build_vault.py) | Builds `vault/` from `graph/graph.json` (run by build_graph.py) | code |
| [scripts/query.py](scripts/query.py) | CLI to search the graph | code |

## The model in one picture

```
driver --raises/lowers--> pollutant --harms--> health_effect  (groups[] = who)
region --seasonal_level--> pollutant
aqi_band --short_term_risk_for--> group
activity --increases_dose--> concept:inhaled-dose
protection --reduces_exposure_to--> pollutant
anything --feeds--> anemo_component      (which part of the app uses it)
every edge has source_ids[] -> source:<ID>
```

Ids look like `type:slug`, for example `pollutant:pm25`, `group:people-with-asthma`, `source:EPA_PM`.

Edge `strength`: Strong > Official guidance > Moderate > Limited (the strongest of the rows behind it).
Fact `confidence`: `sourced`, `estimate`, or `team_judgment` (our own design choice).

## Obsidian

1. Install [Obsidian](https://obsidian.md) and choose **Open folder as vault** → `knowledge/vault`.
2. Open the note **Anemo Knowledge Map**, then press Ctrl/Cmd+G for the graph view (colours by type are preset).
3. Every claim links to a source note (for example `[[EPA_PM]]`), so backlinks show everything a source supports.

Notes in the vault are generated: edit the research CSV / `facts.json` / `risk-model.md` and rebuild instead of editing notes (they are overwritten).

## Rebuild

```bash
python3 knowledge/scripts/build_graph.py     # standard library only, deterministic output
```

To add knowledge: add rows to `research/anemo_air_health_relationships.csv` (same columns; a new source name must also be added to `SOURCE_META` in the script), or add a fact to `facts.json`. Then rebuild and commit.

## Query

```bash
python3 knowledge/scripts/query.py search smoke
python3 knowledge/scripts/query.py node pollutant:pm25
python3 knowledge/scripts/query.py path driver:forest-fires group:people-with-asthma
python3 knowledge/scripts/query.py source NASA_TH
python3 knowledge/scripts/query.py evidence E0212
python3 knowledge/scripts/query.py facts thailand --json
```

*Student research aid, not medical advice.*
