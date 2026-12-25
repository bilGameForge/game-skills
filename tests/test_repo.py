import subprocess, sys, tempfile, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def run(script, *args):
    return subprocess.run([sys.executable, ROOT / "scripts" / script, *args], capture_output=True, text=True)


class RepoTest(unittest.TestCase):
    def test_validate(self):
        r = run("validate.py")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_install_keeps_foreign_entries_and_uninstalls(self):
        for extra in ([], ["--copy"]):
            with tempfile.TemporaryDirectory() as d:
                mine = Path(d, ".claude/skills/add-fx")
                mine.mkdir(parents=True)
                (mine / "SKILL.md").write_text("mine")
                args = ["--project", d, "--harness", "claude", "--category", "gameplay", *extra]
                self.assertEqual(run("install.py", *args).returncode, 1)
                self.assertEqual(run("install.py", *args).returncode, 1)  # re-run is safe
                self.assertTrue(Path(d, ".claude/skills/gameplay-3d-core/SKILL.md").is_file())
                run("install.py", *args, "--uninstall")
                self.assertEqual([p.name for p in mine.parent.iterdir()], ["add-fx"])
                self.assertEqual((mine / "SKILL.md").read_text(), "mine")

    def test_codex_project_install(self):
        for extra in ([], ["--copy"]):
            with self.subTest(extra=extra), tempfile.TemporaryDirectory() as d:
                args = ["--project", d, "--harness", "codex", "--category", "gameplay", *extra]
                target = Path(d, ".agents/skills/add-fx")
                for flag in (["--dry-run"], [], []):
                    result = run("install.py", *args, *flag)
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    self.assertEqual((target / "SKILL.md").is_file(), not flag)
                self.assertEqual(target.is_symlink(), not extra)
                self.assertEqual(run("install.py", *args, "--uninstall").returncode, 0)
                self.assertFalse(target.exists() or target.is_symlink())

    def test_console_skills_install_for_codex(self):
        with tempfile.TemporaryDirectory() as d:
            r = run("install.py", "--project", d, "--harness", "codex",
                    "--category", "production", "design", "engines")
            self.assertEqual(r.returncode, 0, r.stderr)
            for skill in ("plan-game-design", "factory-console", "target-matrix"):
                text = Path(d, ".agents/skills", skill, "SKILL.md").read_text()
                self.assertIn("name: " + skill, text)
                self.assertIn("bin/gf", text)

    def test_unknown_category_fails(self):
        with tempfile.TemporaryDirectory() as d:
            r = run("install.py", "--project", d, "--harness", "codex", "--category", "nope")
            self.assertNotEqual(r.returncode, 0)


if __name__ == "__main__":
    unittest.main()
