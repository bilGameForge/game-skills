---
name: model-vault
description: "Catalog local 3D models, find duplicate exports, retrieve existing Meshy or Tripo3D results and link reusable assets to Game Universe."
---

# Model Vault

Read the Game Factory Handbook first. Use sibling game-factory and game-universe checkouts and follow [vault setup](https://github.com/bilGameForge/game-universe/blob/main/docs/VAULT.md).

## Steps
1. Run `bgf vault index PATH` on the selected export folders. Review warnings and `bgf vault inventory`.
2. Search with `bgf vault search "description"`. Check byte identity using `bgf vault lookup --path FILE` or task history using `bgf vault lookup --provider tripo --id TASK_ID`.
3. For an authorized account, run `bgf vault scan --provider tripo` and review `bgf vault jobs`. Retrieve a missing result with `bgf vault sync --provider tripo --id TASK_ID`. Substitute meshy for Meshy tasks.
4. Run `bgf vault verify`. Use `bgf vault serve` to inspect geometry and animation. Confirm licensing, style, scale and rig fit before reuse.
5. For reviewed character links, tag the digest with the existing Universe character ID and refresh the connected graph as described in the vault guide.

## Gotchas
- Indexing leaves originals in place. Archive before moving exports. Keep the database, credentials and private graphs outside Git.
- Report expired or unavailable tasks. Never trigger a new paid generation without authorization.

## Studio exports and safeguards

Run `bgf vault studio` to register the private inboxes. Keep ZIP bundles intact. After export, run `bgf vault index`, `bgf vault archive` and `bgf vault verify`. Check managed coverage and last sync with `bgf vault inventory`. Distinguish API history from Studio holdings.

Before paid Meshy or Tripo work, check the local vault and confirm spending authority. Configured Factory Meshy and Pipeline Tripo submissions pause on possible reuse or unavailable checks. Inspect digest prefixes with `bgf vault search PREFIX`. Recover existing jobs or reuse compatible licensed assets first. Use `BGF_VAULT_REVIEWED=1` only for a reviewed, authorized submission. Never persist it or retry automatically.
