#!/usr/bin/env python3
"""Check every skill, every category README and the plugin manifest."""
import json, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def problems():
    out, seen = [], {}
    cats = json.loads((ROOT / "scripts/categories.json").read_text())
    for cat in cats:
        if not (ROOT / "skills" / cat / "README.md").is_file():
            out.append(f"skills/{cat}: missing README.md")
    manifest = json.loads((ROOT / ".claude-plugin/plugin.json").read_text())
    used = {f"./skills/{p.parent.parent.name}" for p in ROOT.glob("skills/*/*/SKILL.md")}
    if set(manifest["skills"]) != used:
        out.append("plugin.json: skills list differs from the categories that hold skills")
    for path in sorted(ROOT.glob("skills/**/SKILL.md")):
        rel, text = path.relative_to(ROOT), path.read_text()
        if len(rel.parts) != 4 or rel.parts[1] not in cats:
            out.append(f"{rel}: must be skills/<category>/<name>/SKILL.md")
        head = re.match(r"---\nname: (\S+)\ndescription: (.+)\n---\n", text)
        if not head:
            out.append(f"{rel}: frontmatter needs name then description")
            continue
        name, desc = head[1], head[2]
        if name != path.parent.name:
            out.append(f"{rel}: name does not match folder")
        if name in seen:
            out.append(f"{rel}: duplicate of {seen[name]}")
        seen[name] = rel
        if len(desc) > 1024:
            out.append(f"{rel}: description over 1024 characters")
        if re.search(r"\b(haiku|sonnet|opus)\b", text.split("\n---\n", 1)[1], re.I):
            out.append(f"{rel}: names a model; use fast, standard or frontier")
        if re.search(r"/Users/\w|/home/\w", text):
            out.append(f"{rel}: contains a home-directory path")
    return out


if __name__ == "__main__":
    found = problems()
    print("\n".join(found) or "OK")
    sys.exit(bool(found))
