---
name: ai-art-intake
description: "Turn a folder of AI-generated game art (Gemini or similar) into an indexed library and 16-bit runtime sprites: sort by type, link each image to the prompt that made it, cut uneven transparent sheets into aligned frames, pixelise backdrops. Use when: sort images, to-sort folder, asset index, Gemini chat export, AI sprite sheet, uneven frames, slice sheet, pixelise, 16-bit look, raw-inputs."
---

# AI art intake

Works in any game repo with [uv](https://docs.astral.sh/uv/) installed. No factory checkout needed.

## Steps
1. Copy this skill's `scripts/` to `<game>/tools/assets/`. Put images (`.png`, `.jpg`, `.jpeg`, `.webp`, `.gif`) in `raw-inputs/to-sort/` and any Gemini export (the `.md` plus its extracted `images/` folder, either beside the `.md` or under `<md-stem>/images/`) in `raw-inputs/gemini-chat-download/`.
2. Look at every image first: one contact sheet for backdrops, one for characters on a loud background colour. File names from people are often wrong about the contents.
3. Replace the example `sort-rules.json`. Preview with `uv run tools/assets/intake.py`, then add `--apply`. It moves files, skips and reports byte-identical SHA-256 duplicates without overwriting, matches thumbnails composited on neutral mid-gray, and writes repo-relative `assets/index.json` and `assets/INDEX.md` (pass `--index <path>` to write the index JSON and co-located `INDEX.md` to another location) with the matching prompt for each image.
4. Materialize any companion specs from the chat (animation frame tables, palette tokens, prop/scene notes, or manifest schemas) into tracked repo files (`docs/` or `assets/`) so builds do not depend on untracked `raw-inputs/`.
5. Describe each sheet in `sprites.json`: poses top to bottom, frame count, fps, height in game pixels. Count frames in the picture, not in the prompt; generators drop some.
6. `uv run tools/assets/build_sprites.py`, then look at every sheet at 2x. The manifest per character is `{frameW, frameH, anchorX, anchorY, poses:{<pose>:{row, frames, fps}}}`, the same shape as `sprite-sheets-from-vectors-and-models`. Pass `--bg-color auto` (or `#RRGGBB`) for border flood-fill keying on solid-canvas sheets, and `--hd` to preserve source resolution and emit lossless bottom-center-pivoted slices + `<stem>_manifest.json` for Godot 4.x HD-2D.
7. `uv run tools/assets/build_backgrounds.py --grid out/grid` writes 640x360 backdrops (`.jpg`, `.png`, `.webp` inputs, preserving subdirectories to avoid stem collisions) and copies with coordinates. Read ground lines off those copies. Pass `--hd` to keep source resolution lossless, `--width`/`--height` for custom sizes, and `--check-seamless-x` to verify horizontal wrap continuity (P95-envelope seam MAE, fails non-zero on bad seams).

## Gotchas
- **RGBA mid-gray compositing**: transparent PNGs with white outlines or highlights wash out when composited onto white; `intake.py` composites RGBA thumbnails onto neutral mid-gray `(128, 128, 128, 255)` so they match transparent WebP chat exports reliably.
- **`.gif` and `images/` zip exports**: animated Gemini `.gif` files are indexed with static art, and markdown links using either `images/image-N.<ext>` or `image-N.<ext>` resolve against both `<md-dir>/images/` and `<md-stem>/images/`.
- **Byte-identical duplicates**: duplicate SHA-256 files are skipped and reported in stdout and `assets/index.json` (`duplicates`) rather than aborting with a target collision or creating duplicate index entries.
- **Companion specs materialization**: copy design tables, palette specs, and frame/timing notes out of chat exports into versioned docs or manifests during intake rather than leaving them only in `raw-inputs/`.
- **Host-path hygiene**: keep all serialized paths in `assets/index.json`, `assets/INDEX.md`, and sprite manifests strictly repo-relative; verify zero home-directory paths or host names before committing.
- AI sheets are not on a grid. Never slice by equal cells; find figures by alpha.
- `found N figures, need M`: figures touch (lower `dilate`, 0 is allowed) or a figure fell apart (raise it).
- A stray spark under the boots lifts the whole figure. Anchor on the largest connected part, not the lowest pixel.
- Fewer than about 48 colours per character loses spell glows.
- Soft alpha looks blurry when scaled up. Use hard alpha with ordered dither.
- To scroll a painting that does not tile, mirror every second copy. Use one tile for scenes with a landmark, or it appears twice.
- If only single poses exist, `puppet` makes a stand-in idle and walk. It is tuned to a figure with brown boots; list the results as synthetic and ask for real art.
- Chat exports may omit images the user uploaded. The tool reports them.

## Verification
Preview reports 0 unmatched. Every sheet's PNG size equals frames x frameW by poses x frameH. Index hashes match the files, reported duplicates are reviewed, and generated indexes/manifests contain only repo-relative paths (zero home-directory or host paths). Then screenshot a character standing on each backdrop.

Suggested tier: standard (cost low).
