# /// script
# requires-python = ">=3.11"
# dependencies = ["pillow>=11", "numpy>=2", "scipy>=1.14"]
# ///
"""Cut AI-made sprite sheets into runtime sprites (16-bit quantized sheets or lossless HD-2D slices).

  uv run tools/assets/build_sprites.py [--only hero,hut]
  uv run tools/assets/build_sprites.py --hd --bg-color auto --root . --config tools/assets/sprites.json

AI sheets are not on a real grid, so frames are found by alpha (or optional border flood-fill color keying):
the largest blobs are the figures, and loose pixels (glow, sparks) are bridged or assigned to the nearest figure.
In default 16-bit mode, frames share one scale, align on feet and body centre, reduce to 48 colours, and apply
ordered alpha dithering. In --hd mode, source resolution and lossless colours are preserved with bottom-center
pivots and per-sheet <stem>_manifest.json files for Godot 4.x HD-2D pipelines.
"""
import argparse, json, math, sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import numpy as np
from PIL import Image
from scipy import ndimage as nd

ROOT = Path(__file__).resolve().parents[2]
SRC, OUT = ROOT / "raw-inputs/sorted", ROOT / "assets/game/sprites"
BAYER = (np.array([[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]]) + .5) / 16


class SpriteBuildError(ValueError):
    """Raised on recoverable sheet/config errors inside sprite builders."""


def parse_hex_color(value):
    cleaned = value.strip().lstrip("#")
    if len(cleaned) != 6 or any(ch not in "0123456789abcdefABCDEF" for ch in cleaned):
        raise SpriteBuildError(f"expected 6-digit hex color or 'auto', got {value!r}")
    return (int(cleaned[0:2], 16), int(cleaned[2:4], 16), int(cleaned[4:6], 16))


def detect_bg_color(rgb):
    """Sample image corners and pick the median corner color as background."""
    corners = np.array([rgb[0, 0], rgb[0, -1], rgb[-1, 0], rgb[-1, -1]], dtype=np.int16)
    med = np.median(corners, axis=0).astype(np.int16)
    return (int(med[0]), int(med[1]), int(med[2]))


def key_background_floodfill(im, bg_rgb=None, tolerance=28):
    """Remove exterior background matching bg_rgb within Euclidean tolerance via 4-connected border flood-fill."""
    rgba = np.array(im.convert("RGBA"), dtype=np.uint8)
    rgb = rgba[:, :, :3].astype(np.int32)
    alpha = rgba[:, :, 3]
    if bg_rgb is None:
        corner_alpha = np.array([alpha[0, 0], alpha[0, -1], alpha[-1, 0], alpha[-1, -1]], dtype=np.int16)
        if float(np.median(corner_alpha)) <= 10:
            return rgba
        bg_rgb = detect_bg_color(rgb)
    target = np.array(bg_rgb, dtype=np.int32)
    dist = np.sqrt(np.sum((rgb - target) ** 2, axis=2))
    bg_candidate = (dist <= tolerance) | (alpha <= 10)
    labeled, _ = nd.label(bg_candidate)  # default 4-connectivity preserves enclosed interior details
    border_labels = np.unique(
        np.concatenate([labeled[0, :], labeled[-1, :], labeled[:, 0], labeled[:, -1]])
    )
    border_labels = border_labels[border_labels > 0]
    if border_labels.size:
        is_bg = np.isin(labeled, border_labels)
        rgba[is_bg] = 0
    return rgba


def load_rgba(path, bg_color=None, tolerance=28):
    with Image.open(path) as im:
        if bg_color is not None:
            bg_rgb = None if bg_color.strip().lower() == "auto" else parse_hex_color(bg_color)
            return key_background_floodfill(im, bg_rgb=bg_rgb, tolerance=tolerance)
        return np.array(im.convert("RGBA"), dtype=np.uint8)


def cut(path, count, dilate, bg_color=None, tolerance=28):
    """Return `count` (rgba, x, y) crops. Raises SpriteBuildError when blobs are missing."""
    a = load_rgba(path, bg_color=bg_color, tolerance=tolerance).copy()
    a[a[..., 3] < 12] = 0
    small = a[::2, ::2, 3] > 90
    lab, n = nd.label(nd.binary_dilation(small, iterations=dilate) if dilate else small)
    area = nd.sum(small, lab, range(1, n + 1)) if n else np.array([], dtype=float)
    order = np.argsort(area)[::-1]
    if n < count or area[order[count - 1]] < 4 * (area[order[count]] if n > count else 0):
        print(f"  warning {path.name}: figure/debris sizes are close: {area[order[:count + 2]].astype(int).tolist()}")
    if n < count:
        raise SpriteBuildError(f"{path.name}: found {n} figures, need {count}")
    big = order[:count] + 1
    seeds = np.where(np.isin(lab, big), lab, 0)
    idx = nd.distance_transform_edt(seeds == 0, return_distances=False, return_indices=True)
    own = seeds[idx[0], idx[1]].repeat(2, 0).repeat(2, 1)[:a.shape[0], :a.shape[1]]
    out = []
    for b in big:
        m = (own == b) & (a[..., 3] > 0)
        ys, xs = np.where(m)
        y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
        c = a[y0:y1, x0:x1].copy()
        c[~m[y0:y1, x0:x1]] = 0
        s = nd.find_objects((lab == b).astype(np.uint8))[0]
        out.append({"im": c, "x": x0, "y": y0, "cx": s[1].start + s[1].stop, "bottom": s[0].stop * 2})
    return out


def order_rows(figs, counts):
    """Sort by baseline into rows of the expected sizes, then left to right."""
    figs = sorted(figs, key=lambda f: f["bottom"])
    rows, i = [], 0
    for n in counts:
        rows.append(sorted(figs[i:i + n], key=lambda f: f["cx"]))
        i += n
    for r, s in zip(rows, rows[1:]):
        if max(f["bottom"] for f in r) >= min(f["bottom"] for f in s):
            raise SpriteBuildError("rows overlap: check frame counts in sprites.json")
    return rows


def shrink(im, scale):
    """Premultiplied area resize; returns float RGB and alpha."""
    h, w = im.shape[:2]
    size = (max(1, round(w * scale)), max(1, round(h * scale)))
    f = im.astype(np.float32)
    al = f[..., 3:] / 255
    f[..., :3] *= al
    ch = [np.asarray(Image.fromarray(f[..., k]).resize(size, Image.BOX)) for k in range(4)]
    al = ch[3] / 255
    return np.stack(ch[:3], -1) / np.maximum(al, 1e-3)[..., None], al


def crisp(rgb, al):
    h, w = al.shape
    t = np.tile(BAYER, (h // 4 + 1, w // 4 + 1))[:h, :w]
    solid = al > np.where(al > .5, .5, .12 + t * .5)
    rgb = np.clip((rgb - 128) * 1.08 + 131, 0, 255)
    return np.dstack([rgb, solid * 255]).astype(np.uint8)


def limit_colours(frames, n=48):
    px = np.concatenate([f[f[..., 3] > 0][:, :3] for f in frames])
    pal = Image.fromarray(px[None]).quantize(n, Image.MEDIANCUT, kmeans=2)
    for f in frames:
        q = Image.fromarray(f[..., :3]).quantize(palette=pal, dither=Image.Dither.NONE)
        f[..., :3] = np.asarray(q.convert("RGB"))
        f[f[..., 3] == 0] = 0


def foot_y(f):
    """Lowest row of the biggest connected part, so a stray spark under the boots cannot lift the figure."""
    lab, n = nd.label(f[..., 3] > 0, np.ones((3, 3)))
    if n == 0:
        return max(0, f.shape[0] - 1)
    ys = np.where(lab == 1 + int(np.argmax(nd.sum(f[..., 3] > 0, lab, range(1, n + 1)))))[0]
    return int(ys.max())


def body_x(f):
    """Body centre: median column of solid pixels in the upper body, which ignores staff tips and spell effects."""
    al = f[..., 3] > 0
    h = al.shape[0]
    xs = np.where(al[int(h * .25):])[1]
    if xs.size == 0:
        xs = np.where(al)[1]
    return float(np.median(xs)) if xs.size else f.shape[1] / 2.0


def puppet(stand, run):
    """Stop-gap idle and walk cycles synthesized from a single standing pose by shifting the torso and swinging legs."""
    h, w = stand.shape[:2]

    def shift_top(im, cut_y, dy):
        o = np.zeros_like(im)
        o[cut_y:] = im[cut_y:]
        top = im[:cut_y]
        o[dy:cut_y] = top[:cut_y - dy] if dy else top
        return o

    idle = [stand, stand, shift_top(stand, int(h * .62), 1), shift_top(stand, int(h * .62), 1)]
    r, g, b, al = (stand[..., k].astype(int) for k in range(4))
    yy, xx = np.mgrid[:h, :w]
    hem = int(h * .76)
    boots = (al > 0) & (yy >= hem) & (r > g + 4) & (xx < w * .72)
    if not boots.any():
        boots = (al > 0) & (yy >= hem)
    cols = np.where(boots.any(0))[0]
    if cols.size == 0 or h <= hem:
        walk = [shift_top(stand, max(1, hem - 2), 1) if i % 3 == 0 else stand.copy() for i in range(6)]
        return idle, walk
    mid = (cols.min() + cols.max()) / 2
    walk = []
    for i in range(6):
        ph = i / 6 * 2 * math.pi
        o = stand.copy()
        o[boots] = 0
        legs = np.zeros_like(stand)
        for leg, sign in ((boots & (xx < mid), 1), (boots & (xx >= mid), -1)):
            swing, lift = sign * math.sin(ph) * 5, max(0, sign * math.cos(ph)) * 3
            for y, x in zip(*np.where(leg)):
                k = (y - hem) / (h - hem)
                ny, nx = int(round(y - lift * k)), int(round(x + swing * k))
                if 0 <= ny < h and 0 <= nx < w:
                    legs[ny, nx] = stand[y, x]
        # fill single-pixel cracks the shear leaves inside the leg
        hole = nd.binary_closing(legs[..., 3] > 0, iterations=1) & (legs[..., 3] == 0)
        if hole.any() and (legs[..., 3] > 0).any():
            ix = nd.distance_transform_edt(legs[..., 3] == 0, return_distances=False, return_indices=True)
            legs[hole] = legs[ix[0][hole], ix[1][hole]]
        o = np.where(o[..., 3:] > 0, o, legs)
        walk.append(shift_top(o, max(1, hem - 2), 1) if i % 3 == 0 else o)
    return idle, walk


def pack(cid, rows, fps, meta, out_dir=OUT):
    """Rows of (frame, anchor_x, anchor_y) to one PNG with equal cells."""
    al = [x for r in rows.values() for x in r]
    L = math.ceil(max(x for _, x, _ in al)) + 1
    R = math.ceil(max(f.shape[1] - x for f, x, _ in al)) + 1
    T = math.ceil(max(y for _, _, y in al)) + 1
    B = math.ceil(max(f.shape[0] - y for f, _, y in al)) + 1
    W, H = L + R, T + B
    sheet = np.zeros((H * len(rows), W * max(map(len, rows.values())), 4), np.uint8)
    for r, fr in enumerate(rows.values()):
        for c, (f, x, y) in enumerate(fr):
            X, Y = c * W + L - round(x), r * H + T - round(y)
            sheet[Y:Y + f.shape[0], X:X + f.shape[1]] = f
    out_dir.mkdir(parents=True, exist_ok=True)
    Image.fromarray(sheet).save(out_dir / f"{cid}.png", optimize=True)
    return {
        **meta,
        "frameW": W,
        "frameH": H,
        "anchorX": L,
        "anchorY": T,
        "poses": {p: {"row": i, "frames": len(rows[p]), "fps": fps[p]} for i, p in enumerate(rows)},
    }


def slice_hd_components(rgba, min_area=1200, bridge_radius=4):
    """Find trimmed 8-connected sprite components at source resolution, sorted in reading order."""
    alpha_mask = rgba[:, :, 3] > 0
    if bridge_radius > 0:
        k = 2 * bridge_radius + 1
        bridged = nd.binary_dilation(alpha_mask, structure=np.ones((k, k), dtype=bool))
    else:
        bridged = alpha_mask
    labeled, _ = nd.label(bridged, structure=np.ones((3, 3), dtype=bool))
    items = []
    for idx, sl in enumerate(nd.find_objects(labeled), start=1):
        if sl is None:
            continue
        y0, y1 = sl[0].start, sl[0].stop
        x0, x1 = sl[1].start, sl[1].stop
        comp = labeled[y0:y1, x0:x1] == idx
        sub = alpha_mask[y0:y1, x0:x1] & comp
        ys, xs = np.nonzero(sub)
        if ys.size == 0:
            continue
        ty0, ty1 = int(ys.min()), int(ys.max()) + 1
        tx0, tx1 = int(xs.min()), int(xs.max()) + 1
        tw, th = tx1 - tx0, ty1 - ty0
        if tw * th < min_area or int(ys.size) < max(16, min_area // 8):
            continue
        box = (x0 + tx0, y0 + ty0, x0 + tx1, y0 + ty1)
        items.append((box, sub[ty0:ty1, tx0:tx1].copy()))
    if not items:
        return []
    row_band = max(48, int(np.median([b[3] - b[1] for b, _ in items]) * 0.6))
    items.sort(key=lambda item: (item[0][1], item[0][0]))
    rows = []
    for item in items:
        b = item[0]
        if not rows:
            rows.append([item])
            continue
        cur_row = rows[-1]
        row_y0 = cur_row[0][0][1]
        row_y1 = max(it[0][3] for it in cur_row)
        if (b[1] - row_y0 <= row_band) or (min(b[3], row_y1) - max(b[1], row_y0) > 0):
            cur_row.append(item)
        else:
            rows.append([item])
    ordered = []
    for row in rows:
        row.sort(key=lambda item: item[0][0])
        ordered.extend(row)
    return ordered


def slice_hd_boxes(rgba, min_area=1200, bridge_radius=4):
    """Find trimmed 8-connected sprite boxes at source resolution, sorted in reading order."""
    return [box for box, _ in slice_hd_components(rgba, min_area=min_area, bridge_radius=bridge_radius)]


def plan_hd_stems(entries):
    """Map each entry ID to a case-insensitively unique output stem for --hd sheets."""
    raw_stems = {}
    counts = Counter()
    for eid, entry in entries.items():
        if isinstance(entry, dict) and isinstance(entry.get("src"), str):
            stem = Path(entry["src"]).stem
            raw_stems[eid] = stem
            counts[stem.lower()] += 1
    stems, seen = {}, set()
    for eid, stem in raw_stems.items():
        if counts[stem.lower()] == 1 and stem.lower() not in seen:
            cand = stem
        else:
            safe_id = "".join(ch if (ch.isalnum() or ch in "-_") else "_" for ch in str(eid)).strip("_") or "sheet"
            cand = f"{stem}_{safe_id}" if safe_id.lower() != stem.lower() else stem
            if cand.lower() in seen:
                n = 2
                while f"{cand}_{n}".lower() in seen:
                    n += 1
                cand = f"{cand}_{n}"
        seen.add(cand.lower())
        stems[eid] = cand
    return stems


def export_hd_sheet(cid, entry, src_dir, out_dir, bg_color=None, tolerance=28, bridge_radius=4, min_area=1200, output_stem=None):
    """Preserve source resolution and lossless RGBA, writing bottom-center-pivoted slices + <stem>_manifest.json."""
    src_path = src_dir / entry["src"]
    effective_bg = bg_color if bg_color is not None else entry.get("bg_color")
    rgba = load_rgba(src_path, bg_color=effective_bg, tolerance=tolerance)
    components = slice_hd_components(rgba, min_area=min_area, bridge_radius=bridge_radius)
    if not components:
        raise SpriteBuildError(f"{src_path.name}: found 0 sprites in --hd mode (min_area={min_area})")
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = output_stem or src_path.stem
    sprites = []
    for idx, ((x0, y0, x1, y1), comp_mask) in enumerate(components):
        crop_arr = rgba[y0:y1, x0:x1].copy()
        crop_arr[~comp_mask] = 0
        crop = Image.fromarray(crop_arr, mode="RGBA")
        out_name = f"{stem}_{idx:02d}.png"
        crop.save(out_dir / out_name, format="PNG")
        w, h = x1 - x0, y1 - y0
        sprites.append({
            "index": idx,
            "file": out_name,
            "source_sheet": src_path.name,
            "region": {"x": int(x0), "y": int(y0), "w": int(w), "h": int(h)},
            "pivot": {"x": round(w / 2.0, 2), "y": int(h)},
        })
    manifest_name = f"{stem}_manifest.json"
    manifest = {
        "id": cid,
        "mode": "hd",
        "source": entry["src"],
        "source_resolution": {"w": int(rgba.shape[1]), "h": int(rgba.shape[0])},
        "filter_mode": "Nearest",
        "compression": "Lossless",
        "sprites": sprites,
    }
    if "name" in entry:
        manifest["name"] = entry["name"]
    (out_dir / manifest_name).write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return {
        "name": entry.get("name", cid),
        "source": entry["src"],
        "mode": "hd",
        "manifest": manifest_name,
        "count": len(sprites),
    }


def character(cid, c, src_dir=SRC, out_dir=OUT, opts=None):
    """Build one character sheet; returns (cid, meta, None) on success or (cid, None, error) on failure."""
    opts = opts or {}
    try:
        if opts.get("hd"):
            meta = export_hd_sheet(
                cid,
                c,
                src_dir,
                out_dir,
                bg_color=opts.get("bg_color"),
                tolerance=opts.get("tolerance", 28),
                bridge_radius=opts.get("bridge_radius", 4),
                min_area=opts.get("min_area", 1200),
                output_stem=(opts.get("hd_stems") or {}).get(cid),
            )
            return cid, meta, None
        counts = [r[1] for r in c["rows"]]
        effective_bg = opts.get("bg_color") if opts.get("bg_color") is not None else c.get("bg_color")
        dilate = c.get("dilate", 0)
        figs = cut(src_dir / c["src"], sum(counts), dilate, bg_color=effective_bg, tolerance=opts.get("tolerance", 28))
        if "grid" in c:
            rows = [[f] for r in order_rows(figs, [c["grid"][1]] * c["grid"][0]) for f in r]
        else:
            rows = order_rows(figs, counts)
        scale = c["height"] / rows[0][0]["im"].shape[0]
        small = [[crisp(*shrink(f["im"], scale)) for f in r] for r in rows]
        limit_colours([f for r in small for f in r])
        out, fps = {}, {}
        for (pose, _, rate), r, src in zip(c["rows"], small, rows):
            base = max(f["y"] + f["im"].shape[0] for f in src)
            out[pose] = [
                (f, body_x(f), f.shape[0] - 1 + (base - s["y"] - s["im"].shape[0]) * scale if c.get("float") else foot_y(f))
                for f, s in zip(r, src)
            ]
            fps[pose] = rate
        meta = {"name": c["name"], "source": c["src"]}
        if c.get("puppet"):
            idle, walk = puppet(out["stand"][0][0], out["run"][0][0])
            ax, ay = out["stand"][0][1:]
            out = {
                "idle": [(f, ax, ay) for f in idle],
                "walk": [(f, ax, ay) for f in walk],
                "run": out["run"],
                "cast": [out["stand"][0], out["banish"][0], out["banish"][0], out["banish"][0]],
                "bell": out["bell"],
            }
            fps = {"idle": 4, "walk": 9, "run": 1, "cast": 9, "bell": 1}
            meta["synthetic"] = ["idle", "walk", "cast"]
        return cid, pack(cid, out, fps, meta, out_dir=out_dir), None
    except (SpriteBuildError, OSError, KeyError, ValueError) as exc:
        return cid, None, str(exc)


def props(pid, p, src_dir=SRC, out_dir=OUT, opts=None):
    """Build one prop sheet; returns (pid, result_dict, None) on success or (pid, None, error) on failure."""
    opts = opts or {}
    try:
        props_out = out_dir.parent / "props"
        if opts.get("hd"):
            meta = export_hd_sheet(
                pid,
                p,
                src_dir,
                props_out,
                bg_color=opts.get("bg_color"),
                tolerance=opts.get("tolerance", 28),
                bridge_radius=opts.get("bridge_radius", 4),
                min_area=opts.get("min_area", 1200),
                output_stem=(opts.get("hd_stems") or {}).get(pid),
            )
            return pid, {pid: meta}, None
        n = p.get("count") or p["grid"][0] * p["grid"][1]
        effective_bg = opts.get("bg_color") if opts.get("bg_color") is not None else p.get("bg_color")
        dilate = p.get("dilate", 0)
        figs = cut(src_dir / p["src"], n, dilate, bg_color=effective_bg, tolerance=opts.get("tolerance", 28))
        figs = (
            [f for r in order_rows(figs, [p["grid"][1]] * p["grid"][0]) for f in r]
            if "grid" in p
            else sorted(figs, key=lambda f: -f["im"].shape[0])
        )
        names = p.get("names") or [str(i + 1) for i in range(n)]
        fr = [crisp(*shrink(f["im"], p["scale"])) for f in figs]
        limit_colours(fr)
        res = {}
        props_out.mkdir(parents=True, exist_ok=True)
        for name, f in zip(names, fr):
            Image.fromarray(f).save(props_out / f"{pid}-{name}.png", optimize=True)
            res[f"{pid}-{name}"] = {"w": f.shape[1], "h": f.shape[0], "source": p["src"]}
        return pid, res, None
    except (SpriteBuildError, OSError, KeyError, ValueError) as exc:
        return pid, None, str(exc)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only", default="", help="comma-separated character/prop IDs to build")
    ap.add_argument("--root", type=Path, default=ROOT, help="repo root (defaults to script's parents[2])")
    ap.add_argument("--config", type=Path, default=None, help="path to sprites.json config")
    ap.add_argument("--out", type=Path, default=None, help="output directory for built sprites")
    ap.add_argument("--hd", action="store_true", help="preserve source resolution, write lossless slices + <stem>_manifest.json")
    ap.add_argument("--bg-color", default=None, help="border flood-fill background hex color (e.g. #E5DEC9) or 'auto'")
    ap.add_argument("--tolerance", type=int, default=28, help="RGB Euclidean distance tolerance for --bg-color keying")
    ap.add_argument("--bridge-radius", type=int, default=4, help="dilation radius to bridge loose sprite parts in --hd mode")
    ap.add_argument("--min-area", type=int, default=1200, help="minimum component bbox area in --hd mode")
    ap.add_argument("--workers", type=int, default=4, help="parallel worker processes")
    args = ap.parse_args(argv)

    only = set(filter(None, args.only.split(",")))
    root = args.root.resolve()
    src_dir = root / "raw-inputs/sorted"
    out_dir = args.out.resolve() if args.out else (root / "assets/game/sprites")
    config_path = args.config.resolve() if args.config else (Path(__file__).parent / "sprites.json")

    try:
        cfg = json.loads(config_path.read_text(encoding="utf-8"))
        if (
            not isinstance(cfg, dict)
            or ("characters" not in cfg and "props" not in cfg)
            or not isinstance(cfg.get("characters", {}), dict)
            or not isinstance(cfg.get("props", {}), dict)
        ):
            raise ValueError("expected JSON object with dict 'characters'/'props' keys")
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(f"ERROR: failed to read sprite config {config_path.name}: {exc}", file=sys.stderr)
        sys.exit(1)

    opts = {
        "hd": args.hd,
        "bg_color": args.bg_color,
        "tolerance": args.tolerance,
        "bridge_radius": args.bridge_radius,
        "min_area": args.min_area,
    }
    man = out_dir / "sprites.json"
    if man.exists():
        try:
            data = json.loads(man.read_text(encoding="utf-8"))
            if (
                not isinstance(data, dict)
                or not isinstance(data.get("characters"), dict)
                or not isinstance(data.get("props"), dict)
            ):
                raise ValueError("expected JSON object with dict 'characters' and 'props' keys")
        except (OSError, json.JSONDecodeError, ValueError) as exc:
            print(f"ERROR: failed to read sprite manifest {man.name}: {exc}", file=sys.stderr)
            sys.exit(1)
    else:
        data = {"characters": {}, "props": {}}

    chars_cfg = cfg.get("characters", {})
    props_cfg = cfg.get("props", {})
    char_opts = {**opts, "hd_stems": plan_hd_stems(chars_cfg)}
    prop_opts = {**opts, "hd_stems": plan_hd_stems(props_cfg)}

    char_items = [(k, v) for k, v in chars_cfg.items() if not only or k in only]
    prop_items = [(k, v) for k, v in props_cfg.items() if not only or k in only]

    if args.workers <= 1:
        c_results = [character(k, v, src_dir, out_dir, char_opts) for k, v in char_items]
        p_results = [props(k, v, src_dir, out_dir, prop_opts) for k, v in prop_items]
    else:
        with ProcessPoolExecutor(args.workers) as ex:
            cs = [ex.submit(character, k, v, src_dir, out_dir, char_opts) for k, v in char_items]
            ps = [ex.submit(props, k, v, src_dir, out_dir, prop_opts) for k, v in prop_items]
            c_results = [f.result() for f in cs]
            p_results = [f.result() for f in ps]

    errors = []
    for k, m, err in c_results:
        if err:
            errors.append(f"character {k}: {err}")
        else:
            data["characters"][k] = m
            if m.get("mode") == "hd":
                print(k, "HD", m["count"], "slices ->", m["manifest"])
            else:
                print(k, m["frameW"], "x", m["frameH"], {p: v["frames"] for p, v in m["poses"].items()})

    for k, r, err in p_results:
        if err:
            errors.append(f"prop {k}: {err}")
        else:
            data["props"].update(r)
            if args.hd:
                print(k, "HD", r[k]["count"], "slices ->", r[k]["manifest"])
            else:
                print({pk: (pv["w"], pv["h"]) for pk, pv in r.items()})

    if errors:
        for msg in errors:
            print(f"ERROR: {msg}", file=sys.stderr)
        sys.exit(1)

    out_dir.mkdir(parents=True, exist_ok=True)
    data["characters"] = {k: data["characters"][k] for k in cfg.get("characters", {}) if k in data["characters"]}
    man.write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
