# Agent instructions for game-skills

## Everything stays coordinated (humans and AI agents alike)

Read the section of the same name in [README.md](README.md); it is binding. When this repo's purpose, layout or
install command changes, update its page in the [Game Factory Handbook](https://github.com/bsommers/game-factory-handbook)
(`handbook/02-repos/game-skills.md`) and `catalog/repos.json` in the same session.

## Working rules

- One skill per `skills/<type>/<name>/SKILL.md`. Types are listed in `scripts/categories.json`.
- Frontmatter is `name` and `description`. Use tiers (`fast`, `standard`, `frontier`), not model names.
- Skills with a `factory.json` come from game-factory: edit them there, then re-import (see `docs/PLAN.md`).
- After any change run `scripts/gen-docs.py`, `scripts/validate.py` and `python3 -m unittest discover -s tests`.
- Never commit home-directory paths, host names or secrets.
