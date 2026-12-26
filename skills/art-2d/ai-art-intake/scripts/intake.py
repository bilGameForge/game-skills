# /// script
# requires-python = ">=3.11"
# dependencies = ["pillow>=11", "numpy>=2"]
# ///
"""Sort new art, link it to the Gemini chat that made it, and write the asset index.

  uv run tools/assets/intake.py            # preview: what would move, which chat prompt it matches
  uv run tools/assets/intake.py --apply    # move files (hash-verified, never overwrites) and rebuild the index

Safe to re-run: drop more files in raw-inputs/to-sort, add rules to sort-rules.json if any are unmatched, run again.
"""
import argparse, hashlib, json, re, shutil, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
INBOX, SORTED = ROOT / "raw-inputs/to-sort", ROOT / "raw-inputs/sorted"
CHATS, INDEX = ROOT / "raw-inputs/gemini-chat-download", ROOT / "assets/index.json"
EXT = {".png", ".jpg", ".jpeg", ".webp"}
MIN_MATCH = 0.90   # correlation below this is reported as unmatched, never guessed

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def thumb(p):
    """48x48 grey thumbnail on white, zero mean and unit length, plus aspect ratio: enough to pair low-res with high-res."""
    im = Image.open(p)
    ar = im.width / im.height
    if im.format == "JPEG": im.draft("RGB", (256, 256))
    im = im.convert("RGBA").resize((48, 48), Image.BOX)
    bg = Image.new("RGBA", im.size, "white"); bg.alpha_composite(im)
    a = np.asarray(bg.convert("L"), float).ravel(); a -= a.mean()
    return ar, a / (np.linalg.norm(a) or 1)

def user_text(block):
    """The export repeats a message as `You said <start>...<full text>`; keep the full text."""
    t = re.sub(r"!\[.*?\]\(.*?\)", "", block, flags=re.S)
    t = re.sub(r"\n+---\s*$", "", t.strip()).strip().removeprefix("You said ").strip()
    if "…" in t: t = t.split("…", 1)[1].strip()
    half = len(t) // 2
    return t[:half] if len(t) % 2 == 0 and t[:half] == t[half:] else t

def read_chats():
    images = []
    for md in sorted(CHATS.glob("*.md")):
        folder = md.with_suffix("") / "images"
        turns = re.split(r"^## (👤 You|🤖 Gemini)\s*$", md.read_text(), flags=re.M)[1:]
        ask, turn = "", 0
        for who, body in zip(turns[::2], turns[1::2]):
            if "You" in who: ask, turn = user_text(body), turn + 1
            for alt, name in re.findall(r"!\[(.*?)\]\((image-\d+\.\w+)\)", body, flags=re.S):
                images.append({"chat": md.name, "turn": turn, "image": name, "request": ask,
                               "prompt": re.sub(r"(, AI generated)+$", "", alt).strip(),
                               "uploaded": "You" in who, "path": folder / name})
    return images

def plan_moves(rules):
    moves, unmatched = [], []
    for f in sorted(p for p in INBOX.glob("*") if p.suffix.lower() in EXT):
        for r in rules:
            m = re.search(r["match"], f.stem, re.I)
            if m:
                ext = ".jpg" if f.suffix.lower() == ".jpeg" else f.suffix.lower()
                moves.append((f, SORTED / m.expand(r["to"]) / (m.expand(r["name"]) + ext))); break
        else: unmatched.append(f)
    return moves, unmatched

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--apply", action="store_true", help="move files and write the index")
    args = ap.parse_args()
    old = {e["sha256"]: e for e in json.loads(INDEX.read_text())["assets"]} if INDEX.exists() else {}
    moves, unmatched = plan_moves(json.loads((Path(__file__).parent / "sort-rules.json").read_text())["rules"])

    targets = [b for _, b in moves]
    clash = [b for b in targets if targets.count(b) > 1 or b.exists()]
    if clash: sys.exit("REFUSED, targets collide: " + ", ".join(sorted({str(c.relative_to(ROOT)) for c in clash})))
    for a, b in moves: print(f"{a.name}  ->  {b.relative_to(ROOT)}")
    for f in unmatched: print(f"UNMATCHED (left in place, add a rule): {f.name}")

    original = {}
    if args.apply:
        for a, b in moves:
            h = sha(a); b.parent.mkdir(parents=True, exist_ok=True); shutil.move(a, b)
            if sha(b) != h: sys.exit(f"hash changed while moving {b}")
            original[h] = a.name
        files = sorted(p for p in SORTED.rglob("*") if p.suffix.lower() in EXT)
    else: files = [a for a, _ in moves]

    chat = read_chats()
    usable = [c for c in chat if c["path"].exists() and not c["uploaded"]]
    with ThreadPoolExecutor(8) as ex:
        hi, lo = list(ex.map(thumb, files)), list(ex.map(thumb, [c["path"] for c in usable]))
    entries, used = [], set()
    for f, (ar, v) in zip(files, hi):
        score, j = max(((float(v @ w) if abs(ar - r) < .02 else -1), j) for j, (r, w) in enumerate(lo)) if lo else (-1, None)
        src = usable[j] if score >= MIN_MATCH else None
        if src: used.add(j)
        h = sha(f)
        with Image.open(f) as im: w, ht, alpha = im.width, im.height, "A" in im.getbands()
        prev = old.get(h, {})
        entries.append({"id": "/".join(f.relative_to(SORTED).with_suffix("").parts) if args.apply else f.stem,
            "path": str(f.relative_to(ROOT)), "original_name": original.get(h) or prev.get("original_name", f.name),
            "width": w, "height": ht, "alpha": alpha, "bytes": f.stat().st_size, "sha256": h,
            "chat": {k: src[k] for k in ("chat", "turn", "image", "request", "prompt")} | {"match": round(score, 4)} if src else None})
        print(f"  {f.name:42} {(src or {}).get('image', 'NO CHAT MATCH'):14} {score:.3f}")
    missing = [c["image"] for c in chat if not c["path"].exists()]
    spare = [c["image"] for j, c in enumerate(usable) if j not in used]
    print(f"{len(entries)} assets, {sum(bool(e['chat']) for e in entries)} linked to a prompt; chat images with no high-res file: {spare or 'none'}; referenced but not in export: {missing or 'none'}")
    if not args.apply: print("Preview only. Re-run with --apply."); return

    INDEX.parent.mkdir(exist_ok=True)
    INDEX.write_text(json.dumps({"assets": entries, "chat_images_missing_from_export": missing}, indent=1, ensure_ascii=False) + "\n")
    out = ["# Asset index", "", "Generated by `uv run tools/assets/intake.py --apply`. Do not edit. Full prompts and hashes are in [index.json](index.json).", ""]
    group = None
    for e in entries:
        g = e["id"].rsplit("/", 1)[0]
        if g != group: out += ["", f"## {g}", "", "| Asset | Size | Alpha | Original name | Gemini image | Prompt starts |", "|---|---|---|---|---|---|"]; group = g
        c = e["chat"]
        text = (c["prompt"] or c["request"]) if c else ""
        out.append(f"| [{e['id'].rsplit('/', 1)[1]}](../{e['path']}) | {e['width']}x{e['height']} | {'yes' if e['alpha'] else 'no'} | `{e['original_name']}` | {c['image'] + ' (turn ' + str(c['turn']) + ')' if c else '-'} | {text[:110].replace('|', '/').replace(chr(10), ' ')} |")
    (ROOT / "assets/INDEX.md").write_text("\n".join(out) + "\n")
    print("wrote assets/index.json and assets/INDEX.md")

if __name__ == "__main__": main()
