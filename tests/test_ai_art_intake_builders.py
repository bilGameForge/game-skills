import importlib.util
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = ROOT / "skills/art-2d/ai-art-intake/scripts"
INTAKE_SCRIPT = SCRIPTS_DIR / "intake.py"
SPRITES_SCRIPT = SCRIPTS_DIR / "build_sprites.py"
BG_SCRIPT = SCRIPTS_DIR / "build_backgrounds.py"


def _has_deps(*mods):
    return all(importlib.util.find_spec(m) is not None for m in mods)


def _run_python(code, *args, with_scipy=False):
    mods = ("PIL", "numpy", "scipy") if with_scipy else ("PIL", "numpy")
    if _has_deps(*mods):
        cmd = [sys.executable, "-c", code, *args]
    else:
        uv = shutil.which("uv")
        if not uv:
            raise unittest.SkipTest("Neither PIL/numpy/scipy nor uv is available")
        deps = ["--with", "pillow>=11", "--with", "numpy>=2"]
        if with_scipy:
            deps += ["--with", "scipy>=1.14"]
        cmd = [uv, "run", *deps, "python", "-c", code, *args]
    return subprocess.run(cmd, capture_output=True, text=True)


def _run_script(script, *args, with_scipy=False):
    mods = ("PIL", "numpy", "scipy") if with_scipy else ("PIL", "numpy")
    if _has_deps(*mods):
        cmd = [sys.executable, str(script), *args]
    else:
        uv = shutil.which("uv")
        if not uv:
            raise unittest.SkipTest("Neither PIL/numpy/scipy nor uv is available")
        cmd = [uv, "run", str(script), *args]
    return subprocess.run(cmd, capture_output=True, text=True)


SPRITE_FIXTURES = r"""
import sys
from pathlib import Path
from PIL import Image, ImageDraw

base = Path(sys.argv[1])
sheets = base / "raw-inputs/sorted/sprite-sheets"
sheets.mkdir(parents=True, exist_ok=True)

# 1. Solid cream-canvas (#E5DEC9) sheet with 2 figures that BOTH have interior cream (#E5DEC9) shields
#    and a tiny detached spark within bridge_radius=4, plus >60 unique colors to verify lossless HD mode.
cream = (229, 222, 201)
solid = Image.new("RGB", (320, 140), cream)
draw = ImageDraw.Draw(solid)
for idx, ox in enumerate((20, 180)):
    # Outer dark outline enclosing an interior cream patch
    draw.rectangle((ox, 20, ox + 90, 120), fill=(30 + idx * 20, 60, 140), outline=(24, 20, 18), width=4)
    # Multi-color gradient strip (>64 distinct colors across the sprite)
    for gy in range(26, 90):
        c = ((ox + gy * 3) % 240, (gy * 4) % 240, (120 + gy * 2) % 240)
        draw.line((ox + 6, gy, ox + 26, gy), fill=c)
    # Enclosed interior cream highlight (must survive border flood-fill!)
    draw.rectangle((ox + 34, 42, ox + 78, 86), fill=cream, outline=(24, 20, 18), width=3)
    # Detached spark 3px above head (bridged when bridge_radius >= 4)
    draw.rectangle((ox + 42, 14, ox + 48, 17), fill=(242, 125, 36))
solid.save(sheets / "hero_hd.png")

# 2. Transparent RGBA single-row 2-frame sheet with blue boots (no r > g + 4) for standard + puppet guard test
rgba = Image.new("RGBA", (260, 140), (0, 0, 0, 0))
rdraw = ImageDraw.Draw(rgba)
for ox in (20, 150):
    rdraw.rectangle((ox + 15, 20, ox + 65, 95), fill=(40, 120, 210, 255))
    rdraw.rectangle((ox + 20, 95, ox + 35, 130), fill=(30, 80, 220, 255))
    rdraw.rectangle((ox + 45, 95, ox + 60, 130), fill=(30, 80, 220, 255))
rgba.save(sheets / "hero_std.png")
"""


BG_FIXTURES = r"""
import math, sys
from pathlib import Path
import numpy as np
from PIL import Image

base = Path(sys.argv[1])
bg = base / "raw-inputs/sorted/backgrounds"
(bg / "act1").mkdir(parents=True, exist_ok=True)
(bg / "act2").mkdir(parents=True, exist_ok=True)

# 1. Seamless horizontally-periodic wave texture in .webp (act1/forest.webp)
w, h = 256, 128
xs = np.arange(w, dtype=np.float32)[None, :]
ys = np.arange(h, dtype=np.float32)[:, None]
r = 128.0 + 70.0 * np.sin(2.0 * math.pi * xs / w) + 0.0 * ys
g = 110.0 + 60.0 * np.cos(2.0 * math.pi * xs / w + ys * 0.05)
b = 140.0 + 50.0 * np.sin(4.0 * math.pi * xs / w) + 0.0 * ys
seamless_arr = np.clip(np.dstack([r, g, b]), 0, 255).astype(np.uint8)
Image.fromarray(seamless_arr, mode="RGB").save(bg / "act1/forest.webp", format="WEBP", lossless=True)

# 2. Same stem in a different subdir (act2/forest.png) — also seamless
seamless_arr2 = np.roll(seamless_arr, 64, axis=1)
Image.fromarray(seamless_arr2, mode="RGB").save(bg / "act2/forest.png", format="PNG")

# 3. Same dir, same stem, different extensions (act1/sky.jpg and act1/sky.webp)
Image.fromarray(seamless_arr, mode="RGB").save(bg / "act1/sky.jpg", format="JPEG", quality=95)
Image.fromarray(seamless_arr, mode="RGB").save(bg / "act1/sky.webp", format="WEBP", lossless=True)

# 4. Non-seamless tile in a separate dir for --check-seamless-x failure test
bad_dir = base / "bad-bg/raw-inputs/sorted/backgrounds"
bad_dir.mkdir(parents=True, exist_ok=True)
bad = np.zeros((128, 256, 3), dtype=np.uint8)
bad[:, :128] = (210, 35, 35)
bad[:, 128:] = (25, 45, 220)
Image.fromarray(bad, mode="RGB").save(bad_dir / "split_seam.png", format="PNG")
"""


class BuildSpritesTest(unittest.TestCase):
    def test_hd_floodfill_manifest_and_worker_errors(self):
        with tempfile.TemporaryDirectory() as d:
            repo = Path(d)
            build = _run_python(SPRITE_FIXTURES, str(repo))
            self.assertEqual(build.returncode, 0, build.stdout + build.stderr)

            cfg_path = repo / "tools/assets/sprites.json"
            cfg_path.parent.mkdir(parents=True, exist_ok=True)
            cfg_path.write_text(
                json.dumps(
                    {
                        "characters": {
                            "hero_hd": {
                                "name": "Hero HD",
                                "src": "sprite-sheets/hero_hd.png",
                                "height": 64,
                                "dilate": 2,
                                "rows": [["idle", 2, 6]],
                            },
                            "hero_std": {
                                "name": "Hero Std",
                                "src": "sprite-sheets/hero_std.png",
                                "height": 64,
                                "dilate": 2,
                                "rows": [["idle", 2, 6]],
                            },
                        },
                        "props": {},
                    }
                ),
                encoding="utf-8",
            )

            # 1. --hd with --bg-color #E5DEC9: preserves source resolution, lossless colors, interior cream, and manifest
            hd_out = repo / "out-hd"
            res = _run_script(
                SPRITES_SCRIPT,
                "--root", str(repo),
                "--config", str(cfg_path),
                "--out", str(hd_out),
                "--only", "hero_hd",
                "--hd",
                "--bg-color", "#E5DEC9",
                "--tolerance", "28",
                "--bridge-radius", "4",
                "--min-area", "500",
                "--workers", "2",
                with_scipy=True,
            )
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)

            manifest_path = hd_out / "hero_hd_manifest.json"
            self.assertTrue(manifest_path.is_file())
            manifest_text = manifest_path.read_text(encoding="utf-8")
            self.assertNotIn(str(repo.resolve()), manifest_text)
            self.assertNotRegex(manifest_text, r"/home/\w|/Users/\w")

            manifest = json.loads(manifest_text)
            self.assertEqual(manifest["mode"], "hd")
            self.assertEqual(manifest["filter_mode"], "Nearest")
            self.assertEqual(manifest["compression"], "Lossless")
            self.assertEqual(manifest["source_resolution"], {"w": 320, "h": 140})
            self.assertEqual(len(manifest["sprites"]), 2)

            s0 = manifest["sprites"][0]
            self.assertEqual(s0["file"], "hero_hd_00.png")
            # Full source height (from spark y=14 to bottom y=120 => h=107, w=91) preserved without downscale
            self.assertEqual(s0["region"]["w"], 91)
            self.assertEqual(s0["region"]["h"], 107)
            self.assertEqual(s0["pivot"], {"x": 45.5, "y": 107})

            # Verify interior cream pixels survived flood-fill, exterior background is zeroed (RGBA=0), and >48 colors kept
            verify = _run_python(
                """
import sys
import numpy as np
from PIL import Image
im = np.array(Image.open(sys.argv[1]).convert("RGBA"))
# Top-left corner outside spark must have all 4 channels zeroed (no RGB fringe halo)
assert tuple(int(v) for v in im[0, 0]) == (0, 0, 0, 0), f"expected exterior RGBA=(0,0,0,0), got {tuple(int(v) for v in im[0,0])}"
# Interior cream patch (offset in crop: y=42-14+10=38, x=34+10=44) must stay opaque cream
px = tuple(int(v) for v in im[38, 44])
assert px == (229, 222, 201, 255), f"interior cream lost: {px}"
# Lossless check: more than 48 unique RGB colors preserved
opaque_rgb = im[im[:, :, 3] > 0][:, :3]
unique_colors = len(np.unique(opaque_rgb.reshape(-1, 3), axis=0))
assert unique_colors > 48, f"expected >48 lossless colors, got {unique_colors}"
""",
                str(hd_out / "hero_hd_00.png"),
            )
            self.assertEqual(verify.returncode, 0, verify.stdout + verify.stderr)

            # 2. --bg-color auto also works in standard 16-bit mode
            std_out = repo / "out-std"
            res_std = _run_script(
                SPRITES_SCRIPT,
                "--root", str(repo),
                "--config", str(cfg_path),
                "--out", str(std_out),
                "--only", "hero_hd",
                "--bg-color", "auto",
                "--workers", "1",
                with_scipy=True,
            )
            self.assertEqual(res_std.returncode, 0, res_std.stdout + res_std.stderr)
            self.assertTrue((std_out / "hero_hd.png").is_file())
            self.assertTrue((std_out / "sprites.json").is_file())

            # 3. Worker error handling: asking for 5 figures when only 2 exist returns structured error cleanly
            bad_cfg = repo / "tools/assets/bad_sprites.json"
            bad_cfg.write_text(
                json.dumps(
                    {
                        "characters": {
                            "bad_hero": {
                                "name": "Bad Hero",
                                "src": "sprite-sheets/hero_std.png",
                                "height": 64,
                                "dilate": 2,
                                "rows": [["idle", 5, 6]],
                            }
                        },
                        "props": {},
                    }
                ),
                encoding="utf-8",
            )
            res_err = _run_script(
                SPRITES_SCRIPT,
                "--root", str(repo),
                "--config", str(bad_cfg),
                "--out", str(repo / "out-err"),
                "--workers", "2",
                with_scipy=True,
            )
            self.assertNotEqual(res_err.returncode, 0)
            self.assertIn("found 2 figures, need 5", res_err.stderr)
            self.assertNotIn("BrokenProcessPool", res_err.stderr)

            # 4. puppet() guard when boots mask has no brown/red pixels (and when completely transparent)
            puppet_check = _run_python(
                f"""
import sys, numpy as np
sys.path.insert(0, {str(SCRIPTS_DIR)!r})
import build_sprites
# Blue-only figure (no r > g + 4)
stand = np.zeros((40, 24, 4), dtype=np.uint8)
stand[4:38, 6:18] = (20, 80, 220, 255)
idle, walk = build_sprites.puppet(stand, stand)
assert len(idle) == 4 and len(walk) == 6
# Completely transparent lower region (empty boots fallback)
empty_lower = np.zeros((40, 24, 4), dtype=np.uint8)
empty_lower[4:20, 6:18] = (20, 80, 220, 255)
idle2, walk2 = build_sprites.puppet(empty_lower, empty_lower)
assert len(idle2) == 4 and len(walk2) == 6
# Docstring must not mention game-specific names
assert "St Patrick" not in (build_sprites.puppet.__doc__ or "")
""",
                with_scipy=True,
            )
            self.assertEqual(puppet_check.returncode, 0, puppet_check.stdout + puppet_check.stderr)

    def test_transparent_auto_bg_preserves_dark_outlines(self):
        with tempfile.TemporaryDirectory() as d:
            repo = Path(d)
            mk = _run_python(
                """
import sys
from pathlib import Path
from PIL import Image, ImageDraw

sheets = Path(sys.argv[1]) / "raw-inputs/sorted/sprite-sheets"
sheets.mkdir(parents=True, exist_ok=True)
im = Image.new("RGBA", (220, 100), (0, 0, 0, 0))
draw = ImageDraw.Draw(im)
for ox in (20, 120):
    # Pure black outline touching transparent (0,0,0,0) exterior
    draw.rectangle((ox, 15, ox + 60, 85), fill=(180, 70, 50, 255), outline=(0, 0, 0, 255), width=5)
im.save(sheets / "dark_outline.png")
""",
                str(repo),
            )
            self.assertEqual(mk.returncode, 0, mk.stdout + mk.stderr)

            cfg_path = repo / "tools/assets/sprites.json"
            cfg_path.parent.mkdir(parents=True, exist_ok=True)
            cfg_path.write_text(
                json.dumps(
                    {
                        "characters": {
                            "knight": {
                                "name": "Knight",
                                "src": "sprite-sheets/dark_outline.png",
                                "height": 48,
                                "rows": [["idle", 2, 6]],
                            }
                        },
                        "props": {},
                    }
                ),
                encoding="utf-8",
            )

            hd_out = repo / "out-hd"
            res = _run_script(
                SPRITES_SCRIPT,
                "--root", str(repo),
                "--config", str(cfg_path),
                "--out", str(hd_out),
                "--hd",
                "--bg-color", "auto",
                "--min-area", "500",
                "--workers", "1",
                with_scipy=True,
            )
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)

            check = _run_python(
                """
import sys, numpy as np
from PIL import Image
im = np.array(Image.open(sys.argv[1]).convert("RGBA"))
assert im.shape[:2] == (71, 61), f"outline eroded, shape={im.shape}"
assert tuple(int(v) for v in im[0, 0]) == (0, 0, 0, 255), f"black outline lost: {tuple(int(v) for v in im[0,0])}"
""",
                str(hd_out / "dark_outline_00.png"),
            )
            self.assertEqual(check.returncode, 0, check.stdout + check.stderr)

    def test_hd_row_clustering_min_area_masking_and_stem_disambiguation(self):
        with tempfile.TemporaryDirectory() as d:
            repo = Path(d)
            mk = _run_python(
                """
import sys
from pathlib import Path
from PIL import Image, ImageDraw

sheets = Path(sys.argv[1]) / "raw-inputs/sorted/sprite-sheets"
(sheets / "act1").mkdir(parents=True, exist_ok=True)
(sheets / "act2").mkdir(parents=True, exist_ok=True)

# 1. Row-boundary sheet: row 1 straddles y0=46 and y0=52 (would split under y0 // 48)
#    plus a tiny 5x5 speck whose dilated bbox with bridge_radius=12 would exceed min_area=400.
row_im = Image.new("RGBA", (300, 230), (0, 0, 0, 0))
d1 = ImageDraw.Draw(row_im)
d1.rectangle((140, 46, 199, 105), fill=(200, 40, 40, 255))   # row 1 right (y0=46, x0=140)
d1.rectangle((20, 52, 79, 111), fill=(40, 200, 40, 255))     # row 1 left  (y0=52, x0=20)
d1.rectangle((140, 140, 199, 199), fill=(40, 40, 200, 255))  # row 2 right (y0=140, x0=140)
d1.rectangle((20, 145, 79, 204), fill=(200, 200, 40, 255))   # row 2 left  (y0=145, x0=20)
d1.rectangle((260, 10, 264, 14), fill=(255, 255, 255, 255))  # 5x5 speck (trimmed area=25 < 400)
row_im.save(sheets / "rows_test.png")

# 2. Overlapping bounding boxes of two L-shaped sprites (distinct connected components)
ov = Image.new("RGBA", (140, 140), (0, 0, 0, 0))
d2 = ImageDraw.Draw(ov)
# Component A (red): top-left L
d2.rectangle((10, 10, 80, 30), fill=(220, 30, 30, 255))
d2.rectangle((10, 10, 30, 80), fill=(220, 30, 30, 255))
# Component B (blue): bottom-right L nestled inside A's bbox without touching A
d2.rectangle((45, 45, 115, 65), fill=(30, 30, 220, 255))
d2.rectangle((95, 45, 115, 115), fill=(30, 30, 220, 255))
ov.save(sheets / "overlap_l.png")

# 3. Duplicate stem sheets in different subdirs
for sub, col in (("act1", (180, 60, 60, 255)), ("act2", (60, 180, 60, 255))):
    dup = Image.new("RGBA", (100, 100), (0, 0, 0, 0))
    ImageDraw.Draw(dup).rectangle((10, 10, 89, 89), fill=col)
    dup.save(sheets / sub / "dup.png")
""",
                str(repo),
            )
            self.assertEqual(mk.returncode, 0, mk.stdout + mk.stderr)

            cfg_path = repo / "tools/assets/sprites.json"
            cfg_path.parent.mkdir(parents=True, exist_ok=True)
            cfg_path.write_text(
                json.dumps(
                    {
                        "characters": {
                            "rows_char": {"name": "Rows", "src": "sprite-sheets/rows_test.png"},
                            "overlap_char": {"name": "Overlap", "src": "sprite-sheets/overlap_l.png"},
                            "dup_a": {"name": "Dup A", "src": "sprite-sheets/act1/dup.png"},
                            "dup_b": {"name": "Dup B", "src": "sprite-sheets/act2/dup.png"},
                        },
                        "props": {},
                    }
                ),
                encoding="utf-8",
            )

            # Row clustering + trimmed min_area (bridge_radius=12 would inflate 5x5 speck past min_area=400 if checked on bridged)
            out_rows = repo / "out-rows"
            r1 = _run_script(
                SPRITES_SCRIPT,
                "--root", str(repo),
                "--config", str(cfg_path),
                "--out", str(out_rows),
                "--only", "rows_char",
                "--hd",
                "--bridge-radius", "12",
                "--min-area", "400",
                "--workers", "1",
                with_scipy=True,
            )
            self.assertEqual(r1.returncode, 0, r1.stdout + r1.stderr)
            man = json.loads((out_rows / "rows_test_manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(len(man["sprites"]), 4, "5x5 speck must be filtered out on trimmed area")
            xs_ys = [(s["region"]["x"], s["region"]["y"]) for s in man["sprites"]]
            # Row 1: left (x=20,y=52) BEFORE right (x=140,y=46); Row 2: left (x=20,y=145) BEFORE right (x=140,y=140)
            self.assertEqual(xs_ys, [(20, 52), (140, 46), (20, 145), (140, 140)])

            # Connected-component crop masking (bridge_radius=0)
            out_ov = repo / "out-ov"
            r2 = _run_script(
                SPRITES_SCRIPT,
                "--root", str(repo),
                "--config", str(cfg_path),
                "--out", str(out_ov),
                "--only", "overlap_char",
                "--hd",
                "--bridge-radius", "0",
                "--min-area", "400",
                "--workers", "1",
                with_scipy=True,
            )
            self.assertEqual(r2.returncode, 0, r2.stdout + r2.stderr)
            ov_check = _run_python(
                """
import sys, numpy as np
from PIL import Image
crop_a = np.array(Image.open(sys.argv[1]).convert("RGBA"))
crop_b = np.array(Image.open(sys.argv[2]).convert("RGBA"))
# Crop A (red L) must contain zero blue pixels from component B
opaque_a = crop_a[crop_a[:, :, 3] > 0]
assert (opaque_a[:, 2] < 100).all(), "foreign blue pixels leaked into red component crop"
# Crop B (blue L) must contain zero red pixels from component A
opaque_b = crop_b[crop_b[:, :, 3] > 0]
assert (opaque_b[:, 0] < 100).all(), "foreign red pixels leaked into blue component crop"
""",
                str(out_ov / "overlap_l_00.png"),
                str(out_ov / "overlap_l_01.png"),
            )
            self.assertEqual(ov_check.returncode, 0, ov_check.stdout + ov_check.stderr)

            # Duplicate src_path.stem disambiguation
            out_dup = repo / "out-dup"
            r3 = _run_script(
                SPRITES_SCRIPT,
                "--root", str(repo),
                "--config", str(cfg_path),
                "--out", str(out_dup),
                "--only", "dup_a,dup_b",
                "--hd",
                "--min-area", "400",
                "--workers", "2",
                with_scipy=True,
            )
            self.assertEqual(r3.returncode, 0, r3.stdout + r3.stderr)
            sprites_man = json.loads((out_dup / "sprites.json").read_text(encoding="utf-8"))
            m_a = sprites_man["characters"]["dup_a"]["manifest"]
            m_b = sprites_man["characters"]["dup_b"]["manifest"]
            self.assertNotEqual(m_a, m_b)
            self.assertTrue((out_dup / m_a).is_file())
            self.assertTrue((out_dup / m_b).is_file())
            s_a = json.loads((out_dup / m_a).read_text(encoding="utf-8"))["sprites"][0]["file"]
            s_b = json.loads((out_dup / m_b).read_text(encoding="utf-8"))["sprites"][0]["file"]
            self.assertNotEqual(s_a, s_b)
            self.assertTrue((out_dup / s_a).is_file())
            self.assertTrue((out_dup / s_b).is_file())

    def test_corrupt_sprites_json_config_and_manifest(self):
        with tempfile.TemporaryDirectory() as d:
            repo = Path(d)
            cfg_path = repo / "tools/assets/sprites.json"
            cfg_path.parent.mkdir(parents=True, exist_ok=True)
            out_dir = repo / "out"

            for bad_cfg in ("{bad json", "[]", '{"wrong": 123}', '{"characters": [], "props": {}}'):
                cfg_path.write_text(bad_cfg, encoding="utf-8")
                res = _run_script(
                    SPRITES_SCRIPT,
                    "--root", str(repo),
                    "--config", str(cfg_path),
                    "--out", str(out_dir),
                    "--workers", "1",
                    with_scipy=True,
                )
                self.assertNotEqual(res.returncode, 0, f"expected failure for cfg={bad_cfg}")
                self.assertIn("ERROR:", res.stderr)
                self.assertNotIn("Traceback", res.stderr)

            # Valid config, corrupt existing output sprites.json manifest
            cfg_path.write_text('{"characters": {}, "props": {}}', encoding="utf-8")
            out_dir.mkdir(parents=True, exist_ok=True)
            for bad_man in ("{corrupt", "[]", '{"characters": "bad", "props": {}}', '{"characters": {}}'):
                (out_dir / "sprites.json").write_text(bad_man, encoding="utf-8")
                res = _run_script(
                    SPRITES_SCRIPT,
                    "--root", str(repo),
                    "--config", str(cfg_path),
                    "--out", str(out_dir),
                    "--workers", "1",
                    with_scipy=True,
                )
                self.assertNotEqual(res.returncode, 0, f"expected failure for manifest={bad_man}")
                self.assertIn("ERROR:", res.stderr)
                self.assertNotIn("Traceback", res.stderr)

    def test_props_standard_and_hd_build_and_default_dilate(self):
        with tempfile.TemporaryDirectory() as d:
            repo = Path(d)
            mk = _run_python(
                """
import sys
from pathlib import Path
from PIL import Image, ImageDraw

props_dir = Path(sys.argv[1]) / "raw-inputs/sorted/props"
props_dir.mkdir(parents=True, exist_ok=True)
# Two props separated by 6px (3px in half-res). dilate=0 keeps them separate; bridge_radius=4 would merge them!
im = Image.new("RGBA", (180, 100), (0, 0, 0, 0))
draw = ImageDraw.Draw(im)
draw.rectangle((10, 15, 79, 85), fill=(180, 90, 40, 255))
draw.rectangle((86, 20, 155, 85), fill=(50, 130, 190, 255))
im.save(props_dir / "crates.png")
""",
                str(repo),
            )
            self.assertEqual(mk.returncode, 0, mk.stdout + mk.stderr)

            cfg_path = repo / "tools/assets/sprites.json"
            cfg_path.parent.mkdir(parents=True, exist_ok=True)
            cfg_path.write_text(
                json.dumps(
                    {
                        "characters": {},
                        "props": {
                            "crates": {
                                "src": "props/crates.png",
                                "count": 2,
                                "names": ["wood", "iron"],
                                "scale": 0.5,
                            }
                        },
                    }
                ),
                encoding="utf-8",
            )

            # 1. Standard mode props (omitting dilate must default to 0, NOT bridge_radius=4)
            std_sprites_out = repo / "assets/game/sprites"
            res_std = _run_script(
                SPRITES_SCRIPT,
                "--root", str(repo),
                "--config", str(cfg_path),
                "--out", str(std_sprites_out),
                "--workers", "1",
                with_scipy=True,
            )
            self.assertEqual(res_std.returncode, 0, res_std.stdout + res_std.stderr)
            props_out = repo / "assets/game/props"
            self.assertTrue((props_out / "crates-wood.png").is_file())
            self.assertTrue((props_out / "crates-iron.png").is_file())
            std_man = json.loads((std_sprites_out / "sprites.json").read_text(encoding="utf-8"))
            self.assertIn("crates-wood", std_man["props"])
            self.assertIn("crates-iron", std_man["props"])

            # 2. --hd mode props
            hd_sprites_out = repo / "hd/sprites"
            res_hd = _run_script(
                SPRITES_SCRIPT,
                "--root", str(repo),
                "--config", str(cfg_path),
                "--out", str(hd_sprites_out),
                "--hd",
                "--bridge-radius", "0",
                "--min-area", "500",
                "--workers", "1",
                with_scipy=True,
            )
            self.assertEqual(res_hd.returncode, 0, res_hd.stdout + res_hd.stderr)
            hd_props_out = repo / "hd/props"
            self.assertTrue((hd_props_out / "crates_manifest.json").is_file())
            self.assertTrue((hd_props_out / "crates_00.png").is_file())
            self.assertTrue((hd_props_out / "crates_01.png").is_file())
            hd_man = json.loads((hd_sprites_out / "sprites.json").read_text(encoding="utf-8"))
            self.assertEqual(hd_man["props"]["crates"]["mode"], "hd")
            self.assertEqual(hd_man["props"]["crates"]["count"], 2)


class BuildBackgroundsTest(unittest.TestCase):
    def test_webp_custom_dims_subdir_collisions_hd_and_seamless_check(self):
        with tempfile.TemporaryDirectory() as d:
            repo = Path(d)
            build = _run_python(BG_FIXTURES, str(repo))
            self.assertEqual(build.returncode, 0, build.stdout + build.stderr)

            # 1. Custom odd dimensions (321x181) + .webp + subdir & ext collision safety + seamless pass
            out_custom = repo / "out-custom"
            res = _run_script(
                BG_SCRIPT,
                "--root", str(repo),
                "--out", str(out_custom),
                "--width", "321",
                "--height", "181",
                "--check-seamless-x",
                "--seam-tolerance", "28",
                "--workers", "2",
            )
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            expected_files = [
                out_custom / "act1/forest.png",
                out_custom / "act2/forest.png",
                out_custom / "act1/sky_jpg.png",
                out_custom / "act1/sky_webp.png",
            ]
            for f in expected_files:
                self.assertTrue(f.is_file(), f"missing {f}")

            dim_check = _run_python(
                """
import sys
from PIL import Image
for p in sys.argv[1:]:
    with Image.open(p) as im:
        assert im.size == (321, 181), f"{p}: expected (321, 181), got {im.size}"
""",
                *[str(f) for f in expected_files],
            )
            self.assertEqual(dim_check.returncode, 0, dim_check.stdout + dim_check.stderr)

            # 2. --hd preserves native 256x128 dimensions without 128-color quantization
            out_hd = repo / "out-hd"
            res_hd = _run_script(
                BG_SCRIPT,
                "--root", str(repo),
                "--out", str(out_hd),
                "--hd",
                "--check-seamless-x",
                "--workers", "1",
            )
            self.assertEqual(res_hd.returncode, 0, res_hd.stdout + res_hd.stderr)
            hd_check = _run_python(
                """
import sys
from PIL import Image
with Image.open(sys.argv[1]) as im:
    assert im.size == (256, 128), f"expected (256, 128), got {im.size}"
    assert im.mode == "RGB", f"expected RGB lossless, got {im.mode}"
""",
                str(out_hd / "act1/forest.png"),
            )
            self.assertEqual(hd_check.returncode, 0, hd_check.stdout + hd_check.stderr)

            # 3. --check-seamless-x fails non-zero with JSON report when a tile has a bad horizontal seam
            res_bad = _run_script(
                BG_SCRIPT,
                "--root", str(repo / "bad-bg"),
                "--out", str(repo / "out-bad"),
                "--hd",
                "--check-seamless-x",
                "--seam-tolerance", "28",
                "--workers", "1",
            )
            self.assertNotEqual(res_bad.returncode, 0)
            report = json.loads(res_bad.stderr)
            self.assertEqual(len(report["seamless_x_failed"]), 1)
            failed_entry = report["seamless_x_failed"][0]
            self.assertEqual(failed_entry["file"], "split_seam.png")
            self.assertFalse(failed_entry["seamless"])
            self.assertGreater(failed_entry["seam_mae"], failed_entry["threshold"])

    def test_collision_fallback_and_dimension_validation(self):
        with tempfile.TemporaryDirectory() as d:
            repo = Path(d)
            mk = _run_python(
                """
import sys
from pathlib import Path
from PIL import Image

bg = Path(sys.argv[1]) / "raw-inputs/sorted/backgrounds/act1"
bg.mkdir(parents=True, exist_ok=True)
im = Image.new("RGB", (32, 16), (90, 120, 150))
im.save(bg / "sky.jpg", format="JPEG")
im.save(bg / "sky.webp", format="WEBP", lossless=True)
im.save(bg / "sky_jpg.png", format="PNG")
im.save(bg / "Sky.jpg", format="JPEG")
""",
                str(repo),
            )
            self.assertEqual(mk.returncode, 0, mk.stdout + mk.stderr)

            # 1. Collision-safe output planning (case-insensitive + secondary suffix collision)
            out_dir = repo / "out-col"
            res = _run_script(
                BG_SCRIPT,
                "--root", str(repo),
                "--out", str(out_dir),
                "--hd",
                "--workers", "1",
            )
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            built = sorted(p.relative_to(out_dir).as_posix() for p in out_dir.rglob("*.png"))
            self.assertEqual(len(built), 4, f"expected 4 distinct outputs, got {built}")
            self.assertEqual(len({p.lower() for p in built}), 4, f"case-insensitive collision in {built}")

            # 2. Invalid dimensions must fail cleanly
            for bad_args in (
                ("--width", "0"),
                ("--width", "-8"),
                ("--height", "0"),
                ("--height", "-4"),
                ("--width", "1", "--check-seamless-x"),
            ):
                bad = _run_script(
                    BG_SCRIPT,
                    "--root", str(repo),
                    "--out", str(repo / "out-bad-dims"),
                    *bad_args,
                    "--workers", "1",
                )
                self.assertNotEqual(bad.returncode, 0, f"expected failure for {bad_args}")
                self.assertNotIn("Traceback", bad.stderr)


class IntakeHardeningTest(unittest.TestCase):
    def test_custom_index_colocated_md_corrupt_index_and_path_traversal(self):
        with tempfile.TemporaryDirectory() as d:
            repo = Path(d)
            inbox = repo / "raw-inputs/to-sort"
            inbox.mkdir(parents=True, exist_ok=True)
            rules_path = repo / "tools/assets/sort-rules.json"
            rules_path.parent.mkdir(parents=True, exist_ok=True)

            # Create a tiny valid PNG
            mk = _run_python(
                "import sys; from PIL import Image; Image.new('RGB', (32, 32), (100, 150, 200)).save(sys.argv[1])",
                str(inbox / "sprite-hero.png"),
            )
            self.assertEqual(mk.returncode, 0, mk.stdout + mk.stderr)

            # 1. Path traversal in sort-rules.json MUST be refused cleanly
            for bad_rule in (
                {"match": "^sprite-(.+)", "to": "../../escape", "name": "\\1"},
                {"match": "^sprite-(.+)", "to": "sprites", "name": "../../escape"},
                {"match": "^sprite-(.+)", "to": "/etc", "name": "\\1"},
            ):
                rules_path.write_text(json.dumps({"rules": [bad_rule]}), encoding="utf-8")
                trav = _run_script(INTAKE_SCRIPT, "--apply", "--root", str(repo), "--rules", str(rules_path))
                self.assertNotEqual(trav.returncode, 0)
                self.assertIn("path traversal", trav.stderr)
                self.assertTrue((inbox / "sprite-hero.png").is_file())

            # 2. Corrupt/malformed index.json MUST be refused cleanly
            rules_path.write_text(
                json.dumps({"rules": [{"match": "^sprite-(.+)", "to": "sprites", "name": "\\1"}]}),
                encoding="utf-8",
            )
            custom_index = repo / "docs/catalog/custom-index.json"
            custom_index.parent.mkdir(parents=True, exist_ok=True)
            custom_index.write_text("{not valid json", encoding="utf-8")
            corrupt = _run_script(
                INTAKE_SCRIPT,
                "--root", str(repo),
                "--rules", str(rules_path),
                "--index", str(custom_index),
            )
            self.assertNotEqual(corrupt.returncode, 0)
            self.assertIn("malformed index JSON", corrupt.stderr)

            # Schema-corrupt index.json (valid JSON but missing 'assets' list)
            custom_index.write_text('{"wrong": 123}', encoding="utf-8")
            corrupt2 = _run_script(
                INTAKE_SCRIPT,
                "--root", str(repo),
                "--rules", str(rules_path),
                "--index", str(custom_index),
            )
            self.assertNotEqual(corrupt2.returncode, 0)
            self.assertIn("malformed index JSON", corrupt2.stderr)
            custom_index.unlink()

            # 3. Valid --index writes INDEX.md beside custom_index (NOT at root/assets/INDEX.md)
            ok = _run_script(
                INTAKE_SCRIPT,
                "--apply",
                "--root", str(repo),
                "--rules", str(rules_path),
                "--index", str(custom_index),
            )
            self.assertEqual(ok.returncode, 0, ok.stdout + ok.stderr)
            self.assertTrue(custom_index.is_file())
            colocated_md = custom_index.with_name("INDEX.md")
            self.assertTrue(colocated_md.is_file())
            self.assertFalse((repo / "assets/INDEX.md").exists())
            md_text = colocated_md.read_text(encoding="utf-8")
            self.assertIn("[custom-index.json](custom-index.json)", md_text)
            self.assertIn("../../raw-inputs/sorted/sprites/hero.png", md_text)
            self.assertNotIn(str(repo.resolve()), md_text)
            self.assertNotRegex(md_text, r"/home/\w|/Users/\w")

            # 4. Non-greedy markdown image regex does not swallow across preceding bracketed text or broken tags
            regex_check = _run_python(
                f"""
import sys
from pathlib import Path
sys.path.insert(0, {str(SCRIPTS_DIR)!r})
import intake
chats = Path({str(repo / "chat-regex-test")!r})
chats.mkdir(parents=True, exist_ok=True)
(chats / "sample.md").write_text(
    "## 👤 You\\n\\nYou said Draw [two] icons\\n\\n---\\n\\n"
    "## 🤖 Gemini\\n\\n"
    "![not an image](other.txt) and ![first prompt, AI generated](images/image-1.webp)\\n"
    "![second prompt, AI generated](images/image-2.png)\\n",
    encoding="utf-8",
)
imgs = intake.read_chats(chats)
assert [i["image"] for i in imgs] == ["image-1.webp", "image-2.png"], imgs
assert [i["prompt"] for i in imgs] == ["first prompt", "second prompt"], imgs
"""
            )
            self.assertEqual(regex_check.returncode, 0, regex_check.stdout + regex_check.stderr)

    def test_malformed_sort_rules_refused(self):
        with tempfile.TemporaryDirectory() as d:
            repo = Path(d)
            inbox = repo / "raw-inputs/to-sort"
            inbox.mkdir(parents=True, exist_ok=True)
            rules_path = repo / "tools/assets/sort-rules.json"
            rules_path.parent.mkdir(parents=True, exist_ok=True)

            mk = _run_python(
                "import sys; from PIL import Image; Image.new('RGB', (16, 16), (80, 90, 100)).save(sys.argv[1])",
                str(inbox / "sprite-hero.png"),
            )
            self.assertEqual(mk.returncode, 0, mk.stdout + mk.stderr)

            bad_payloads = (
                "{not valid json",
                json.dumps({"rules": ["not-a-dict"]}),
                json.dumps({"rules": [{"match": "^sprite-(.+)"}]}),
                json.dumps({"rules": [{"match": 123, "to": "sprites", "name": "hero"}]}),
                json.dumps({"rules": [{"match": "[unclosed", "to": "sprites", "name": "hero"}]}),
                json.dumps({"rules": [{"match": "^sprite-(.+)", "to": "sprites", "name": "\\9"}]}),
            )
            for payload in bad_payloads:
                rules_path.write_text(payload, encoding="utf-8")
                res = _run_script(INTAKE_SCRIPT, "--root", str(repo), "--rules", str(rules_path))
                self.assertNotEqual(res.returncode, 0, f"expected refusal for {payload}")
                self.assertIn("REFUSED, malformed rules JSON", res.stderr)
                self.assertNotIn("Traceback", res.stderr)


if __name__ == "__main__":
    unittest.main()
