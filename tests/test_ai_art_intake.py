import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
INTAKE_SCRIPT = ROOT / "skills/art-2d/ai-art-intake/scripts/intake.py"


def _has_image_deps():
    return (
        importlib.util.find_spec("PIL") is not None
        and importlib.util.find_spec("numpy") is not None
    )


def _run_python_with_deps(code, *args):
    if _has_image_deps():
        cmd = [sys.executable, "-c", code, *args]
    else:
        uv = shutil.which("uv")
        if not uv:
            raise unittest.SkipTest("Neither PIL/numpy nor uv is available")
        cmd = [uv, "run", "--with", "pillow>=11", "--with", "numpy>=2", "python", "-c", code, *args]
    return subprocess.run(cmd, capture_output=True, text=True)


def _run_intake(*args):
    if _has_image_deps():
        cmd = [sys.executable, str(INTAKE_SCRIPT), *args]
    else:
        uv = shutil.which("uv")
        if not uv:
            raise unittest.SkipTest("Neither PIL/numpy nor uv is available")
        cmd = [uv, "run", str(INTAKE_SCRIPT), *args]
    return subprocess.run(cmd, capture_output=True, text=True)


FIXTURE_BUILDER = r"""
import sys
from pathlib import Path
from PIL import Image, ImageDraw

base = Path(sys.argv[1])
inbox = base / "raw-inputs/to-sort"
chats = base / "raw-inputs/gemini-chat-download"
zip_chat = chats / "session-zip"
zip_imgs = zip_chat / "images"
legacy_imgs = chats / "legacy/images"
for d in (inbox, zip_imgs, legacy_imgs):
    d.mkdir(parents=True, exist_ok=True)

# 1. Pure-white RGBA sprite on transparent background: would vanish on white compositing,
#    but retains full contrast on neutral mid-gray (128, 128, 128, 255).
white_png = Image.new("RGBA", (192, 192), (0, 0, 0, 0))
draw = ImageDraw.Draw(white_png)
draw.rectangle((28, 28, 164, 164), outline=(255, 255, 255, 255), width=16)
draw.line((28, 96, 164, 96), fill=(255, 255, 255, 255), width=14)
draw.ellipse((68, 48, 124, 144), fill=(255, 255, 255, 255))
white_png_path = inbox / "sprite-white-rune.png"
white_png.save(white_png_path)

# Duplicate copy in inbox targeting a different name (byte-identical SHA-256)
(inbox / "sprite-white-rune-copy.png").write_bytes(white_png_path.read_bytes())

# Low-res transparent WebP in zip export images/ folder
white_webp = white_png.resize((96, 96), Image.Resampling.LANCZOS)
white_webp.save(zip_imgs / "image-1.webp", format="WEBP", quality=80)

# 2. Animated GIF with transparency in inbox + matching GIF in zip export images/
frames = []
for offset in (0, 12):
    fr = Image.new("RGBA", (128, 128), (0, 0, 0, 0))
    fd = ImageDraw.Draw(fr)
    fd.polygon([(64, 12 + offset), (112, 112), (16, 112)], fill=(242, 125, 36, 255))
    fd.ellipse((46, 56, 82, 92), fill=(255, 255, 255, 255))
    frames.append(fr.convert("P", palette=Image.Palette.ADAPTIVE))
gif_path = inbox / "fx-ember-loop.gif"
frames[0].save(
    gif_path,
    save_all=True,
    append_images=frames[1:],
    duration=120,
    loop=0,
    transparency=0,
)
(zip_imgs / "image-2.gif").write_bytes(gif_path.read_bytes())

# 3. Legacy layout (<md-stem>/images/ with bare image-N.ext markdown link)
banner = Image.new("RGB", (240, 120), (30, 27, 26))
bd = ImageDraw.Draw(banner)
bd.rectangle((16, 16, 224, 104), fill=(184, 41, 47))
bd.ellipse((80, 24, 160, 96), fill=(212, 162, 76))
banner.save(inbox / "background-hall.png")
banner.resize((120, 60), Image.Resampling.LANCZOS).save(legacy_imgs / "image-1.webp", format="WEBP", quality=85)

# Chat exports covering both layouts and link styles
(zip_chat / "chat.md").write_text(
    "## 👤 You\n\nYou said Make a white glowing rune and an ember loop\n\n---\n\n"
    "## 🤖 Gemini\n\n"
    "![White glowing Nordic rune on transparent background, AI generated](images/image-1.webp)\n\n"
    "![Animated ember loop flame, AI generated](images/image-2.gif)\n",
    encoding="utf-8",
)
(chats / "legacy.md").write_text(
    "## 👤 You\n\nYou said Paint a crimson great hall banner\n\n---\n\n"
    "## 🤖 Gemini\n\n"
    "![Crimson and gold Viking hall banner, AI generated](image-1.webp)\n",
    encoding="utf-8",
)
"""


class AiArtIntakeTest(unittest.TestCase):
    def test_gif_zip_links_midgray_rgba_and_sha256_dedup(self):
        with tempfile.TemporaryDirectory() as d:
            repo = Path(d)
            rules_path = repo / "tools/assets/sort-rules.json"
            rules_path.parent.mkdir(parents=True, exist_ok=True)
            rules_path.write_text(
                json.dumps(
                    {
                        "rules": [
                            {"match": "^sprite-(.+)", "to": "sprites", "name": "\\1"},
                            {"match": "^fx-(.+)", "to": "fx", "name": "\\1"},
                            {"match": "^background-(.+)", "to": "backgrounds", "name": "\\1"},
                        ]
                    }
                ),
                encoding="utf-8",
            )

            build = _run_python_with_deps(FIXTURE_BUILDER, str(repo))
            self.assertEqual(build.returncode, 0, build.stdout + build.stderr)

            # Preview run should succeed, report the duplicate, and match all 3 unique assets
            preview = _run_intake("--root", str(repo), "--rules", str(rules_path))
            self.assertEqual(preview.returncode, 0, preview.stdout + preview.stderr)
            self.assertIn("DUPLICATE (skipped", preview.stdout)
            self.assertIn("3 assets, 3 linked to a prompt; duplicates: 1", preview.stdout)

            # Apply run moves unique files, writes repo-relative index.json & INDEX.md
            apply_res = _run_intake("--apply", "--root", str(repo), "--rules", str(rules_path))
            self.assertEqual(apply_res.returncode, 0, apply_res.stdout + apply_res.stderr)
            self.assertIn("3 assets, 3 linked to a prompt; duplicates: 1", apply_res.stdout)

            index_text = (repo / "assets/index.json").read_text(encoding="utf-8")
            index_md = (repo / "assets/INDEX.md").read_text(encoding="utf-8")
            data = json.loads(index_text)

            # Host-path hygiene: zero absolute temp dir or home paths serialized
            self.assertNotIn(str(repo.resolve()), index_text)
            self.assertNotIn(str(repo.resolve()), index_md)
            self.assertNotRegex(index_text, r"/home/\w|/Users/\w")
            self.assertNotRegex(index_md, r"/home/\w|/Users/\w")

            by_id = {entry["id"]: entry for entry in data["assets"]}
            self.assertEqual(set(by_id.keys()), {"sprites/white-rune", "fx/ember-loop", "backgrounds/hall"})

            # 1. White-highlight RGBA PNG matched transparent WebP via mid-gray compositing
            white_entry = by_id["sprites/white-rune"]
            self.assertTrue(white_entry["alpha"])
            self.assertIsNotNone(white_entry["chat"])
            self.assertEqual(white_entry["chat"]["chat"], "session-zip/chat.md")
            self.assertEqual(white_entry["chat"]["image"], "image-1.webp")
            self.assertGreaterEqual(white_entry["chat"]["match"], 0.95)

            # 2. Animated GIF was sorted, indexed, and matched via images/image-2.gif
            gif_entry = by_id["fx/ember-loop"]
            self.assertEqual(gif_entry["path"], "raw-inputs/sorted/fx/ember-loop.gif")
            self.assertTrue(gif_entry["alpha"])
            self.assertIsNotNone(gif_entry["chat"])
            self.assertEqual(gif_entry["chat"]["image"], "image-2.gif")
            self.assertGreaterEqual(gif_entry["chat"]["match"], 0.99)

            # 3. Legacy <md-stem>/images/ layout with bare image-1.webp link also matched
            hall_entry = by_id["backgrounds/hall"]
            self.assertIsNotNone(hall_entry["chat"])
            self.assertEqual(hall_entry["chat"]["chat"], "legacy.md")
            self.assertEqual(hall_entry["chat"]["image"], "image-1.webp")

            # 4. Byte-identical SHA-256 duplicate was cleanly reported and not duplicated in assets
            self.assertEqual(len(data["duplicates"]), 1)
            dup = data["duplicates"][0]
            self.assertEqual(dup["path"], "raw-inputs/to-sort/sprite-white-rune-copy.png")
            self.assertEqual(dup["duplicate_of"], "raw-inputs/sorted/sprites/white-rune.png")
            self.assertEqual(dup["sha256"], white_entry["sha256"])

            # Re-running with a byte-identical file targeting the EXACT same sorted path still succeeds cleanly
            (repo / "raw-inputs/to-sort/sprite-white-rune.png").write_bytes(
                (repo / "raw-inputs/sorted/sprites/white-rune.png").read_bytes()
            )
            rerun = _run_intake("--apply", "--root", str(repo), "--rules", str(rules_path))
            self.assertEqual(rerun.returncode, 0, rerun.stdout + rerun.stderr)
            rerun_data = json.loads((repo / "assets/index.json").read_text(encoding="utf-8"))
            self.assertEqual(len(rerun_data["assets"]), 3)
            self.assertEqual(len(rerun_data["duplicates"]), 2)

            # Non-identical collision on an existing target MUST still be refused
            conflict_build = _run_python_with_deps(
                "import sys; from PIL import Image; Image.new('RGB', (32, 32), (10, 20, 30)).save(sys.argv[1])",
                str(repo / "raw-inputs/to-sort/background-hall.png"),
            )
            self.assertEqual(conflict_build.returncode, 0, conflict_build.stdout + conflict_build.stderr)
            collision = _run_intake("--root", str(repo), "--rules", str(rules_path))
            self.assertNotEqual(collision.returncode, 0)
            self.assertIn("REFUSED, targets collide", collision.stderr)


if __name__ == "__main__":
    unittest.main()
