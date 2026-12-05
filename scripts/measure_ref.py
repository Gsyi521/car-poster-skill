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


def measure(path, diff_thr=40, row_gap=12, col_gap=14):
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
