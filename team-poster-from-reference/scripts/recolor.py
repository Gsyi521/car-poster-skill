#!/usr/bin/env python3
"""Paint-colour correction of the cut-out car.

Image generators often drift from the real paint colour.  This shifts the
BODY pixels (not wheels, glass-black, tyres, highlights) in CIE-Lab so that a
flat door panel lands exactly on the target colour, keeping all shading.

  python3 scripts/recolor.py assets/car_cut.png assets/car_final.png --target "#7BA5C3"
        [--sample x0,y0,x1,y1] [--chroma-radius 20] [--no-protect-wheels]

--sample: box (output-px) of a FLAT body area; default = door area
          (x 42-61 %, y 55-68 % of the image).  'median' = median of ALL body pixels
          (wheels/glass-below-sill excluded) - use it for glossy/carbon/black cars where
          a single door box varies a lot.
--sample-only (or omit --target): no recolouring; record the body median as body_hex.
          For cars whose generated colour is already the real paint (black, carbon, white).
It prints the sampled colour before/after and writes body_hex into
<out>.meta.json (compose.py can use  "color": "auto"  for the top block).
Use the real paint colour of the car (look up the official colour name + hex;
screens differ, so choose a hex whose rendering looks like the name).
"""
import sys, json, argparse, os, shutil
import numpy as np
from PIL import Image


def rgb2lab(p):
    s = p / 255.0
    f = lambda c: np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    r, g, b = f(s[..., 0]), f(s[..., 1]), f(s[..., 2])
    x = (r * .4124 + g * .3576 + b * .1805) / .95047
    y = (r * .2126 + g * .7152 + b * .0722)
    z = (r * .0193 + g * .1192 + b * .9505) / 1.08883
    h = lambda t: np.where(t > .008856, np.cbrt(t), 7.787 * t + 16 / 116)
    fx, fy, fz = h(x), h(y), h(z)
    return np.stack([116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz)], -1)


def lab2rgb(lab):
    L, a, b = lab[..., 0], lab[..., 1], lab[..., 2]
    fy = (L + 16) / 116; fx = a / 500 + fy; fz = fy - b / 200
    gi = lambda t: np.where(t ** 3 > .008856, t ** 3, (t - 16 / 116) / 7.787)
    x, y, z = gi(fx) * .95047, gi(fy), gi(fz) * 1.08883
    r = x * 3.2406 - y * 1.5372 - z * .4986
    g = -x * .9689 + y * 1.8758 + z * .0415
    bb = x * .0557 - y * .2040 + z * 1.0570
    c = lambda v: np.where(v <= .0031308, 12.92 * np.clip(v, 0, None), 1.055 * np.power(np.clip(v, 0, None), 1 / 2.4) - .055)
    return np.clip(np.stack([c(r), c(g), c(bb)], -1) * 255, 0, 255)


def hex2rgb(h):
    h = h.lstrip('#')
    return np.array([int(h[i:i + 2], 16) for i in (0, 2, 4)], float)


def sample(arr, box):
    x0, y0, x1, y1 = box
    reg = arr[y0:y1, x0:x1]
    m = reg[..., 3] > 200
    return np.median(reg[m][:, :3], 0)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('src'); ap.add_argument('dst')
    ap.add_argument('--target', help='hex the body paint must become; omit (or use --sample-only) when the generated colour is already right')
    ap.add_argument('--sample-only', action='store_true',
                    help='no recolouring: copy src->dst and record the body colour (median of all body pixels) as body_hex. '
                         'Use for black/carbon/white cars whose generated colour is already correct.')
    ap.add_argument('--sample', help="x0,y0,x1,y1 box of a flat body area, or 'median' = median of all body pixels (wheels excluded)")
    ap.add_argument('--chroma-radius', type=float, default=20.0, help='max a/b distance from the sampled paint that still counts as body')
    ap.add_argument('--no-protect-wheels', action='store_true')
    n = ap.parse_args()
    im = Image.open(n.src).convert('RGBA')
    arr = np.array(im).astype(np.float32)
    H, W = arr.shape[:2]
    meta_path = n.src.rsplit('.', 1)[0] + '.meta.json'
    meta = json.load(open(meta_path)) if os.path.exists(meta_path) else {}
    use_median = n.sample == 'median' or (n.sample is None and (n.sample_only or not n.target))
    if use_median:
        yy, xx = np.mgrid[0:H, 0:W]
        m = arr[..., 3] > 200
        for cx, cy, r in meta.get('wheels') or []:
            m &= ((xx - cx) ** 2 + (yy - cy) ** 2) > (r * 1.05) ** 2
        m &= yy < (meta.get('sill_y') or 0.82 * H)
        src_rgb = np.median(arr[m][:, :3], 0)
        box = 'body-median'
    else:
        box = [int(v) for v in n.sample.split(',')] if n.sample else [int(.42 * W), int(.55 * H), int(.61 * W), int(.68 * H)]
        src_rgb = sample(arr, box)
    hx = lambda c: '#%02X%02X%02X' % tuple(int(round(v)) for v in c)
    if n.sample_only or not n.target:
        Image.fromarray(arr.astype(np.uint8)).save(n.dst)
        meta['body_hex'] = hx(src_rgb)
        json.dump(meta, open(n.dst.rsplit('.', 1)[0] + '.meta.json', 'w'), indent=1)
        print('sample-only: body colour', hx(src_rgb), '-> use "color": "auto" in params.json (no recolouring done)')
        return
    tgt = hex2rgb(n.target)
    lab = rgb2lab(arr[..., :3])
    mid = rgb2lab(src_rgb[None])[0]
    tl = rgb2lab(tgt[None])[0]
    dab = np.sqrt((lab[..., 1] - mid[1]) ** 2 + (lab[..., 2] - mid[2]) ** 2)
    w = np.clip(1 - dab / n.chroma_radius, 0, 1) ** 0.7
    w *= np.clip((95 - lab[..., 0]) / 25, 0, 1)       # highlights stay
    # blacks (tyres, trim, glass) stay - but for a DARK paint (black/carbon) the protection must sit
    # below the paint's own lightness, otherwise the body cannot reach the target
    lb = min(28.0, max(0.0, min(mid[0], tl[0]) - 12))
    ramp = max(5.0, min(22.0, min(mid[0], tl[0]) - lb))
    w *= np.clip((lab[..., 0] - lb) / ramp, 0, 1)
    w *= (arr[..., 3] > 0)
    if meta.get('wheels') and not n.no_protect_wheels:
        yy, xx = np.mgrid[0:H, 0:W]
        for cx, cy, r in meta['wheels']:
            w[((xx - cx) ** 2 + (yy - cy) ** 2) <= (r * 0.98) ** 2] = 0
    if use_median:
        ws = 1.0
    else:
        x0_, y0_, x1_, y1_ = box
        ws = float(np.median(w[y0_:y1_, x0_:x1_][arr[y0_:y1_, x0_:x1_, 3] > 200])) if True else 1.0
    ws = max(ws, 0.3)
    shift = (tl - mid) / ws
    best = None
    for it in range(12):                                # iterate until the sample lands on the target
        new = lab.copy()
        new[..., 0] += w * shift[0]
        new[..., 1] += w * shift[1]
        new[..., 2] += w * shift[2]
        out = arr.copy()
        out[..., :3] = lab2rgb(new)
        out = out.astype(np.uint8)
        if use_median:
            m2 = (out[..., 3] > 200)
            yy2, xx2 = np.mgrid[0:H, 0:W]
            for cx, cy, r in meta.get('wheels') or []:
                m2 &= ((xx2 - cx) ** 2 + (yy2 - cy) ** 2) > (r * 1.05) ** 2
            m2 &= yy2 < (meta.get('sill_y') or 0.82 * H)
            g_ = np.median(out[m2][:, :3].astype(np.float32), 0)
        else:
            g_ = sample(out.astype(np.float32), box)
        err = tl - rgb2lab(g_[None].astype(np.float64))[0]
        d_ = np.abs(tgt - np.round(g_)).sum()
        if best is None or d_ < best[0]:
            best = (d_, out.copy(), g_.copy())
        if d_ == 0:
            break
        shift = shift + err / ws
    _, out, got = best
    Image.fromarray(out).save(n.dst)
    meta['body_hex'] = hx(got)
    json.dump(meta, open(n.dst.rsplit('.', 1)[0] + '.meta.json', 'w'), indent=1)
    print('sample box', box, 'before', hx(src_rgb), 'after', hx(got), 'target', n.target.upper())
    print('top block colour -> use', hx(got), '(or "auto" in params.json)')


if __name__ == '__main__':
    main()
