# /// script
# requires-python = ">=3.11"
# dependencies = ["pillow>=11", "numpy>=2"]
# ///
"""Turn backdrop paintings into runtime PNGs (640x360 128-colour by default, or lossless --hd).

  uv run tools/assets/build_backgrounds.py [--grid DIR] [--width W --height H] [--hd] [--check-seamless-x]
"""
import argparse, json, math, sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[2]
SRC, OUT = ROOT / "raw-inputs/sorted/backgrounds", ROOT / "assets/game/backgrounds"
EXT = {".jpg", ".jpeg", ".png", ".webp"}
BAYER = (np.array([[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]]) + .5) / 16 - .5


def verify_seamless_horizontal(img, tolerance=28.0):
    """Verify horizontal wrap-around continuity between column W-1 and column 0 using P95-envelope MAE."""
    if isinstance(img, (str, Path)):
        with Image.open(img) as opened:
            pil_img = opened.convert("RGB")
    else:
        pil_img = img.convert("RGB")

    arr = np.asarray(pil_img, dtype=np.float32)
    h, w, _ = arr.shape
    if w < 2:
        raise ValueError("Image width must be at least 2 pixels to verify horizontal seam")

    seam_abs = np.abs(arr[:, 0, :] - arr[:, -1, :])
    seam_mae = float(np.mean(seam_abs))
    max_channel_diff = float(np.max(seam_abs))

    col_diffs = np.mean(np.abs(arr[:, 1:, :] - arr[:, :-1, :]), axis=(0, 2))
    interior_mae = float(np.mean(col_diffs))
    interior_p95_mae = float(np.percentile(col_diffs, 95))

    threshold = max(float(tolerance), interior_p95_mae * 1.15)
    is_seamless = seam_mae <= threshold

    return {
        "seamless": bool(is_seamless),
        "width": int(w),
        "height": int(h),
        "seam_mae": round(seam_mae, 3),
        "interior_mae": round(interior_mae, 3),
        "interior_p95_mae": round(interior_p95_mae, 3),
        "threshold": round(threshold, 3),
        "max_channel_diff": round(max_channel_diff, 3),
        "tolerance": float(tolerance),
    }


def plan_outputs(srcs, src_dir):
    """Map each source file to a case-insensitively collision-free relative output path under out_dir."""
    base_rels = [s.relative_to(src_dir).with_suffix(".png") for s in srcs]
    counts = Counter(rel.as_posix().lower() for rel in base_rels)
    seen = set()
    planned = []
    for src, rel in zip(srcs, base_rels):
        key = rel.as_posix().lower()
        cand = rel
        if counts[key] > 1 or key in seen:
            ext_tag = src.suffix.lstrip(".").lower()
            cand = rel.with_name(f"{rel.stem}_{ext_tag}.png")
        if cand.as_posix().lower() in seen:
            n = 2
            base_stem = cand.stem
            while True:
                alt = cand.with_name(f"{base_stem}_{n}.png")
                if alt.as_posix().lower() not in seen:
                    cand = alt
                    break
                n += 1
        seen.add(cand.as_posix().lower())
        planned.append((src, cand))
    return planned


def build(src, rel_out, out_dir, grid_dir=None, width=None, height=None, hd=False, check_seamless_x=False, seam_tolerance=28.0):
    with Image.open(src) as opened:
        if hd:
            im = opened.convert("RGBA") if ("A" in opened.getbands() or "transparency" in opened.info) else opened.convert("RGB")
            if width is not None or height is not None:
                target_w = width if width is not None else im.width
                target_h = height if height is not None else im.height
                im = im.resize((target_w, target_h), Image.BOX)
        else:
            target_w = 640 if width is None else width
            target_h = 360 if height is None else height
            im = opened.convert("RGB").resize((target_w, target_h), Image.BOX)
            bayer_tile = np.tile(BAYER, (math.ceil(target_h / 4), math.ceil(target_w / 4)))[:target_h, :target_w]
            a = np.asarray(im, np.float32) + bayer_tile[..., None] * 6  # light ordered dither hides sky banding
            im = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8)).quantize(
                128, Image.MEDIANCUT, kmeans=1, dither=Image.Dither.NONE
            )

    out = out_dir / rel_out
    out.parent.mkdir(parents=True, exist_ok=True)
    im.save(out, format="PNG", optimize=True)

    if grid_dir:
        gw, gh = im.width * 2, im.height * 2
        g = im.convert("RGB").resize((gw, gh), Image.NEAREST)
        d = ImageDraw.Draw(g)
        for x in range(0, im.width, 40):
            d.line([(x * 2, 0), (x * 2, gh)], fill="yellow" if x % 80 == 0 else "#776")
            d.text((x * 2 + 2, im.height + 2), str(x), fill="white")
        start_y = max(0, (im.height * 4) // 9)
        for y in range(start_y, im.height, 20):
            d.line([(0, y * 2), (gw, y * 2)], fill="red")
            d.text((2, y * 2), str(y), fill="white")
        grid_out = (Path(grid_dir) / rel_out).with_suffix(".jpg")
        grid_out.parent.mkdir(parents=True, exist_ok=True)
        crop_top = min(gh - 1, max(0, int(gh * 4 / 9)))
        g.crop((0, crop_top, gw, gh)).save(grid_out)

    seamless_report = None
    if check_seamless_x:
        seamless_report = {"file": rel_out.as_posix(), **verify_seamless_horizontal(im, tolerance=seam_tolerance)}

    summary = f"{rel_out.as_posix()} {out.stat().st_size // 1024} KB"
    if seamless_report is not None:
        status = "OK" if seamless_report["seamless"] else "FAIL"
        summary += f" [seamless-x={status} seam_mae={seamless_report['seam_mae']} threshold={seamless_report['threshold']}]"
    return summary, seamless_report


def _build_task(args_tuple):
    return build(*args_tuple)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", type=Path, default=ROOT, help="repo root (defaults to script's parents[2])")
    ap.add_argument("--out", type=Path, default=None, help="output directory (defaults to <root>/assets/game/backgrounds)")
    ap.add_argument("--grid", type=Path, default=None, help="also write coordinate grid copies into this directory")
    ap.add_argument("--width", type=int, default=None, help="output width in pixels (default 640, or native in --hd)")
    ap.add_argument("--height", type=int, default=None, help="output height in pixels (default 360, or native in --hd)")
    ap.add_argument("--hd", action="store_true", help="preserve source resolution and lossless colours (no 128-colour quantize)")
    ap.add_argument("--check-seamless-x", action="store_true", help="verify horizontal wrap continuity and fail non-zero if any tile fails")
    ap.add_argument("--seam-tolerance", type=float, default=28.0, help="base horizontal seam MAE tolerance for --check-seamless-x")
    ap.add_argument("--workers", type=int, default=4, help="parallel worker processes")
    a = ap.parse_args(argv)

    if a.width is not None and a.width <= 0:
        ap.error("--width must be > 0")
    if a.height is not None and a.height <= 0:
        ap.error("--height must be > 0")
    if a.check_seamless_x and a.width is not None and a.width < 2:
        ap.error("--width must be >= 2 when --check-seamless-x is enabled")

    root = a.root.resolve()
    src_dir = root / "raw-inputs/sorted/backgrounds"
    out_dir = a.out.resolve() if a.out else (root / "assets/game/backgrounds")
    out_dir.mkdir(parents=True, exist_ok=True)
    if a.grid:
        a.grid.mkdir(parents=True, exist_ok=True)

    if not src_dir.exists():
        print("no source backgrounds found")
        return

    srcs = sorted(
        (p for p in src_dir.rglob("*") if p.is_file() and p.suffix.lower() in EXT),
        key=lambda p: p.relative_to(src_dir).as_posix(),
    )
    if not srcs:
        print("no source backgrounds found")
        return

    planned = plan_outputs(srcs, src_dir)
    tasks = [
        (src, rel_out, out_dir, a.grid, a.width, a.height, a.hd, a.check_seamless_x, a.seam_tolerance)
        for src, rel_out in planned
    ]

    if a.workers <= 1:
        results = [_build_task(t) for t in tasks]
    else:
        with ProcessPoolExecutor(a.workers) as ex:
            results = list(ex.map(_build_task, tasks))

    print("\n".join(summary for summary, _ in results))

    if a.check_seamless_x:
        reports = [rep for _, rep in results if rep is not None]
        failed = [rep for rep in reports if not rep["seamless"]]
        if failed:
            print(json.dumps({"seamless_x_failed": failed, "checked": reports}, indent=2), file=sys.stderr)
            sys.exit(1)


if __name__ == "__main__":
    main()
