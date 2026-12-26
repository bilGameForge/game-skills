---
name: ai-art-intake
description: "Turn a folder of AI-generated game art (Gemini or similar) into an indexed library and 16-bit runtime sprites: sort by type, link each image to the prompt that made it, cut uneven transparent sheets into aligned frames, pixelise backdrops. Use when: sort images, to-sort folder, asset index, Gemini chat export, AI sprite sheet, uneven frames, slice sheet, pixelise, 16-bit look, raw-inputs."
---

# AI art intake

Works in any game repo with [uv](https://docs.astral.sh/uv/) installed. No factory checkout needed.

## Steps
1. Copy this skill's `scripts/` to `<game>/tools/assets/`. Put images in `raw-inputs/to-sort/` and any Gemini export (the `.md` plus its extracted `images/` folder) in `raw-inputs/gemini-chat-download/`.
2. Look at every image first: one contact sheet for backdrops, one for characters on a loud background colour. File names from people are often wrong about the contents.
3. Replace the example `sort-rules.json`. Preview with `uv run tools/assets/intake.py`, then add `--apply`. It moves files, checks hashes, never overwrites, and writes `assets/index.json` and `assets/INDEX.md` with the matching prompt for each image.
4. Describe each sheet in `sprites.json`: poses top to bottom, frame count, fps, height in game pixels. Count frames in the picture, not in the prompt; generators drop some.
5. `uv run tools/assets/build_sprites.py`, then look at every sheet at 2x. The manifest per character is `{frameW, frameH, anchorX, anchorY, poses:{<pose>:{row, frames, fps}}}`, the same shape as `sprite-sheets-from-vectors-and-models`.
6. `uv run tools/assets/build_backgrounds.py --grid out/grid` writes 640x360 backdrops and copies with coordinates. Read ground lines off those copies.

## Gotchas
- AI sheets are not on a grid. Never slice by equal cells; find figures by alpha.
- `found N figures, need M`: figures touch (lower `dilate`, 0 is allowed) or a figure fell apart (raise it).
- A stray spark under the boots lifts the whole figure. Anchor on the largest connected part, not the lowest pixel.
- Fewer than about 48 colours per character loses spell glows.
- Soft alpha looks blurry when scaled up. Use hard alpha with ordered dither.
- To scroll a painting that does not tile, mirror every second copy. Use one tile for scenes with a landmark, or it appears twice.
- If only single poses exist, `puppet` makes a stand-in idle and walk. It is tuned to a figure with brown boots; list the results as synthetic and ask for real art.
- Chat exports may omit images the user uploaded. The tool reports them.

## Verification
Preview reports 0 unmatched. Every sheet's PNG size equals frames x frameW by poses x frameH. Index hashes match the files. Then screenshot a character standing on each backdrop.

Suggested tier: standard (cost low).
