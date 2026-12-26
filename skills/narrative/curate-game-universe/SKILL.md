---
name: curate-game-universe
description: "Index games and asset libraries, reconcile recurring characters and genres, or share story proposals using Game Universe. Use for cross-game continuity, cast lookup and provenance."
---

# Curate Game Universe

## When to use
A writer or artist needs to trace a character across games, compare incarnations, find a licensed asset or propose a story.

## Steps
1. Start with the [handbook](https://github.com/bilGameForge/game-factory-handbook) and [graph guide](https://github.com/bilGameForge/game-universe/blob/main/docs/GRAPH.md). Keep source trees read-only.
2. Choose a private collection. Run `bgf universe init` once to start empty, optionally with repeated `--root PATH`. Use `bgf universe add --game PATH --library PATH` for explicit checkouts or `bgf universe add --import FILE` for a reviewed graph. Keep imported files in a stable location.
3. Run `bgf universe serve`. Follow features, depicts and genre links. Compare source IDs, descriptions and reference art before proposing sameAs. Distinguish a design variant from a shared identity.
4. Add typed records and edges to private curation.json. Record provenance and rights. Mark story ideas as proposals. Download a linked note from Story desk for handoff and include the referenced ID. Ask the owner before changing canon.

## Gotchas
Local HTML and graphs may contain unpublished content. Share only a reviewed subset with the necessary endpoints. Missing rights mean reuse needs review.

## Verification
Run `bgf universe refresh` and `bgf universe check`. Inspect a character from both directions and report source coverage, unresolved identities and missing attribution.
