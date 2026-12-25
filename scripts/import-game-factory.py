#!/usr/bin/env python3
"""Import game-factory skills/*.md into skills/<category>/<name>/{SKILL.md,factory.json}.

Re-runnable. A SKILL.md edited here since the last import is kept (use --force to replace it).
The source checkout is only read.
"""
import argparse, hashlib, json, re, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TIERS = {"haiku": "fast", "sonnet": "standard", "opus": "frontier"}
FACTORY_REF = re.compile(r"bin/factory|factory |src/lib|src/kits|factory-core|tools/|templates/")
NOTE = ("> Needs a [game-factory](https://github.com/bilGameForge/game-factory) checkout, or a project "
        "scaffolded from it. Paths and `factory` commands are relative to that.\n\n")


def tiers(text):
    return re.sub(r"\b(haiku|sonnet|opus)\b", lambda m: TIERS[m[1]], text, flags=re.I)


def parse(text):
    head, body = re.match(r"---\n(.*?)\n---\n(.*)", text, re.S).groups()
    meta = {}
    for line in head.splitlines():
        key, _, value = line.partition(":")
        value = value.strip()
        if value.startswith("["):
            value = [v.strip().strip("\"'") for v in value[1:-1].split(",") if v.strip()]
        meta[key.strip()] = value
    return meta, body.strip() + "\n"


def render(meta, body):
    desc = tiers(f"{meta['description'].rstrip('.')}. Use when: {', '.join(meta['triggers'][:6])}.")
    body = tiers(body)
    note = NOTE if meta.get("capabilities") or meta.get("kits") or FACTORY_REF.search(body) else ""
    title, _, rest = body.partition("\n")
    if note and title.startswith("# "):
        body = f"{title}\n\n{note}{rest.lstrip()}"
    elif note:
        body = note + body
    tier = TIERS.get(meta.get("model"), "standard")
    return (f"---\nname: {meta['name']}\ndescription: {json.dumps(desc)}\n---\n\n"
            f"{body.rstrip()}\n\nSuggested tier: {tier} (cost {meta.get('cost', 'unknown')}).\n")


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--source", type=Path, default=ROOT.parent / "game-factory")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--only", nargs="+", help="refresh only these named skills")
    args = ap.parse_args()
    cats = json.loads((ROOT / "scripts/categories.json").read_text())
    where = {s: c for c, v in cats.items() for s in v["skills"]}
    sources = sorted(p for p in (args.source / "skills").glob("*.md") if p.name != "README.md")
    if args.only:
        missing = sorted(set(args.only) - {p.stem for p in sources})
        if missing:
            ap.error("unknown factory skills: " + ", ".join(missing))
        sources = [p for p in sources if p.stem in args.only]
    if not sources:
        sys.exit(f"no skills found under {args.source}/skills")
    unmapped = [p.stem for p in sources if p.stem not in where]
    if unmapped:
        sys.exit(f"add these to scripts/categories.json first: {', '.join(unmapped)}")

    def git(*a):
        return subprocess.run(["git", "-C", str(args.source), *a], capture_output=True, text=True).stdout.strip()

    rev = git("rev-parse", "--short", "HEAD")
    kept = []
    for src in sources:
        meta, body = parse(src.read_text())
        out = ROOT / "skills" / where[src.stem] / src.stem
        skill, side = out / "SKILL.md", out / "factory.json"
        new = render(meta, body)
        if skill.exists() and not args.force:
            old = json.loads(side.read_text())["source"]["sha256"] if side.exists() else None
            if digest(skill.read_text()) != old:
                kept.append(src.stem)
                continue
        out.mkdir(parents=True, exist_ok=True)
        skill.write_text(new)
        data = {k: meta[k] for k in ("triggers", "needs", "outputs", "model", "cost", "capabilities", "kits") if k in meta}
        data["source"] = {"repo": "game-factory", "path": f"skills/{src.name}", "revision": rev,
                          "uncommitted": bool(git("status", "--porcelain", "--", f"skills/{src.name}")),
                          "sha256": digest(new)}
        side.write_text(json.dumps(data, indent=2) + "\n")
    print(f"imported {len(sources) - len(kept)}, kept local edits in {len(kept)}: {', '.join(kept)}")


if __name__ == "__main__":
    main()
