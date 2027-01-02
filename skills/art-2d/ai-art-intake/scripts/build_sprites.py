# /// script
# requires-python = ">=3.11"
# dependencies = ["pillow>=11", "numpy>=2", "scipy>=1.14"]
# ///
"""Cut AI-made transparent sheets into 16-bit runtime sprites (assets/game/sprites/<id>.png + sprites.json).

  uv run tools/assets/build_sprites.py [--only elder,sheep]

AI sheets are not on a real grid, so frames are found by alpha: the largest blobs are the figures, and every loose
pixel (glow, sparks) goes to the nearest figure. Frames share one scale and are aligned on the feet and body centre.
Colours are reduced to 48 per character and soft alpha becomes an ordered dither, so there are no blurry edges.
"""
import argparse, json, math, sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import numpy as np
from PIL import Image
from scipy import ndimage as nd

ROOT = Path(__file__).resolve().parents[2]
SRC, OUT = ROOT / "raw-inputs/sorted", ROOT / "assets/game/sprites"
BAYER = (np.array([[0,8,2,10],[12,4,14,6],[3,11,1,9],[15,7,13,5]]) + .5) / 16

def cut(path, count, dilate):
    """Return `count` (rgba, x, y) crops. Fails loudly when blobs are missing or merged."""
    a = np.asarray(Image.open(path).convert("RGBA")).copy()
    a[a[..., 3] < 12] = 0
    small = a[::2, ::2, 3] > 90
    lab, n = nd.label(nd.binary_dilation(small, iterations=dilate) if dilate else small)
    area = nd.sum(small, lab, range(1, n + 1))
    order = np.argsort(area)[::-1]
    if n < count or area[order[count - 1]] < 4 * (area[order[count]] if n > count else 0):
        print(f"  warning {path.name}: figure/debris sizes are close: {area[order[:count + 2]].astype(int).tolist()}")
    if n < count: sys.exit(f"{path.name}: found {n} figures, need {count}")
    big = order[:count] + 1
    seeds = np.where(np.isin(lab, big), lab, 0)
    idx = nd.distance_transform_edt(seeds == 0, return_distances=False, return_indices=True)
    own = seeds[idx[0], idx[1]].repeat(2, 0).repeat(2, 1)[:a.shape[0], :a.shape[1]]
    out = []
    for b in big:
        m = (own == b) & (a[..., 3] > 0)
        ys, xs = np.where(m)
        y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
        c = a[y0:y1, x0:x1].copy(); c[~m[y0:y1, x0:x1]] = 0
        s = nd.find_objects((lab == b).astype(np.uint8))[0]
        out.append({"im": c, "x": x0, "y": y0, "cx": s[1].start + s[1].stop, "bottom": s[0].stop * 2})
    return out

def order_rows(figs, counts):
    """Sort by baseline into rows of the expected sizes, then left to right."""
    figs = sorted(figs, key=lambda f: f["bottom"]); rows, i = [], 0
    for n in counts: rows.append(sorted(figs[i:i + n], key=lambda f: f["cx"])); i += n
    for r, s in zip(rows, rows[1:]):
        if max(f["bottom"] for f in r) >= min(f["bottom"] for f in s): sys.exit("rows overlap: check frame counts in sprites.json")
    return rows

def shrink(im, scale):
    """Premultiplied area resize; returns float RGB and alpha."""
    h, w = im.shape[:2]; size = (max(1, round(w * scale)), max(1, round(h * scale)))
    f = im.astype(np.float32); al = f[..., 3:] / 255; f[..., :3] *= al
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
        f[..., :3] = np.asarray(q.convert("RGB")); f[f[..., 3] == 0] = 0

def foot_y(f):
    """Lowest row of the biggest connected part, so a stray spark under the boots cannot lift the figure."""
    lab, n = nd.label(f[..., 3] > 0, np.ones((3, 3)))
    ys = np.where(lab == 1 + int(np.argmax(nd.sum(f[..., 3] > 0, lab, range(1, n + 1)))))[0]
    return int(ys.max())

def body_x(f):
    """Body centre: median column of solid pixels in the upper body, which ignores the staff tip and spell effects."""
    al = f[..., 3] > 0; h = al.shape[0]
    xs = np.where(al[int(h * .25):])[1]
    return float(np.median(xs))

def puppet(stand, run):
    """Stop-gap St Patrick cycles from single poses: breathing idle, and a walk made by swinging the boots of the standing pose."""
    h, w = stand.shape[:2]
    def shift_top(im, cut, dy):
        o = np.zeros_like(im); o[cut:] = im[cut:]; top = im[:cut]
        o[dy:cut] = top[:cut - dy] if dy else top; return o
    idle = [stand, stand, shift_top(stand, int(h * .62), 1), shift_top(stand, int(h * .62), 1)]
    r, g, b, al = (stand[..., k].astype(int) for k in range(4))
    yy, xx = np.mgrid[:h, :w]; hem = int(h * .76)
    boots = (al > 0) & (yy >= hem) & (r > g + 4) & (xx < w * .72)
    cols = np.where(boots.any(0))[0]; mid = (cols.min() + cols.max()) / 2
    walk = []
    for i in range(6):
        ph = i / 6 * 2 * math.pi; o = stand.copy(); o[boots] = 0
        legs = np.zeros_like(stand)
        for leg, sign in ((boots & (xx < mid), 1), (boots & (xx >= mid), -1)):
            swing, lift = sign * math.sin(ph) * 5, max(0, sign * math.cos(ph)) * 3
            for y, x in zip(*np.where(leg)):
                k = (y - hem) / (h - hem); ny, nx = int(round(y - lift * k)), int(round(x + swing * k))
                if 0 <= ny < h and 0 <= nx < w: legs[ny, nx] = stand[y, x]
        # fill single-pixel cracks the shear leaves inside the leg
        hole = nd.binary_closing(legs[..., 3] > 0, iterations=1) & (legs[..., 3] == 0)
        ix = nd.distance_transform_edt(legs[..., 3] == 0, return_distances=False, return_indices=True)
        legs[hole] = legs[ix[0][hole], ix[1][hole]]
        o = np.where(o[..., 3:] > 0, o, legs)
        walk.append(shift_top(o, hem - 2, 1) if i % 3 == 0 else o)
    return idle, walk

def pack(cid, rows, fps, meta):
    """Rows of (frame, anchor_x, anchor_y) to one PNG with equal cells."""
    al = [x for r in rows.values() for x in r]
    L = math.ceil(max(x for _, x, _ in al)) + 1; R = math.ceil(max(f.shape[1] - x for f, x, _ in al)) + 1
    T = math.ceil(max(y for _, _, y in al)) + 1; B = math.ceil(max(f.shape[0] - y for f, _, y in al)) + 1
    W, H = L + R, T + B; sheet = np.zeros((H * len(rows), W * max(map(len, rows.values())), 4), np.uint8)
    for r, fr in enumerate(rows.values()):
        for c, (f, x, y) in enumerate(fr):
            X, Y = c * W + L - round(x), r * H + T - round(y); sheet[Y:Y + f.shape[0], X:X + f.shape[1]] = f
    OUT.mkdir(parents=True, exist_ok=True)
    Image.fromarray(sheet).save(OUT / f"{cid}.png", optimize=True)
    return cid, {**meta, "frameW": W, "frameH": H, "anchorX": L, "anchorY": T,
                 "poses": {p: {"row": i, "frames": len(rows[p]), "fps": fps[p]} for i, p in enumerate(rows)}}

def character(cid, c):
    counts = [r[1] for r in c["rows"]]
    figs = cut(SRC / c["src"], sum(counts), c["dilate"])
    if "grid" in c: rows = [[f] for r in order_rows(figs, [c["grid"][1]] * c["grid"][0]) for f in r]
    else: rows = order_rows(figs, counts)
    scale = c["height"] / rows[0][0]["im"].shape[0]
    small = [[crisp(*shrink(f["im"], scale)) for f in r] for r in rows]
    limit_colours([f for r in small for f in r])
    out, fps = {}, {}
    for (pose, _, rate), r, src in zip(c["rows"], small, rows):
        base = max(f["y"] + f["im"].shape[0] for f in src)
        out[pose] = [(f, body_x(f), f.shape[0] - 1 + (base - s["y"] - s["im"].shape[0]) * scale if c.get("float") else foot_y(f)) for f, s in zip(r, src)]
        fps[pose] = rate
    meta = {"name": c["name"], "source": c["src"]}
    if c.get("puppet"):
        idle, walk = puppet(out["stand"][0][0], out["run"][0][0]); ax, ay = out["stand"][0][1:]
        out = {"idle": [(f, ax, ay) for f in idle], "walk": [(f, ax, ay) for f in walk], "run": out["run"],
               "cast": [out["stand"][0], out["banish"][0], out["banish"][0], out["banish"][0]], "bell": out["bell"]}
        fps = {"idle": 4, "walk": 9, "run": 1, "cast": 9, "bell": 1}
        meta["synthetic"] = ["idle", "walk", "cast"]
    return pack(cid, out, fps, meta)

def props(pid, p):
    n = p.get("count") or p["grid"][0] * p["grid"][1]
    figs = cut(SRC / p["src"], n, p["dilate"])
    figs = [f for r in order_rows(figs, [p["grid"][1]] * p["grid"][0]) for f in r] if "grid" in p else sorted(figs, key=lambda f: -f["im"].shape[0])
    names = p.get("names") or [str(i + 1) for i in range(n)]
    fr = [crisp(*shrink(f["im"], p["scale"])) for f in figs]; limit_colours(fr)
    res = {}
    (OUT.parent / "props").mkdir(parents=True, exist_ok=True)
    for name, f in zip(names, fr):
        Image.fromarray(f).save(OUT.parent / f"props/{pid}-{name}.png", optimize=True)
        res[f"{pid}-{name}"] = {"w": f.shape[1], "h": f.shape[0], "source": p["src"]}
    return res

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--only", default=""); only = set(filter(None, ap.parse_args().only.split(",")))
    cfg = json.loads((Path(__file__).parent / "sprites.json").read_text())
    man = OUT / "sprites.json"; data = json.loads(man.read_text()) if man.exists() else {"characters": {}, "props": {}}
    with ProcessPoolExecutor(4) as ex:
        cs = [ex.submit(character, k, v) for k, v in cfg["characters"].items() if not only or k in only]
        ps = [ex.submit(props, k, v) for k, v in cfg["props"].items() if not only or k in only]
        for f in cs: k, m = f.result(); data["characters"][k] = m; print(k, m["frameW"], "x", m["frameH"], {p: v["frames"] for p, v in m["poses"].items()})
        for f in ps: r = f.result(); data["props"].update(r); print({k: (v["w"], v["h"]) for k, v in r.items()})
    data["characters"] = {k: data["characters"][k] for k in cfg["characters"] if k in data["characters"]}
    man.write_text(json.dumps(data, indent=1) + "\n")

if __name__ == "__main__": main()
