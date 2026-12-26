# game-skills

> **Bootstrap first.** Before using Game Factory tools in any game, read the [Game Factory Handbook](https://github.com/bilGameForge/game-factory-handbook#readme) and its [agent instructions](https://github.com/bilGameForge/game-factory-handbook/blob/main/AGENTS.md). Use its catalog to select tools, then follow the local setup instructions.

Skills for running a game factory and building games, for Claude Code, Codex, Antigravity and Cursor / Grok Build.

> **Part of the Game Factory ecosystem**: see the [Game Factory Handbook](https://github.com/bilGameForge/game-factory-handbook) for how this repo fits with the others.

## Everything stays coordinated

This applies to people and AI agents alike. The tools, these skills and the handbook describe one system.

- A change to a command, flag, format, paid behaviour or workflow is finished only when the skills that describe it are updated, in the same working session.
- Look in the [catalog](docs/CATALOG.md) before writing a new skill. New game skills go here.
- Skills with a `factory.json` are still edited in [game-factory](https://github.com/bilGameForge/game-factory), then imported here with `scripts/import-game-factory.py`.
- If you cannot make the other change yourself, record "game-skills update needed" or "Handbook update needed" in your pull request or checkpoint.

- [Catalog by type](docs/CATALOG.md)
- [Plan and proposals](docs/PLAN.md)

## Install

```sh
python3 scripts/install.py --project ../my-game --harness claude codex --dry-run
python3 scripts/install.py --project ../my-game --harness all
python3 scripts/install.py --user --harness grok --category genres art-2d
```

Add `--uninstall` to remove, `--copy` where symlinks will not do.

## Maintain

```sh
python3 scripts/import-game-factory.py   # refresh from ../game-factory
python3 scripts/gen-docs.py              # category READMEs, catalog, plugin manifest
python3 scripts/validate.py
python3 -m unittest discover -s tests
```

## License

[Apache License 2.0](LICENSE). Imported skills come from [game-factory](https://github.com/bilGameForge/game-factory).

## Factory Console skills

Start with the [handbook console guide](https://github.com/bilGameForge/game-factory-handbook/blob/main/handbook/10-factory-console.md). Use [plan-game-design](skills/design/plan-game-design/SKILL.md) to define the playable sequence, [factory-console](skills/production/factory-console/SKILL.md) to inspect stations, and [target-matrix](skills/engines/target-matrix/SKILL.md) to review constraints and emulator previews.

```sh
python3 scripts/install.py --project ../my-game --harness codex --category design production engines --dry-run
```

Remove the dry-run flag to install the selected categories. To refresh just these three skills after factory changes, run `python3 scripts/import-game-factory.py --only plan-game-design factory-console target-matrix`, then regenerate the catalog.

<!-- game-factory-handbook:start -->
## Workspace discovery

From the directory containing both checkouts, use the [handbook bootstrap](https://github.com/bilGameForge/game-factory-handbook/tree/docs/game-bootstrap/bootstrap) to check this checkout before installing skills.

`node game-factory-handbook/scripts/bootstrap.mjs status --repo game-skills`
<!-- game-factory-handbook:end -->
