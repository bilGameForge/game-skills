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

            # Verify interior cream pixels survived flood-fill, exterior background is transparent, and >48 colors kept
            verify = _run_python(
                """
import sys
import numpy as np
from PIL import Image
im = np.array(Image.open(sys.argv[1]).convert("RGBA"))
# Top-left corner outside spark must be transparent (exterior cream keyed out)
assert im[0, 0, 3] == 0, f"expected exterior transparent, got alpha={im[0,0,3]}"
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


if __name__ == "__main__":
    unittest.main()
