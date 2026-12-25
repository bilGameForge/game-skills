---
name: gameplay-3d-core
description: "Build the 3D action gameplay core: camera, animation graph, locomotion, combat, enemy AI and boss fights, with balance and fairness simulation. Use when: 3d action game, boss fight, boss balance, third person camera, locomotion, combat system."
---

# gameplay-3d-core

> Needs a [game-factory](https://github.com/bilGameForge/game-factory) checkout, or a project scaffolded from it. Paths and `factory` commands are relative to that.

## When to use
Build the 3D action gameplay core: camera, animation graph, locomotion, combat, enemy AI and boss fights, with balance and fairness simulation.

## Steps
1. Write data configs per module (camera, animgraph, locomotion, combat, ai, boss).
2. `<module>.validate {config}` for each, then `<module>.simulate` for deterministic runs.
3. Boss: `boss3d.fairness` checks telegraphs and punish windows; `boss3d.balance` searches player skill levels for a target win rate.
4. `locomotion3d.report` summarises speeds, jump arcs and slopes.
5. Wire into the engine only after simulations are green.

## Gotchas
- Everything is deterministic by seed; log the seed on failure.
- Fix the config, never the thresholds, when fairness fails.
- Keep frame-rate independent: fixed step simulation.

## Verification
All validate calls ok, boss3d.balance win rate within target band, boss3d.fairness reports no violations.

Suggested tier: standard (cost medium).
