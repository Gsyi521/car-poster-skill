#!/usr/bin/env python3
"""Cut a generated side-view car out of its (studio white) background.

  python3 scripts/cutout.py car_gen.jpg assets/car_cut.png [--bg-tol 7] [--sill-y N]
                            [--wheels cx,cy,r cx,cy,r] [--no-ground-cut] [--no-fill-holes]
                            [--hole-white 225] [--hole-min-thickness 0.0035]

Run scripts/upscale.py first (input >= 2x the size the car gets on the poster), then:
flood-fill the white background from the corners -> mask; keep the largest blob;
remove the generator's ground shadow (everything below the sill line except the
tyre discs); then a SOFT sub-pixel alpha matte on the edge ring (colour un-mixing
against the measured studio background) so edges are anti-aliased and free of white
fringe.  --hard-alpha restores the old binary mask (jagged, do not use).
ENCLOSED BACKGROUND (--fill-holes, default on): white studio background that is NOT connected to the outside
(cockpit / halo opening of open-wheel cars, gap between a tyre and the wings/floor, rear-wing slots, open-top
cars' cabin) survives the outer flood fill and used to be painted over as "car".  It is detected as flat near-white
(min RGB >= --hole-white, low saturation) blobs that are THICK (the largest inscribed circle radius >=
--hole-min-thickness x car width, default 0.35 %, ~17 px at 4800 px) - white livery lettering / logos / tyre
print have thin strokes and are kept.  The blobs are made transparent (+ a few px of light fringe).
Printed as `hole cleared ...`; ALWAYS look at <out>_check.png (magenta) for white left inside the car, or for
white livery parts that were wrongly removed (then raise --hole-min-thickness or pass --no-fill-holes).
Writes  <out>.png  and  <out>.meta.json  with the geometry other scripts reuse
(coordinates are pixels of the cropped output PNG):
  wheels [[cx,cy,r],..], sill_y, width, height
Check the result on a magenta background (the script saves <out>_check.png).
Needs opencv-python-headless.
"""
import sys, json, argparse
import numpy as np
from PIL import Image
import cv2


def detect_geometry(img, alpha, wheel_r_frac):
    """Return (ground_y, sill_y, wheels) in source-image pixels."""
    gray = (img[..., ::-1] @ np.array([.299, .587, .114])).astype(np.float32)
    H, W = alpha.shape
    ys, xs = np.where(alpha > 0)
    top, bot, left, right = ys.min(), ys.max(), xs.min(), xs.max()
    dark = (gray < 55) & (alpha > 0)
    cnt = dark.sum(1)
    rows = np.where(cnt >= 10)[0]
    ground_y = int(rows.max())
    # contact patches of tyres: dark runs on a row just above the ground line
    row = dark[ground_y - 4]
    runs, s = [], None
    for x in range(W + 1):
        v = row[x] if x < W else False
        if v and s is None:
            s = x
        if not v and s is not None:
            if x - s >= 10:
                runs.append((s, x - 1))
            s = None
    # merge near runs, keep the 2 widest that are not huge
    runs = [r for r in runs if (r[1] - r[0]) < 0.25 * (right - left)]
    runs = sorted(sorted(runs, key=lambda r: r[0] - r[1])[:2])
    car_w = right - left
    r_est = wheel_r_frac * car_w
    centers = [(a + b) / 2.0 for a, b in runs]
    rs = [r_est] * len(centers)
    # refine centres / radius with a Hough circle search (tyre outer edge)
    try:
        g8 = np.clip(gray, 0, 255).astype(np.uint8)
        found = cv2.HoughCircles(cv2.medianBlur(g8, 5), cv2.HOUGH_GRADIENT, 1, car_w * 0.2,
                                 param1=100, param2=40, minRadius=int(0.06 * car_w), maxRadius=int(0.11 * car_w))
        if found is not None:
            found = found[0]
            new_c, new_r = [], []
            for c in centers:
                near = [f for f in found if abs(f[0] - c) < 0.1 * car_w and abs((f[1] + f[2]) - ground_y) < 0.04 * car_w]
                if near:
                    f = min(near, key=lambda f: abs(f[0] - c))
                    new_c.append(float(f[0])); new_r.append(float(f[2]))
                else:
                    new_c.append(c); new_r.append(None)
            known = [r for r in new_r if r]
            rr = float(np.mean(known)) if known else r_est
            centers, rs = new_c, [rr] * len(centers)
    except Exception:
        pass
    wheels = [[c, ground_y - r, r] for c, r in zip(centers, rs)]
    # sill line: lowest sharp dark->bright edge between the wheels (skirt bottom)
    sill_y = None
    if len(wheels) == 2:
        x0 = int(wheels[0][0] + wheels[0][2] * 1.1)
        x1 = int(wheels[1][0] - wheels[1][2] * 1.1)
        y_lo = int(top + 0.55 * (bot - top))
        vals = []
        for x in range(x0, x1, 4):
            best = None
            for y in range(y_lo, ground_y - 8):
                if gray[y, x] < 40 and gray[y + 3, x] - gray[y, x] > 70:
                    best = y
            if best is not None:
                vals.append(best)
        if vals:
            sill_y = int(np.median(vals)) + 1
    if sill_y is None:
        sill_y = int(ground_y - 0.1 * (bot - top))
    return ground_y, sill_y, wheels


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('src'); ap.add_argument('dst')
    ap.add_argument('--bg-tol', type=int, default=7)
    ap.add_argument('--sill-y', type=int, help='override detected sill bottom (source px)')
    ap.add_argument('--ground-y', type=int, help='override detected tyre bottom (source px)')
    ap.add_argument('--wheels', nargs='*', help='cx,cy,r per wheel (source px), overrides detection')
    ap.add_argument('--wheel-r-frac', type=float, default=0.078, help='tyre radius / car length if estimated')
    ap.add_argument('--no-ground-cut', action='store_true')
    ap.add_argument('--no-fill-holes', action='store_true', help='do not make enclosed white background regions transparent')
    ap.add_argument('--hole-white', type=int, default=225, help='min RGB of a "studio white" hole pixel')
    ap.add_argument('--hole-min-thickness', type=float, default=0.0035, help='min inscribed-circle radius of a hole, fraction of car width')
    ap.add_argument('--edge-erode', type=int, default=0, help='erode the binary mask first (px); the soft matte normally makes this unnecessary')
    ap.add_argument('--hard-alpha', action='store_true', help='old behaviour: binary mask + 3x3 blur (jagged edges!)')
    n = ap.parse_args()

    img = cv2.imread(n.src)
    h, w = img.shape[:2]
    m = np.zeros((h + 2, w + 2), np.uint8)
    t = n.bg_tol
    for seed in [(1, 1), (w - 2, 1), (1, h - 2), (w - 2, h - 2)]:
        cv2.floodFill(img.copy(), m, seed, 0, (t,) * 3, (t,) * 3,
                      4 | cv2.FLOODFILL_MASK_ONLY | cv2.FLOODFILL_FIXED_RANGE | (255 << 8))
    alpha = np.where(m[1:-1, 1:-1] > 0, 0, 255).astype(np.uint8)
    k, lab, st, _ = cv2.connectedComponentsWithStats(alpha)
    alpha = np.where(lab == 1 + np.argmax(st[1:, cv2.CC_STAT_AREA]), 255, 0).astype(np.uint8)

    ground_y, sill_y, wheels = detect_geometry(img, alpha, n.wheel_r_frac)
    if n.ground_y:
        ground_y = n.ground_y
    if n.sill_y:
        sill_y = n.sill_y
    if n.wheels:
        wheels = [[float(v) for v in s.split(',')] for s in n.wheels]
    print('detected ground_y=%d sill_y=%d wheels=%s' % (ground_y, sill_y, [[round(v, 1) for v in wv] for wv in wheels]))

    keep = np.ones((h, w), bool)
    if not n.no_ground_cut:
        yy, xx = np.mgrid[0:h, 0:w]
        keep = np.zeros((h, w), bool)
        keep[:sill_y + 1] = True
        for cx, cy, r in wheels:
            keep |= ((xx - cx) ** 2 + (yy - (ground_y - r)) ** 2) <= (r * 1.04 + 1.5) ** 2
        keep[ground_y + 1:] = False
        alpha[~keep] = 0
        # light neutral leftovers (shadow / bg fringe) right at the tyre bottoms
        rgb0 = img[..., ::-1].astype(int)
        fringe = (rgb0.min(2) > 150) & ((rgb0.max(2) - rgb0.min(2)) < 10) & (yy > ground_y - 0.12 * (wheels[0][2] if wheels else 80))
        alpha[fringe] = 0
        # white pockets (background seen through gaps) below the belt line
        rgb = img[..., ::-1].astype(int)
        nw = ((rgb.min(2) > 215) & ((rgb.max(2) - rgb.min(2)) < 6) & (alpha > 0) & (yy > sill_y - 40)).astype(np.uint8)
        kk, l2, s2, _ = cv2.connectedComponentsWithStats(nw)
        for i in range(1, kk):
            if s2[i, cv2.CC_STAT_AREA] > 15:
                alpha[l2 == i] = 0
    k, lab, st, _ = cv2.connectedComponentsWithStats(alpha)
    alpha = np.where(lab == 1 + np.argmax(st[1:, cv2.CC_STAT_AREA]), 255, 0).astype(np.uint8)
    # fill interior holes
    inv = 255 - alpha
    k, lab, st, _ = cv2.connectedComponentsWithStats(inv)
    for i in range(1, k):
        x, y, ww, hh, a = st[i]
        if x > 0 and y > 0 and x + ww < w and y + hh < h:
            alpha[lab == i] = 255
    if not n.no_fill_holes:
        rgbh = img[..., ::-1].astype(int)
        white = ((rgbh.min(2) >= n.hole_white) & ((rgbh.max(2) - rgbh.min(2)) < 14) & (alpha > 127)).astype(np.uint8)
        dt = cv2.distanceTransform(white, cv2.DIST_L2, 5)
        car_w_px = int(np.where(alpha > 127)[1].max() - np.where(alpha > 127)[1].min())
        thick = max(6.0, n.hole_min_thickness * car_w_px)
        kh, lh, sth, _ = cv2.connectedComponentsWithStats(white)
        clear = np.zeros((h, w), np.uint8)
        for i in range(1, kh):
            if sth[i, cv2.CC_STAT_AREA] < 200:
                continue
            r_in = float(dt[lh == i].max())
            if r_in >= thick:
                clear[lh == i] = 1
                print('hole cleared: bbox x%d y%d %dx%d area %d inscribed r %.0f px' % (
                    sth[i, 0], sth[i, 1], sth[i, 2], sth[i, 3], sth[i, 4], r_in))
        if clear.any():
            # light fringe around the cleared region (anti-aliased rim of the hole) - at most 6 px, light & neutral only
            lightpx = ((rgbh.min(2) >= 190) & ((rgbh.max(2) - rgbh.min(2)) < 24)).astype(np.uint8)
            grow = clear.copy()
            for _ in range(6):
                grow = ((cv2.dilate(grow, np.ones((3, 3), np.uint8)) > 0) & ((lightpx > 0) | (clear > 0))).astype(np.uint8)
            alpha[grow > 0] = 0
            kk, ll, ss, _ = cv2.connectedComponentsWithStats(alpha)
            alpha = np.where(ll == 1 + np.argmax(ss[1:, cv2.CC_STAT_AREA]), 255, 0).astype(np.uint8)
    if n.edge_erode:
        alpha = cv2.erode(alpha, np.ones((n.edge_erode,) * 2, np.uint8))
    # de-fringe: F = colours of the nearest interior pixels, extended outwards over the edge ring
    core = (cv2.erode(alpha, np.ones((5, 5), np.uint8)) > 250).astype(np.float32)
    acc = img[..., ::-1].astype(np.float32) * core[..., None]
    cnt = core.copy()
    k3 = np.ones((3, 3), np.float32)
    for _ in range(7):
        a2 = cv2.filter2D(acc, -1, k3, borderType=cv2.BORDER_CONSTANT)
        c2 = cv2.filter2D(cnt, -1, k3, borderType=cv2.BORDER_CONSTANT)
        newm = (cnt == 0) & (c2 > 0)
        acc[newm] = a2[newm] / c2[newm][:, None]
        cnt[newm] = 1
    I = img[..., ::-1].astype(np.float32)
    F = np.where(cnt[..., None] > 0, acc, I)
    A = alpha > 127
    if n.hard_alpha:
        rgb = np.where(core[..., None] > 0, I, F)
        alpha = cv2.GaussianBlur(alpha, (3, 3), 0)
    else:
        # SOFT, sub-pixel alpha matte on the edge ring (anti-aliasing at the source):
        # with the known studio background colour Bc and the interior colour F, a mixed edge pixel
        # I = a*F + (1-a)*Bc  ->  a = <I-Bc, F-Bc> / |F-Bc|^2 .  Low-contrast edges fall back to a
        # smoothed mask. Then the edge colour is un-mixed (no white fringe).
        bgm = m[1:-1, 1:-1] > 0
        Bc = np.median(I[bgm], 0) if bgm.any() else np.array([255., 255., 255.])
        dil = cv2.dilate(A.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0
        ero = cv2.erode(A.astype(np.uint8), np.ones((3, 3), np.uint8), iterations=2) > 0
        allowed = dil & (keep if not n.no_ground_cut else True)
        band = allowed & ~ero
        FB = F - Bc
        den = (FB ** 2).sum(2)
        am = np.clip(((I - Bc) * FB).sum(2) / np.maximum(den, 1), 0, 1)
        smooth = cv2.GaussianBlur(A.astype(np.float32), (0, 0), 0.8)
        am = np.where(den < 35 ** 2, smooth, am)
        af = np.where(ero, 1.0, np.where(band, am, 0.0)).astype(np.float32)
        af[~allowed] = 0
        un = Bc + (I - Bc) / np.maximum(af, 0.05)[..., None]
        rgb = np.where(ero[..., None], I, np.where((af > 0.6)[..., None], np.clip(un, 0, 255), F))
        alpha = (af * 255 + .5).astype(np.uint8)
    img = np.clip(rgb, 0, 255).astype(np.uint8)[..., ::-1]
    ys, xs = np.where(alpha > 10)
    x0, y0, x1, y1 = xs.min(), ys.min(), xs.max() + 1, ys.max() + 1
    out = Image.fromarray(np.dstack([img[..., ::-1], alpha])).crop((x0, y0, x1, y1))
    out.save(n.dst)
    meta = {'width': out.width, 'height': out.height, 'sill_y': float(sill_y - y0),
            'wheels': [[float(cx - x0), float(ground_y - r - y0), float(r)] for cx, cy, r in wheels]}
    json.dump(meta, open(n.dst.rsplit('.', 1)[0] + '.meta.json', 'w'), indent=1)
    chk = Image.new('RGBA', out.size, (255, 0, 255, 255))
    chk.alpha_composite(out)
    chk.convert('RGB').save(n.dst.rsplit('.', 1)[0] + '_check.png')
    print('saved', n.dst, out.size, meta)
    if out.width < 2000:
        print('WARNING: car cut-out only %d px wide - run scripts/upscale.py on the generated image first '
              '(the poster draws the car ~1370 px wide; it must be DOWNSAMPLED, never upscaled, or edges get jaggies)' % out.width)


if __name__ == '__main__':
    main()
