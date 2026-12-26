# Agent instructions for game-skills

> **Bootstrap first.** Before using Game Factory tools in any game, read the [Game Factory Handbook](https://github.com/bilGameForge/game-factory-handbook#readme) and its [agent instructions](https://github.com/bilGameForge/game-factory-handbook/blob/main/AGENTS.md). Use its catalog to select tools, then follow the local setup instructions.

## Everything stays coordinated (humans and AI agents alike)

Read the section of the same name in [README.md](README.md); it is binding. When this repo's purpose, layout or
install command changes, update its page in the [Game Factory Handbook](https://github.com/bilGameForge/game-factory-handbook)
(`handbook/02-repos/game-skills.md`) and `catalog/repos.json` in the same session.

## Working rules

- One skill per `skills/<type>/<name>/SKILL.md`. Types are listed in `scripts/categories.json`.
- Frontmatter is `name` and `description`. Use tiers (`fast`, `standard`, `frontier`), not model names.
- Skills with a `factory.json` come from game-factory: edit them there, then re-import (see `docs/PLAN.md`).
- After any change run `python3 scripts/gen-docs.py`, `python3 scripts/validate.py` and `python3 -m unittest discover -s tests`.
- Never commit home-directory paths, host names or secrets.

For the console workflow use plan-game-design, factory-console and target-matrix. Keep private inventory and machine-specific launch settings outside skills. Use the importer’s --only option for a scoped factory refresh.

<!-- game-factory-handbook:start -->
## Workspace discovery

From the directory containing both checkouts, use the [handbook bootstrap](https://github.com/bilGameForge/game-factory-handbook/tree/docs/game-bootstrap/bootstrap) to check this checkout before installing skills.

`node game-factory-handbook/scripts/bootstrap.mjs status --repo game-skills`
<!-- game-factory-handbook:end -->
