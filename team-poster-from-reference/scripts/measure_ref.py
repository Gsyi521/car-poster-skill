#!/usr/bin/env python3
"""Measure a reference poster and print a JSON layout spec.

usage: python3 scripts/measure_ref.py reference.jpg [--out spec.json]

Finds: canvas size, flat background colour, top colour block (colour, height,
bottom-corner radius), every content "band" below the block (bbox + column
segments, e.g. logo / slash / words in the brand row), text colour, and the
car/graphic band (graphic top, car bottom measured by dark tyre pixels, car
x-extent).  Everything is in pixels of the input image plus % of canvas.
Importable: from measure_ref import measure
"""
import sys, json, argparse
import numpy as np
from PIL import Image


def hexc(c):
    return '#%02X%02X%02X' % tuple(int(v) for v in c)


def runs(mask1d, gap=0):
    idx = np.where(mask1d)[0]
    if len(idx) == 0:
        return []
    out = []
    s = p = idx[0]
    for i in idx[1:]:
        if i > p + gap + 1:
            out.append((int(s), int(p)))
            s = i
        p = i
    out.append((int(s), int(p)))
    return out


def fit_corner_radius(a, top_color, bh):
    """Fit the radius of the block's bottom-left corner from the left-edge profile."""
    W = a.shape[1]
    y0 = max(0, bh - 320)
    ys, xs = [], []
    for y in range(y0, bh):
        row_is_block = np.abs(a[y, :W // 2] - top_color).sum(1) < 60
        idx = np.where(row_is_block)[0]
        ys.append(y)
        xs.append(idx[0] if len(idx) else W // 2)
    ys = np.array(ys, float)
    xs = np.array(xs, float)
    best, best_err = 0, float((xs ** 2).sum())
    for r in range(4, min(320, bh // 2)):
        yc = bh - r
        dy = np.clip(ys - yc, 0, r)
        pred = np.where(ys > yc, r - np.sqrt(np.maximum(r * r - dy * dy, 0)), 0)
        err = float(((pred - xs) ** 2).sum())
        if err < best_err:
            best, best_err = r, err
    return best


def measure_shadow(path, bottom_y, band_x0, band_x1, twin=None):
    """Measure the flat shadow band that ends at the tyre ground line (bottom_y = car.bottom_dark_y).
    Returns colour (mode of the dark neutral pixels in the slot between the wheels), x extents (px and as fractions
    of the car band), bottom edge y at 25/50/75 % of the band, edge softness (rows from 90 % dark to bg at the
    middle) and the number of non-bg pixels below the band (should be 0 = nothing under the tyre line)."""
    a = np.array(Image.open(path).convert('RGB')).astype(int)
    H, W, _ = a.shape
    bg = a[min(H - 1, bottom_y + 40), 5]
    lum = a @ np.array([.299, .587, .114])
    sat = a.max(2) - a.min(2)
    dark = (lum < 120) & (sat < 25)
    # colour: most common dark neutral colour in the 6 rows above the ground line
    reg = a[bottom_y - 8:bottom_y - 2][dark[bottom_y - 8:bottom_y - 2]]
    if len(reg) == 0:
        return None
    vals, cnt = np.unique(reg, axis=0, return_counts=True)
    col = vals[cnt.argmax()]
    if twin is not None:       # result poster: the shadow = pixels that differ from the shadow-free twin
        t = np.array(Image.open(twin).convert('RGB')).astype(int)
        shadow_px = np.abs(a - t).sum(2) > 40
    else:                      # reference: dark neutral pixels (tips of the band lie outside the car)
        shadow_px = dark
    xs = np.where(shadow_px[bottom_y - 12:bottom_y - 3].any(0))[0]
    xs = xs[(xs >= band_x0 - 10) & (xs <= band_x1 + 10)]
    out = {'color': hexc(col), 'x0': int(xs.min()), 'x1': int(xs.max())}
    cw = max(1, band_x1 - band_x0 + 1)
    out['x0_frac'] = round((out['x0'] - band_x0) / cw, 4)
    out['x1_frac'] = round((out['x1'] - band_x0) / cw, 4)
    bots = {}
    for f in (0.25, 0.5, 0.75):
        x = int(band_x0 + f * cw)
        colm = np.where(dark[bottom_y - 30:bottom_y + 15, x])[0]
        bots[str(f)] = int(colm.max() + bottom_y - 30) if len(colm) else None
    out['bottom_y'] = bots
    xm = int(band_x0 + .5 * cw)
    seg = lum[bottom_y - 3:bottom_y + 12, xm]
    edge_rows = int(((seg > col.mean() + 10) & (seg < bg.mean() - 10)).sum())
    out['edge_rows_midpoint'] = edge_rows
    below = np.abs(a[bottom_y + 4:bottom_y + 40, band_x0:band_x1] - bg).sum(2) > 24
    out['nonbg_px_below_tyre_line'] = int(below.sum())
    out['thickness_mid'] = int(((lum[bottom_y - 60:bottom_y + 3, xm + 40] < 60)).sum())   # dark rows incl. sill/slab
    return out


def measure(path, diff_thr=40, row_gap=12, col_gap=14, twin=None):
    a = np.array(Image.open(path).convert('RGB')).astype(int)
    H, W, _ = a.shape
    band = a[int(H * 0.97):].reshape(-1, 3)
    vals, counts = np.unique(band, axis=0, return_counts=True)
    bg = vals[counts.argmax()]
    res = {'width': W, 'height': H, 'bg': hexc(bg)}
    top = a[2, W // 2]
    bh = 0
    if np.abs(top - bg).sum() > 60:
        col = a[:, W // 2]
        diff = np.abs(col - top).sum(1) > 60
        bh = int(np.argmax(diff)) if diff.any() else H
        blk = a[5:max(6, bh - 60), 5:W - 5].reshape(-1, 3)
        res['block'] = {'color': hexc(np.median(blk, 0)), 'height': bh,
                        'height_pct': round(100 * bh / H, 2),
                        'radius': fit_corner_radius(a, top, bh)}
    mask = np.abs(a - bg).sum(2) > diff_thr
    mask[:bh + 2] = False
    rr = runs(mask.any(1), row_gap)
    bands = []
    for y0, y1 in rr:
        sub = mask[y0:y1 + 1]
        cols = np.where(sub.any(0))[0]
        b = {'y0': y0, 'y1': y1, 'h': y1 - y0 + 1, 'x0': int(cols.min()), 'x1': int(cols.max()),
             'cy': round((y0 + y1) / 2, 1), 'cx': round((cols.min() + cols.max()) / 2, 1)}
        b['w'] = b['x1'] - b['x0'] + 1
        if b['h'] < 0.08 * H:  # text-like row: column segments
            segs = []
            for c0, c1 in runs(sub.any(0), col_gap):
                rws = np.where(sub[:, c0:c1 + 1].any(1))[0]
                segs.append({'x0': c0, 'x1': c1, 'y0': int(y0 + rws.min()), 'y1': int(y0 + rws.max()),
                             'w': c1 - c0 + 1, 'h': int(rws.max() - rws.min() + 1)})
            b['segments'] = segs
            px = a[y0:y1 + 1].reshape(-1, 3)
            lum = px @ np.array([.299, .587, .114])
            dark = px[lum <= np.percentile(lum, 5)]
            b['darkest_color'] = hexc(np.median(dark, 0))
            # text colour = dark pixels of the WORD segments only (after logo + slash): the logo may be a
            # different colour (black emblem, multi-colour team lockup) than the title text
            if len(segs) >= 3:
                tx0, tx1 = segs[2]['x0'], segs[-1]['x1']
                tp = a[y0:y1 + 1, tx0:tx1 + 1].reshape(-1, 3)
                tl = tp @ np.array([.299, .587, .114])
                b['text_color'] = hexc(np.median(tp[tl <= np.percentile(tl, 5)], 0))
        bands.append(b)
    res['bands'] = bands
    if bands:
        last = bands[-1]
        lum = a @ np.array([.299, .587, .114])
        dark = lum < 60
        dark[:last['y0']] = False
        cnt = dark.sum(1)
        rows = np.where(cnt >= 15)[0]
        if len(rows):
            cb = int(rows.max())
            lo = max(last['y0'], cb - int(0.12 * last['h']))
            xs = np.where(dark[lo:cb + 1].any(0))[0]
            res['car'] = {'bottom_dark_y': cb, 'dark_x0': int(xs.min()), 'dark_x1': int(xs.max()),
                          'dark_w': int(xs.max() - xs.min() + 1),
                          'dark_w_pct': round(100 * (xs.max() - xs.min() + 1) / W, 2),
                          'band_x0': last['x0'], 'band_x1': last['x1'], 'band_w_pct': round(100 * last['w'] / W, 2)}
        n_rows = max(6, int(0.1 * last['h']))
        top_rows = mask[last['y0']:last['y0'] + n_rows].any(0)
        xs = np.where(top_rows)[0]
        res['graphic_top'] = {'y': last['y0'], 'x0': int(xs.min()), 'x1': int(xs.max()),
                              'cx': round((xs.min() + xs.max()) / 2, 1), 'rows_used': n_rows}
    if 'car' in res:
        res['shadow'] = measure_shadow(path, res['car']['bottom_dark_y'], res['car']['band_x0'], res['car']['band_x1'], twin)
    return res


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('image')
    ap.add_argument('--out')
    ap.add_argument('--diff-thr', type=int, default=40)
    ap.add_argument('--row-gap', type=int, default=12)
    ap.add_argument('--col-gap', type=int, default=14)
    n = ap.parse_args()
    r = measure(n.image, n.diff_thr, n.row_gap, n.col_gap)
    s = json.dumps(r, indent=1)
    print(s)
    if n.out:
        open(n.out, 'w').write(s)
