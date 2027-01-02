# /// script
# requires-python = ">=3.11"
# dependencies = ["pillow>=11", "numpy>=2"]
# ///
"""Sort new art, link it to the Gemini chat that made it, and write the asset index.

  uv run tools/assets/intake.py            # preview: what would move, which chat prompt it matches
  uv run tools/assets/intake.py --apply    # move files (hash-verified, never overwrites) and rebuild the index

Safe to re-run: drop more files in raw-inputs/to-sort, add rules to sort-rules.json if any are unmatched, run again.
"""
import argparse, hashlib, json, os, re, shutil, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
INBOX, SORTED = ROOT / "raw-inputs/to-sort", ROOT / "raw-inputs/sorted"
CHATS, INDEX = ROOT / "raw-inputs/gemini-chat-download", ROOT / "assets/index.json"
EXT = {".png", ".jpg", ".jpeg", ".webp", ".gif"}
MID_GRAY = (128, 128, 128, 255)
MIN_MATCH = 0.90   # correlation below this is reported as unmatched, never guessed


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def relpath(p, root=ROOT):
    return p.resolve().relative_to(root.resolve()).as_posix()


def display_path(p, root=ROOT):
    try:
        return relpath(p, root)
    except ValueError:
        return p.name


def thumb(p):
    """48x48 grey thumbnail on neutral mid-gray, zero mean and unit length, plus aspect ratio."""
    with Image.open(p) as im:
        ar = im.width / im.height
        if im.format == "JPEG":
            im.draft("RGB", (256, 256))
        rgba = im.convert("RGBA").resize((48, 48), Image.BOX)
    bg = Image.new("RGBA", rgba.size, MID_GRAY)
    bg.alpha_composite(rgba)
    a = np.asarray(bg.convert("L"), float).ravel()
    a -= a.mean()
    return ar, a / (np.linalg.norm(a) or 1)


def user_text(block):
    """The export repeats a message as `You said <start>...<full text>`; keep the full text."""
    t = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", block, flags=re.S)
    t = re.sub(r"\n+---\s*$", "", t.strip()).strip().removeprefix("You said ").strip()
    if "…" in t:
        t = t.split("…", 1)[1].strip()
    half = len(t) // 2
    return t[:half] if len(t) % 2 == 0 and t[:half] == t[half:] else t


def resolve_chat_image(md, name):
    for folder in (md.with_suffix("") / "images", md.parent / "images"):
        candidate = folder / name
        if candidate.exists():
            return candidate
    return md.parent / "images" / name


def read_chats(chats_dir=CHATS):
    if not chats_dir.exists():
        return []
    images = []
    for md in sorted(chats_dir.rglob("*.md")):
        chat_rel = md.relative_to(chats_dir).as_posix()
        turns = re.split(r"^## (👤 You|🤖 Gemini)\s*$", md.read_text(encoding="utf-8"), flags=re.M)[1:]
        ask, turn = "", 0
        for who, body in zip(turns[::2], turns[1::2]):
            if "You" in who:
                ask, turn = user_text(body), turn + 1
            for alt, name in re.findall(r"!\[([^\]]*)\]\((?:\.?/)?(?:images/)?(image-\d+\.\w+)\)", body, flags=re.S):
                images.append({
                    "chat": chat_rel,
                    "turn": turn,
                    "image": name,
                    "request": ask,
                    "prompt": re.sub(r"(, AI generated)+$", "", alt).strip(),
                    "uploaded": "You" in who,
                    "path": resolve_chat_image(md, name),
                })
    return images


def load_existing_index(index_path, root=ROOT):
    if not index_path.exists():
        return {}
    try:
        loaded = json.loads(index_path.read_text(encoding="utf-8"))
        if not isinstance(loaded, dict) or not isinstance(loaded.get("assets"), list):
            raise ValueError("expected a JSON object containing an 'assets' list")
        old = {}
        for entry in loaded["assets"]:
            if not isinstance(entry, dict) or not isinstance(entry.get("sha256"), str):
                raise ValueError("each entry in 'assets' must be an object with a string 'sha256'")
            old[entry["sha256"]] = entry
        return old
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        raise ValueError(f"REFUSED, malformed index JSON ({display_path(index_path, root)}): {exc}") from exc


def plan_moves(rules, inbox_dir=INBOX, sorted_dir=SORTED):
    compiled_rules = []
    for r in rules:
        if not isinstance(r, dict):
            raise TypeError("each rule must be a JSON object")
        match_pat = r["match"]
        to_tpl = r["to"]
        name_tpl = r["name"]
        if not all(isinstance(v, str) for v in (match_pat, to_tpl, name_tpl)):
            raise TypeError("rule fields 'match', 'to', and 'name' must be strings")
        compiled_rules.append((re.compile(match_pat, re.I), to_tpl, name_tpl))
    moves, unmatched = [], []
    if not inbox_dir.exists():
        return moves, unmatched
    sorted_resolved = sorted_dir.resolve()
    for f in sorted((p for p in inbox_dir.glob("*") if p.is_file() and p.suffix.lower() in EXT), key=lambda p: (p.stem, p.suffix.lower())):
        for pat, to_tpl, name_tpl in compiled_rules:
            m = pat.search(f.stem)
            if m:
                ext = ".jpg" if f.suffix.lower() == ".jpeg" else f.suffix.lower()
                target = sorted_dir / m.expand(to_tpl) / (m.expand(name_tpl) + ext)
                if not target.resolve().is_relative_to(sorted_resolved):
                    raise ValueError(
                        f"REFUSED, path traversal outside sorted directory for {f.name}: "
                        f"to={to_tpl!r}, name={name_tpl!r}"
                    )
                moves.append((f, target))
                break
        else:
            unmatched.append(f)
    return moves, unmatched


def deduplicate_sorted(sorted_dir, root):
    seen, unique, duplicates = {}, [], []
    if not sorted_dir.exists():
        return seen, unique, duplicates
    for p in sorted((f for f in sorted_dir.rglob("*") if f.is_file() and f.suffix.lower() in EXT), key=lambda f: (f.parent, f.stem, f.suffix.lower())):
        h = sha(p)
        if h in seen:
            duplicates.append({"path": relpath(p, root), "duplicate_of": relpath(seen[h], root), "sha256": h})
        else:
            seen[h] = p
            unique.append((p, h))
    return seen, unique, duplicates


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--apply", action="store_true", help="move files and write the index")
    ap.add_argument("--root", type=Path, default=ROOT, help="repo root (defaults to script's parents[2])")
    ap.add_argument("--rules", type=Path, default=None, help="path to sort-rules.json")
    ap.add_argument("--index", type=Path, default=None, help="path to index.json (defaults to <root>/assets/index.json)")
    args = ap.parse_args(argv)

    root = args.root.resolve()
    inbox = root / "raw-inputs/to-sort"
    sorted_dir = root / "raw-inputs/sorted"
    chats_dir = root / "raw-inputs/gemini-chat-download"
    index_path = args.index.resolve() if args.index else (root / "assets/index.json")
    md_path = index_path.with_name("INDEX.md")
    rules_path = args.rules or (Path(__file__).parent / "sort-rules.json")

    try:
        old = load_existing_index(index_path, root)
    except ValueError as exc:
        sys.exit(str(exc))

    try:
        rules_data = json.loads(rules_path.read_text(encoding="utf-8"))
        if not isinstance(rules_data, dict) or not isinstance(rules_data.get("rules"), list):
            raise ValueError("expected a JSON object containing a 'rules' list")
        moves, unmatched = plan_moves(rules_data["rules"], inbox, sorted_dir)
    except (OSError, json.JSONDecodeError, re.error, TypeError, KeyError, ValueError) as exc:
        msg = str(exc)
        if msg.startswith("REFUSED,"):
            sys.exit(msg)
        sys.exit(f"REFUSED, malformed rules JSON ({display_path(rules_path, root)}): {msg}")

    seen_sha, _, duplicates = deduplicate_sorted(sorted_dir, root)
    planned, seen_planned = [], dict(seen_sha)
    for a, b in moves:
        h = sha(a)
        if h in seen_planned:
            dup = {"path": relpath(a, root), "duplicate_of": relpath(seen_planned[h], root), "sha256": h}
            duplicates.append(dup)
            print(f"DUPLICATE (skipped, same sha256 as {dup['duplicate_of']}): {a.name}")
            continue
        seen_planned[h] = b
        planned.append((a, b, h))

    targets = [b for _, b, _ in planned]
    clash = [b for b in targets if targets.count(b) > 1 or b.exists()]
    if clash:
        sys.exit("REFUSED, targets collide: " + ", ".join(sorted({relpath(c, root) for c in clash})))
    for a, b, _ in planned:
        print(f"{a.name}  ->  {relpath(b, root)}")
    for f in unmatched:
        print(f"UNMATCHED (left in place, add a rule): {f.name}")

    original = {}
    if args.apply:
        for a, b, h in planned:
            b.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(a, b)
            if sha(b) != h:
                sys.exit(f"hash changed while moving {b}")
            original[h] = a.name
        _, unique_sorted, sorted_dupes = deduplicate_sorted(sorted_dir, root)
        # Preserve inbox duplicates detected above alongside any duplicates already inside sorted/
        seen_dup_keys = {(d["path"], d["sha256"]) for d in duplicates}
        for d in sorted_dupes:
            if (d["path"], d["sha256"]) not in seen_dup_keys:
                duplicates.append(d)
                seen_dup_keys.add((d["path"], d["sha256"]))
        files_with_sha = unique_sorted
    else:
        files_with_sha = [(a, h) for a, _, h in planned]

    files = [f for f, _ in files_with_sha]
    chat = read_chats(chats_dir)
    usable = [c for c in chat if c["path"].exists() and c["path"].suffix.lower() in EXT and not c["uploaded"]]
    with ThreadPoolExecutor(8) as ex:
        hi = list(ex.map(thumb, files))
        lo = list(ex.map(thumb, [c["path"] for c in usable]))
    entries, used = [], set()
    for (f, h), (ar, v) in zip(files_with_sha, hi):
        score, j = max(((float(v @ w) if abs(ar - r) < .02 else -1), j) for j, (r, w) in enumerate(lo)) if lo else (-1, None)
        src = usable[j] if score >= MIN_MATCH else None
        if src:
            used.add(j)
        with Image.open(f) as im:
            w, ht = im.width, im.height
            alpha = "A" in im.getbands() or "transparency" in im.info
        prev = old.get(h, {})
        entries.append({
            "id": "/".join(f.relative_to(sorted_dir).with_suffix("").parts) if args.apply else f.stem,
            "path": relpath(f, root),
            "original_name": original.get(h) or prev.get("original_name", f.name),
            "width": w,
            "height": ht,
            "alpha": alpha,
            "bytes": f.stat().st_size,
            "sha256": h,
            "chat": {k: src[k] for k in ("chat", "turn", "image", "request", "prompt")} | {"match": round(score, 4)} if src else None,
        })
        print(f"  {f.name:42} {(src or {}).get('image', 'NO CHAT MATCH'):14} {score:.3f}")
    missing = [c["image"] for c in chat if not c["path"].exists()]
    spare = [c["image"] for j, c in enumerate(usable) if j not in used]
    print(
        f"{len(entries)} assets, {sum(bool(e['chat']) for e in entries)} linked to a prompt; "
        f"duplicates: {len(duplicates)}; "
        f"chat images with no high-res file: {spare or 'none'}; "
        f"referenced but not in export: {missing or 'none'}"
    )
    if not args.apply:
        print("Preview only. Re-run with --apply.")
        return

    index_path.parent.mkdir(parents=True, exist_ok=True)
    index_path.write_text(
        json.dumps(
            {
                "assets": entries,
                "duplicates": duplicates,
                "chat_images_missing_from_export": missing,
            },
            indent=1,
            ensure_ascii=False,
        ) + "\n",
        encoding="utf-8",
    )
    out = [
        "# Asset index",
        "",
        f"Generated by `uv run tools/assets/intake.py --apply`. Do not edit. Full prompts and hashes are in [{index_path.name}]({index_path.name}).",
        "",
    ]
    group = None
    for e in entries:
        g, label = e["id"].rsplit("/", 1) if "/" in e["id"] else ("root", e["id"])
        if g != group:
            out += ["", f"## {g}", "", "| Asset | Size | Alpha | Original name | Gemini image | Prompt starts |", "|---|---|---|---|---|---|"]
            group = g
        c = e["chat"]
        text = (c["prompt"] or c["request"]) if c else ""
        asset_link = Path(os.path.relpath(root / e["path"], md_path.parent)).as_posix()
        out.append(
            f"| [{label}]({asset_link}) | {e['width']}x{e['height']} | {'yes' if e['alpha'] else 'no'} "
            f"| `{e['original_name']}` | {c['image'] + ' (turn ' + str(c['turn']) + ')' if c else '-'} "
            f"| {text[:110].replace('|', '/').replace(chr(10), ' ')} |"
        )
    if duplicates:
        out += ["", "## Duplicates skipped", "", "| Duplicate path | Canonical path | SHA-256 |", "|---|---|---|"]
        for d in duplicates:
            out.append(f"| `{d['path']}` | `{d['duplicate_of']}` | `{d['sha256'][:12]}` |")
    md_path.write_text("\n".join(out) + "\n", encoding="utf-8")
    print(f"wrote {display_path(index_path, root)} and {display_path(md_path, root)}")


if __name__ == "__main__":
    main()
