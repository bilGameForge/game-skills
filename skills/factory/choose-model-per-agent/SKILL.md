---
name: choose-model-per-agent
description: "Choose the cheapest adequate model tier (fast, standard, frontier) for each swarm agent or subagent task. Use when: model, model tier, fast, standard, frontier, cost."
---

# Choose a model per agent

> Needs a [game-factory](https://github.com/bilGameForge/game-factory) checkout, or a project scaffolded from it. Paths and `factory` commands are relative to that.

## Rules of thumb
- fast: file search, grep/read exploration, lint/format, boilerplate, mechanical edits (1-2 files), red-green test cycles, docs assembly.
- standard: the bulk: multi-file integration, modules with a contract, debugging, code review, planning and research subagents.
- frontier: only the one piece that defines the product (complex architecture, high-risk security audit), and only if justified.

## Steps
1. List agents and give each a one-line difficulty note.
2. Default to standard for modules, fast for tooling and mechanical work.
3. Put the choice in the manifest header: `## id | model | phase | role | Name`.
4. Always pass `model` explicitly when spawning a subagent.

## Gotchas
- Finished modules per usage window is the metric; 20 concurrent agents drained a 5-hour window in minutes.
- A resumed 150k-token transcript re-sends at its original (expensive) model on a cold cache; start fresh agents from checkpoints.
- Planning/research/mapping subagents stay on standard or fast unless the user asks otherwise.

## Verification
Every manifest row has a model; frontier rows carry a written justification.

Suggested tier: fast (cost low).
