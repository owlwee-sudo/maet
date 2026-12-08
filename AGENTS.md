# AGENTS.md

Guide for AI agents (Claude, Codex, Cursor, ...) working in this repo.

## The project

Team **Anemo** (Thai high-school students) in the PassionSeed **Elemental Hackathon**, Wind / air-pollution track (PM2.5, burning smoke, factory emissions).
Key dates (Bangkok time): submission (project + video) **Dec 10 2026, 6:00 PM**; online judging Dec 11; Demo Day Dec 12.

This repo holds two things:

1. **maet** web app (`index.html`, `sw.js`): walking routes coloured by live Air4Thai PM2.5, least-dust route, warning thresholds, notifications. See [README.md](README.md). Run: `python3 -m http.server 5173`.
2. **Knowledge base** (`knowledge/`): a knowledge graph + sources map about air pollution and health. Start at [knowledge/README.md](knowledge/README.md).

## Fast path for questions about air pollution / health / the risk score

1. Key numbers: [knowledge/facts.md](knowledge/facts.md).
2. Overview: [knowledge/map.md](knowledge/map.md).
3. Topic pages: [knowledge/concepts/](knowledge/concepts/) (`pollutants.md` is the hub).
4. Score design: [knowledge/risk-model.md](knowledge/risk-model.md).
5. Precise lookups: `python3 knowledge/scripts/query.py ...` or load `knowledge/graph/graph.json`.
6. Citations: [knowledge/sources.md](knowledge/sources.md).
7. Same knowledge as an Obsidian vault (one note per node, wikilinks): [knowledge/vault/](knowledge/vault/), home note `Anemo Knowledge Map.md`.

Example: "Why are teens in Chiang Mai at risk in March?"
`python3 knowledge/scripts/query.py path region:northern group:teen`, then `evidence <edge id>` for the exact rows and sources.

## Rules

- **Cite.** Every claim you make from the knowledge base should carry its source id (for example `EPA_PM`) or a link from `sources.md`. Do not invent numbers.
- **Label team judgment.** Facts with `confidence: team_judgment` (sensitivity weights, time factor, x0.8 reducer, app thresholds) are design choices, not research results. Say so.
- **Not medical advice.** Keep this line in user-facing text.
- **Generated files.** Do not hand-edit files marked `GENERATED` (everything in `knowledge/graph/`, `knowledge/concepts/`, `knowledge/vault/`, `map.md`, `sources.md`, `facts.md`). Edit `knowledge/research/anemo_air_health_relationships.csv`, `knowledge/facts.json` or `knowledge/scripts/build_graph.py`, then run `python3 knowledge/scripts/build_graph.py` and commit the output together.
- **Hand-written files:** `AGENTS.md`, `knowledge/README.md`, `knowledge/risk-model.md`, `knowledge/facts.json`.
- The build script checks integrity (every edge endpoint and source id exists, no orphan nodes). If it fails, fix the cause; do not remove the checks.
- Audience is grades 7-12 in Thailand: plain English (or Thai), short sentences.
- No external dependencies: scripts use the Python standard library only.
