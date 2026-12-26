# Plan: game factory and game development skills

## Goal

One repo for every game skill, usable from Claude Code, Codex, Antigravity (`agy`) and Cursor / Grok Build.

## What exists today (surveyed 2026-12-25)

| Place | What is there | Use here |
|---|---|---|
| `game-factory/skills/*.md` | 54 skills with routing data, plus generated Claude copies | imported |
| Other `game-tools` repos | `AGENTS.md` rules, tools, personas, learnings. No `SKILL.md` files | source for proposals |
| `tripo3d`, `c64/xmas-demo2`, `fable/retro-music-player`, `retro` | agent notes or docs, no skills | two genre proposals |
| `.game-tools-recovery-20261225` | older copies | ignored |
| Harness user folders | `swe-skills`, GSD and built-ins; no game skills seen | nothing to import |

The music player is a desktop app, not a game, so no skill is proposed for it.

## Design

1. **One source:** `skills/<type>/<name>/SKILL.md`. `factory.json` beside it keeps game-factory's routing data.
2. **Portable:** `name` and `description` only in frontmatter; model tiers (`fast`, `standard`, `frontier`), never model names.
3. **Flattened on install:** `scripts/install.py` links each skill into the folder a harness reads.
4. **No duplication of swe-skills:** general planning, review, CI and orchestration stay there.
5. **A skill earns its place** when it records a procedure, gotchas and a way to verify that an agent would otherwise get wrong.

## Harnesses

| Harness | Project folder | User folder | Basis |
|---|---|---|---|
| Claude Code | `.claude/skills` | `~/.claude/skills` | swe-skills harness matrix; also a plugin manifest here |
| Codex | `.agents/skills` | `~/.agents/skills` | [OpenAI docs link](https://developers.openai.com/codex/skills) and third-party guides, seen only as search results |
| agy | `.agents/skills` | `~/.gemini/antigravity-cli/skills` | swe-skills harness matrix |
| Cursor / Grok Build | `.cursor/skills`, `.grok/skills` | `~/.cursor/skills`, `~/.grok/skills` | swe-skills harness matrix |

- Install per project and by type. Around 50 extra descriptions in every session costs context and blurs skill choice.
- Codex 0.180.0 listed skill names but not their descriptions in an isolated-home check. Keep names self-explanatory and `game-router` installed.
- Checked on 2026-12-25 with a throwaway home folder: Grok Build found all 50 user-level skills; Codex listed the sampled names. Claude Code: plugin manifest validates, skill loading not tried. agy: not verified.
- Grok Build skips project skills until the project is trusted.
- Skill bodies mention Claude-only things in places (subagent types, MCP tool names). Each needs a fallback: see phase 2.

## The skill set a game factory needs

Intake, design, prototype, build (engine, gameplay, genre), content (2D, 3D, audio, narrative), integrate,
test and balance, optimise, release, then record what was learned. Coverage today is strong on content and
genre builds, and empty on **design, UX, performance and production**. All proposals, with priority and
source, are in each `skills/<type>/README.md`.

- **P1:** wraps a tool or lesson that already exists in these repos.
- **P2:** general game development gap.
- **P3:** later, or blocked.

## Phases

| Phase | Work | Done when |
|---|---|---|
| 1 (this change) | Type folders, import, installer, validator, proposals | `validate.py` and tests pass |
| 2 | Try the imports in each harness; add fallbacks for harness-specific steps | one real task completes in each of the four |
| 3 | P1 skills, starting with `paid-generation-safety`, `find-factory-tools`, `generate-game-audio` | each checked against the tool it wraps |
| 4 | Make this repo canonical: game-factory reads skills from here | game-factory `guide` tests pass and its copies are gone |
| 5 | P2 skills, driven by the next game that needs them | used in a real build |
| 6 | Routing evals: sample requests and the skill each should pick | run on every description change |

## Overlaps to review before adding more

- `sprite-creator`, `make-sprites-characters`, `sprite-sheets-from-vectors-and-models`
- `meshy-intake-generate`, `meshy-mcp-batch`
- `photoreal-textures`, `photoreal-pbr-levels`
- `compose-music-sfx`, `medieval-bed-and-clash` (the second may be an example, not a skill)
- `publish-library`, `asset-library-extraction`, `asset-library-blobs`
- `plan-run-swarm`, `choose-model-per-agent` against swe-skills `orchestrating-subagents`, `adaptive-model-routing`

## Open risk: two copies

Until phase 4, game-factory is still where its tools read skills. **Edit factory skills there**, then rerun
`scripts/import-game-factory.py`. A skill edited here is kept by the importer, so it stops receiving
upstream changes until the two are merged by hand.

Some imports came from uncommitted game-factory work (`"uncommitted": true` in `factory.json`).
Rerun the import after that work is committed.

## Handbook update needed

`game-skills` has a catalog entry and page proposed to `game-factory-handbook`. Drop this section once that is merged.
