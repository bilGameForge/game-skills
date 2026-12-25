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

    def test_unknown_category_fails(self):
        with tempfile.TemporaryDirectory() as d:
            r = run("install.py", "--project", d, "--harness", "codex", "--category", "nope")
            self.assertNotEqual(r.returncode, 0)


if __name__ == "__main__":
    unittest.main()
