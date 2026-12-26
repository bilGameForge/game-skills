# /// script
# requires-python = ">=3.11"
# dependencies = ["pillow>=11", "numpy>=2"]
# ///
"""Turn 2688x1512 paintings into 640x360, 128-colour backdrops (assets/game/backgrounds/<id>.png).

  uv run tools/assets/build_backgrounds.py [--grid DIR]   # --grid also writes copies with coordinates, for plotting ground lines
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[2]
SRC, OUT = ROOT / "raw-inputs/sorted/backgrounds", ROOT / "assets/game/backgrounds"
BAYER = (np.array([[0,8,2,10],[12,4,14,6],[3,11,1,9],[15,7,13,5]]) + .5) / 16 - .5

def build(src, grid):
    im = Image.open(src).convert("RGB").resize((640, 360), Image.BOX)
    a = np.asarray(im, np.float32) + np.tile(BAYER, (90, 160))[..., None] * 6   # light ordered dither hides sky banding
    im = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8)).quantize(128, Image.MEDIANCUT, kmeans=1, dither=Image.Dither.NONE)
    out = OUT / f"{src.stem}.png"; im.save(out, optimize=True)
    if grid:
        g = im.convert("RGB").resize((1280, 720), Image.NEAREST); d = ImageDraw.Draw(g)
        for x in range(0, 640, 40): d.line([(x*2, 0), (x*2, 720)], fill="yellow" if x % 80 == 0 else "#776"); d.text((x*2+2, 362), str(x), fill="white")
        for y in range(160, 360, 20): d.line([(0, y*2), (1280, y*2)], fill="red"); d.text((2, y*2), str(y), fill="white")
        g.crop((0, 320, 1280, 720)).save(Path(grid) / f"{src.stem}.jpg")
    return f"{out.name} {out.stat().st_size // 1024} KB"

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--grid"); a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    if a.grid: Path(a.grid).mkdir(parents=True, exist_ok=True)
    srcs = sorted(SRC.rglob("*.jpg")) + sorted(SRC.rglob("*.png"))
    with ProcessPoolExecutor(4) as ex: print("\n".join(ex.map(build, srcs, [a.grid] * len(srcs))))
