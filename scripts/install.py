#!/usr/bin/env python3
"""Link (or copy) game skills, flattened, into the skill folders each harness reads.

  install.py --project ../my-game --harness claude codex
  install.py --user --harness grok --category genres art-2d
Existing entries that this script did not create are never touched.
"""
import argparse, shutil, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MARK = ".game-skills"
# harness: (project dir, user dir)
TARGETS = {
    "claude": (".claude/skills", ".claude/skills"),
    "codex": (".agents/skills", ".agents/skills"),
    "agy": (".agents/skills", ".gemini/antigravity-cli/skills"),
    "cursor": (".cursor/skills", ".cursor/skills"),
    "grok": (".grok/skills", ".grok/skills"),
}


def ours(path):
    if path.is_symlink():
        return path.resolve().is_relative_to(ROOT / "skills")
    return (path / MARK).is_file()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    scope = ap.add_mutually_exclusive_group(required=True)
    scope.add_argument("--project", type=Path)
    scope.add_argument("--user", action="store_true")
    ap.add_argument("--harness", nargs="+", choices=[*TARGETS, "all"], required=True)
    ap.add_argument("--category", nargs="+")
    ap.add_argument("--copy", action="store_true", help="copy instead of symlink")
    ap.add_argument("--uninstall", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)

    if args.project and not args.project.is_dir():
        sys.exit(f"no such directory: {args.project}")
    cats = {p.parent.parent.name for p in ROOT.glob("skills/*/*/SKILL.md")}
    if unknown := set(args.category or []) - cats:
        sys.exit(f"no skills in category: {', '.join(sorted(unknown))}. Have: {', '.join(sorted(cats))}")
    skills = sorted(p.parent for p in ROOT.glob("skills/*/*/SKILL.md")
                    if not args.category or p.parent.parent.name in args.category)
    names = TARGETS if "all" in args.harness else args.harness
    base = args.project.resolve() if args.project else Path.home()
    dests = sorted({base / TARGETS[h][0 if args.project else 1] for h in names})

    skipped = 0
    for dest in dests:
        done = 0
        for skill in skills:
            target = dest / skill.name
            exists = target.exists() or target.is_symlink()
            if exists and not ours(target):
                print(f"skip (not ours): {target}")
                skipped += 1
                continue
            if args.uninstall and not exists:
                continue
            done += 1
            if args.dry_run:
                continue
            if exists:
                target.unlink() if target.is_symlink() else shutil.rmtree(target)
            if args.uninstall:
                continue
            dest.mkdir(parents=True, exist_ok=True)
            if args.copy:
                shutil.copytree(skill, target)
                (target / MARK).touch()
            else:
                target.symlink_to(skill, target_is_directory=True)
        verb = "remove" if args.uninstall else "install"
        print(f"{'would ' if args.dry_run else ''}{verb}: {done} skills in {dest}")
    return 1 if skipped else 0


if __name__ == "__main__":
    sys.exit(main())
