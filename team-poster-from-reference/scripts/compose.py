#!/usr/bin/env python3
"""Compose the poster from params.json  (see params.example.json).

  python3 scripts/compose.py params.json out.png

Layers (back to front): background -> rounded top colour block -> brand row
(team logo + slash + bold-italic team name) -> roof lettering (official wordmark image OR plain
text + font, partly hidden by the car) -> soft natural under-car ground shadow (or flat/extract) -> car.  All sizes in canvas pixels.  Relative paths
in params.json are resolved against the params file's folder.
"""
import sys, os, json, glob
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

SS = 4  # supersampling for the vector layers (block corners, slash, text, logo, wordmark) -> anti-aliased


def hexrgb(h):
    h = h.lstrip('#')
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def find_font(spec):
    if spec and spec != 'auto' and os.path.exists(spec):
        return spec
    pats = ['**/OpenSans-Italic*.ttf', '**/OpenSans-BoldItalic*.ttf', '**/NotoSans-BoldItalic*.ttf',
            '**/NotoSans-Italic*.ttf', '**/SegoeUI*Bold*Italic*.ttf', '**/Roboto-BoldItalic*.ttf',
            '**/DejaVuSans-BoldOblique.ttf', '**/LiberationSans-BoldItalic.ttf']
    for d in ['/usr/share/fonts', '/usr/local/share/fonts', os.path.expanduser('~/.fonts'),
              os.path.expanduser('~/.local/share/fonts'), '/Library/Fonts', '/System/Library/Fonts', 'C:/Windows/Fonts']:
        for p in pats:
            hit = sorted(glob.glob(os.path.join(d, p), recursive=True))
            if hit:
                return hit[0]
    raise SystemExit('no italic sans font found: download Open Sans (OFL) and set row.font')


def load_font(path, size, variation):
    f = ImageFont.truetype(path, size)
    try:
        if variation:
            f.set_variation_by_name(variation)
    except Exception:
        pass
    return f


def render_lettering(text, font_path, variation=None, spacing=0.0, size=800, weight=None):
    """Render plain-text lettering (black on transparent), cropped to its ink box.
    Returns (image, cap_height_px of 'H' in this render).  spacing = extra tracking in em."""
    f = load_font(font_path, size, variation)
    if weight is not None:          # numeric weight of a variable font (e.g. 450)
        try:
            vals = []
            for a in f.get_variation_axes():
                nm = a['name'] if isinstance(a['name'], str) else a['name'].decode()
                vals.append(min(max(weight, a['minimum']), a['maximum']) if 'eight' in nm else
                            (a['maximum'] if 'ptical' in nm else a['default']))
            f.set_variation_by_axes(vals)
        except Exception:
            pass
    bb = f.getbbox(text)
    W_ = int((bb[2] - bb[0]) + abs(spacing) * size * len(text) + size)
    im = Image.new('RGBA', (W_, size * 2), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    x = size // 2
    if not spacing:
        d.text((x, size // 2), text, font=f, fill=(0, 0, 0, 255))      # keeps the font's kerning
    for ch in (text if spacing else ''):
        d.text((x, size // 2), ch, font=f, fill=(0, 0, 0, 255))
        x += f.getlength(ch) + spacing * size
    hb = f.getbbox('H')
    return im.crop(im.getbbox()), hb[3] - hb[1]


def fit_font_to_cap_height(path, variation, cap_h):
    lo, hi = 10, 600
    while hi - lo > 1:
        mid = (lo + hi) // 2
        f = load_font(path, mid, variation)
        bb = f.getbbox('H')
        if bb[3] - bb[1] < cap_h:
            lo = mid
        else:
            hi = mid
    return hi


def shear_img(im, k):
    """horizontal shear so the TOP moves right by k*height (fake italic)."""
    w, h = im.size
    ext = int(abs(k) * h)
    return im.transform((w + ext, h), Image.AFFINE, (1, k, -k * h if k > 0 else 0, 0, 1, 0), resample=Image.BICUBIC)


def resize_rgba(im, size):
    """LANCZOS resize with PREMULTIPLIED alpha (no dark/white fringes on soft edges)."""
    return im.convert('RGBa').resize(size, Image.LANCZOS).convert('RGBA')


def edge_stairs(alpha):
    """Jaggedness of the car's LOWER silhouette (front lip, sills, diffuser, tyres).
    Sub-pixel bottom edge per column = coverage-weighted position; residual against a 9-px moving average
    on smooth (|slope| < 0.6) stretches. A binary/stair-stepped edge gives a saw-tooth (rms ~0.2-0.3 px),
    an anti-aliased edge stays < ~0.1 px."""
    a = alpha.astype(np.float32) / 255.0
    H, W = a.shape
    yb = np.full(W, np.nan, np.float32)
    for x in range(W):
        rows = np.where(a[:, x] > 0.5)[0]
        if len(rows) < 3:
            continue
        r = rows.max()
        r0, r1 = max(0, r - 3), min(H, r + 5)
        yb[x] = r0 + a[r0:r1, x].sum()
    ok = ~np.isnan(yb)
    res = []
    k = 9
    for x in range(k, W - k):
        seg = yb[x - k // 2:x + k // 2 + 1]
        if not ok[x - k // 2:x + k // 2 + 1].all():
            continue
        d = np.diff(seg)
        if np.abs(d).max() > 1.2:          # corners / wheel arches: not a long smooth edge
            continue
        if abs(seg[-1] - seg[0]) / (k - 1) > 0.6:
            continue
        # residual against the straight line through the window (removes the slope)
        t = np.arange(k) - k // 2
        p = np.polyfit(t, seg, 1)
        res.append(seg[k // 2] - p[1])
    res = np.abs(np.array(res)) if res else np.zeros(1)
    return {'columns_used': int(len(res)), 'rms_px': round(float(np.sqrt((res ** 2).mean())), 3),
            'p95_px': round(float(np.percentile(res, 95)), 3)}


def tyre_ground_y(car_rgba, box, meta, scale):
    """canvas y of the lowest opaque tyre pixel (looked up in the columns of the two wheel centres)."""
    cx0, cy0, cx1, cy1 = box
    a = np.array(car_rgba)[..., 3]
    wheels = meta.get('wheels') or []
    cols = [int(w[0] * scale) for w in wheels] if len(wheels) == 2 else [int(a.shape[1] * .2), int(a.shape[1] * .8)]
    ys = []
    for c in cols:
        c0, c1 = max(0, c - 12), min(a.shape[1], c + 12)
        rows = np.where((a[:, c0:c1] > 128).any(1))[0]
        if len(rows):
            ys.append(rows.max())
    return cy0 + (max(ys) if ys else a.shape[0] - 1) + 1



def _gaussian_blur_f32(a, radius):
    """Blur a float32 HxW array with a Gaussian of the given pixel radius (0 = no-op)."""
    if radius is None or radius <= 0:
        return a
    # Pillow box-approx Gaussian; convert via 8-bit then back would crush soft tips, so use
    # a separable float kernel.
    sigma = max(0.5, float(radius) / 2.0)
    half = max(1, int(round(sigma * 3)))
    x = np.arange(-half, half + 1, dtype=np.float32)
    k = np.exp(-(x * x) / (2 * sigma * sigma))
    k /= k.sum()
    # horizontal
    pad = np.pad(a, ((0, 0), (half, half)), mode='edge')
    h = np.zeros_like(a)
    for i, w in enumerate(k):
        h += w * pad[:, i:i + a.shape[1]]
    # vertical
    pad = np.pad(h, ((half, half), (0, 0)), mode='edge')
    out = np.zeros_like(a)
    for i, w in enumerate(k):
        out += w * pad[i:i + a.shape[0], :]
    return out


def _ellipse_mask(H, W, cx, cy, rx, ry):
    """Soft-edged unit disc via analytic falloff inside the ellipse (1 at centre -> 0 at rim)."""
    ys = np.arange(H, dtype=np.float32)[:, None]
    xs = np.arange(W, dtype=np.float32)[None, :]
    nx = (xs - cx) / max(rx, 1e-3)
    ny = (ys - cy) / max(ry, 1e-3)
    r2 = nx * nx + ny * ny
    m = np.clip(1.0 - r2, 0.0, 1.0)
    return m * m  # smoothstep-ish (C1 at rim)


def _soft_shadow_density(P, W, H, car_box, meta, scale, car_rgba=None):
    """Natural soft ground shadow matching a studio side-view render (measured on a
    generator image of a 488 Pista: cw≈1151, R≈100).

    Three multiply-layers (densities 0..1, black over the poster bg):
      1. broad ambient ellipse  - light, very soft, tips past the overhangs
      2. sill band              - darker soft capsule under the side skirts between the wheels
      3. tyre contact ellipses  - almost-black, tighter, at each tyre contact patch

    Defaults (fractions of car width `cw` or wheel radius `R`):
      ambient_x0_frac / ambient_x1_frac   -0.02 / 1.02   (tips ~0.02 cw past each end)
      ambient_y_below_frac_R               0.08          (soft falloff below tyre line)
      ambient_y_above_frac_R               0.35
      ambient_opacity                      0.22
      ambient_blur_frac_R                  0.18
      sill_opacity                         0.78
      sill_blur_frac_R                     0.10
      sill_pad_x_frac_R                    0.15          (band starts/ends outside wheel centres)
      contact_rx_frac_R / contact_ry_frac_R  0.55 / 0.14
      contact_opacity                      0.92
      contact_blur_frac_R                  0.04
    """
    S = P.get('shadow', {})
    cx0, cy0, cx1, cy1 = car_box
    cw = float(cx1 - cx0)
    ground = S.get('bottom_y')
    if ground is None:
        ground = tyre_ground_y(car_rgba, car_box, meta, scale) if car_rgba is not None else cy1 - 3
        ground += S.get('bottom_dy', 0)
    wheels = meta.get('wheels') or []
    if len(wheels) >= 2:
        wcx = [cx0 + wheels[0][0] * scale, cx0 + wheels[1][0] * scale]
        R = float(wheels[0][2]) * scale
    else:
        wcx = [cx0 + 0.22 * cw, cx0 + 0.78 * cw]
        R = 0.08 * cw
    R = max(R, 8.0)
    sill = meta.get('sill_y')
    sill_y = (cy0 + sill * scale) if sill is not None else (ground - 0.45 * R)

    dens = np.zeros((H, W), np.float32)

    # --- 1. ambient ---
    ax0 = cx0 + S.get('ambient_x0_frac', -0.02) * cw
    ax1 = cx0 + S.get('ambient_x1_frac', 1.02) * cw
    ay_below = S.get('ambient_y_below_frac_R', 0.08) * R
    ay_above = S.get('ambient_y_above_frac_R', 0.35) * R
    acx = 0.5 * (ax0 + ax1)
    acy = ground - 0.25 * ay_above   # centre a bit above the tyre line
    arx = 0.5 * (ax1 - ax0)
    ary = 0.5 * (ay_above + ay_below) + 0.15 * ay_above
    amb = _ellipse_mask(H, W, acx, acy, arx, ary)
    amb = _gaussian_blur_f32(amb, S.get('ambient_blur_frac_R', 0.18) * R)
    dens = np.maximum(dens, amb * S.get('ambient_opacity', 0.22))

    # --- 2. sill band: vertical falloff under the skirts between the wheels ---
    # Measured on car_gen: dens ~0.84 mid-slot just under the sill, falling to ~0.06 at the
    # tyre line and ~0 within ~0.08 R below it. Not a floating pill - a curtain from the sill.
    pad = S.get('sill_pad_x_frac_R', 0.25) * R
    sx0, sx1 = min(wcx) - pad, max(wcx) + pad
    # never start the curtain more than ~1.2 R above the tyre line
    if sill_y > ground or sill_y < ground - 1.2 * R:
        sill_y = ground - 0.45 * R
    top = min(sill_y + 1, ground - 0.20 * R)
    top = max(top, ground - 1.2 * R)
    bot = ground + S.get('sill_y_below_frac_R', 0.06) * R
    ys = np.arange(H, dtype=np.float32)[:, None]
    xs = np.arange(W, dtype=np.float32)[None, :]
    # vertical profile: high under sill, decaying toward / past the tyre line
    # use a smooth cosine-ish falloff from top -> bot
    # vprof is 0 ABOVE the sill, 1 at the sill, and decays to 0 at bot.
    # (t=0 above `top` must not stay at 1 - that painted a dark column up the poster.)
    t = np.clip((ys - top) / max(bot - top, 1.0), 0.0, 1.0)
    vprof = (1.0 - t) * (1.0 - t)   # denser near sill, soft near ground
    vprof = np.where(ys < top, 0.0, vprof)
    # also a small residual just below ground (matches the soft skirt)
    below = np.clip((ys - ground) / max(0.08 * R, 1.0), 0.0, 1.0)
    vprof = np.where(ys >= ground, np.maximum(vprof, (1.0 - below) * 0.15), vprof)
    # horizontal gate: full between wheels, soft cosine tips outside
    tip = max(0.35 * R, 1.0)
    hx = np.ones((1, W), np.float32)
    hx = np.where(xs < sx0, np.clip(1.0 - (sx0 - xs) / tip, 0, 1), hx)
    hx = np.where(xs > sx1, np.clip(1.0 - (xs - sx1) / tip, 0, 1), hx)
    # soften the outer tips further with a gentle cosine
    hx = hx * hx
    sill_m = (vprof * hx).astype(np.float32)
    sill_m = _gaussian_blur_f32(sill_m, S.get('sill_blur_frac_R', 0.12) * R)
    dens = np.maximum(dens, sill_m * S.get('sill_opacity', 0.82))

    # --- 3. tyre contact patches ---
    crx = S.get('contact_rx_frac_R', 0.55) * R
    cry = S.get('contact_ry_frac_R', 0.14) * R
    cblur = S.get('contact_blur_frac_R', 0.04) * R
    cop = S.get('contact_opacity', 0.92)
    for wx in wcx:
        c = _ellipse_mask(H, W, wx, ground - 0.15 * cry, crx, cry)
        c = _gaussian_blur_f32(c, cblur)
        dens = np.maximum(dens, c * cop)

    dens *= S.get('opacity', 1.0)
    dens = np.clip(dens, 0.0, 1.0)
    # do not let the soft shadow climb onto the car body above the sill: anything
    # above the sill and outside the wheel columns is zeroed after a small feather
    if car_rgba is not None:
        ca = np.array(car_rgba)[..., 3] > 8
        car_mask = np.zeros((H, W), bool)
        y0b, y1b = int(cy0), int(cy1)
        x0b, x1b = int(cx0), int(cx1)
        y0b, y1b = max(0, y0b), min(H, y1b)
        x0b, x1b = max(0, x0b), min(W, x1b)
        # car_rgba is already resized to poster car size
        ch, cw_i = ca.shape
        # place into canvas coords
        yy0, xx0 = int(cy0), int(cx0)
        ys0, xs0 = max(0, yy0), max(0, xx0)
        sub = ca[ys0 - yy0: min(H, yy0 + ch) - yy0, xs0 - xx0: min(W, xx0 + cw_i) - xx0]
        car_mask[ys0: ys0 + sub.shape[0], xs0: xs0 + sub.shape[1]] = sub
        # kill density where the car body is opaque AND above (ground - small margin),
        # so the shadow stays under / beside the tyres, not painted on doors
        above = np.arange(H)[:, None] < (ground - 0.55 * R)
        dens = np.where(car_mask & above, 0.0, dens).astype(np.float32)
    return dens


def _flat_shadow_alpha(P, W, H, car_box, meta, scale, car_rgba=None):
    """Original FLAT hard-edged band (kept as style 'flat')."""
    S = P.get('shadow', {})
    cx0, cy0, cx1, cy1 = car_box
    cw = cx1 - cx0
    ground = S.get('bottom_y')
    if ground is None:
        ground = tyre_ground_y(car_rgba, car_box, meta, scale) if car_rgba is not None else cy1 - 3
        ground += S.get('bottom_dy', -1)
    sill = meta.get('sill_y')
    top = ground - float(S.get('height', 18)) * cw / 1368
    slab_top = max((cy0 + sill * scale - 3) if sill is not None else top, ground - 60 * cw / 1368)
    slab_top = min(slab_top, top)
    wheels = meta.get('wheels') or []
    slab = (cx0 + wheels[0][0] * scale, cx0 + wheels[1][0] * scale) if len(wheels) == 2 else (cx0 + .2 * cw, cx0 + .8 * cw)
    x0 = cx0 + S.get('x0_frac', 0.019) * cw
    x1 = cx0 + S.get('x1_frac', 0.950) * cw
    cap = S.get('cap_frac', 0.03) * cw
    sag = S.get('sag_frac', 0.003) * cw
    k = 4
    X0, X1 = int(x0) - 4, int(x1) + 5
    Y0, Y1 = int(slab_top) - 4, int(ground) + 6
    xs = X0 + (np.arange((X1 - X0) * k) + .5) / k
    ys = Y0 + (np.arange((Y1 - Y0) * k) + .5) / k
    xx, yy = np.meshgrid(xs, ys)
    xc, hw = (x0 + x1) / 2, (x1 - x0) / 2
    bot = ground + 1 - sag * ((xx - xc) / hw) ** 2
    d = np.minimum(xx - x0, x1 - xx)
    t = np.where(d >= cap, 1.0, np.sqrt(np.clip(1 - ((cap - d) / cap) ** 2, 0, 1)))
    mid = (top + bot) / 2
    half = (bot - top) / 2 * t
    m = ((yy >= mid - half) & (yy <= mid + half) & (d >= 0))
    if S.get('fill_between_wheels', True):
        m |= (xx >= slab[0]) & (xx <= slab[1]) & (yy >= slab_top) & (yy <= bot)
    m = m.astype(np.float32)
    m = m.reshape(Y1 - Y0, k, X1 - X0, k).mean((1, 3))
    a = np.zeros((H, W), np.float32)
    a[Y0:Y1, X0:X1] = m * S.get('opacity', 1.0)
    return a


def _resolve_extract_src(S, base_dir):
    """Prefer the original generator image (not the upscaled one) so the shadow
    matches what the user saw in the side-view render."""
    src = S.get('extract_from')
    if src:
        if not os.path.isabs(src):
            src = os.path.join(base_dir, src)
        if os.path.exists(src):
            return src
        raise SystemExit("shadow.extract_from not found: %s" % src)
    for name in ('car_gen.jpg', 'car_gen.png', 'car_gen.jpeg', 'car_gen.webp',
                 'car_gen_hr.png', 'car_gen_hr.jpg'):
        p = os.path.join(base_dir, name)
        if os.path.exists(p):
            return p
    return None


def _resolve_extract_car(S, P, base_dir):
    p = S.get('extract_car')
    if not p:
        img = (P.get('car') or {}).get('image')
        if img:
            p = img
    if not p:
        for name in ('assets/car_cut.png', 'assets/car_final.png', 'car_cut.png'):
            q = os.path.join(base_dir, name)
            if os.path.exists(q):
                return q
        return None
    if not os.path.isabs(p):
        p = os.path.join(base_dir, p)
    return p if os.path.exists(p) else None


def _match_cut_in_src(src_rgb, cut_rgba):
    """Locate the cut-out car inside the generator image. Returns (x0, y0, scale)
    such that cut pixel (u, v) maps to src (x0 + u*scale, y0 + v*scale)."""
    try:
        import cv2
    except ImportError:
        cv2 = None
    cut = np.array(cut_rgba)
    cut_rgb, cut_al = cut[..., :3], cut[..., 3]
    src = np.array(src_rgb.convert('RGB'))
    Hs, Ws = src.shape[:2]
    Hc, Wc = cut_rgb.shape[:2]
    # Candidate scales: 1 (same res) and src/cut relationships (cut often comes from 2x HR).
    cands = {1.0}
    for up in (2, 3, 4, 8):
        cands.add(1.0 / up)
        # generator often 1280x720, upscaled 2x/4x
        cands.add(Ws / (1280.0 * up))
        cands.add(Ws / (1024.0 * up))
    if Wc > Ws:
        cands.add(Ws / float(max(Wc, 1)))
        cands.add(Ws / float(Wc + 80))
    scales = [s for s in sorted(cands) if 8 <= Wc * s <= Ws and 8 <= Hc * s <= Hs]
    if not scales:
        scales = [min(1.0, (Ws - 2) / float(Wc), (Hs - 2) / float(Hc))]

    best = None  # (score, x0, y0, scale)
    for sc in scales:
        tw, th = max(1, int(round(Wc * sc))), max(1, int(round(Hc * sc)))
        if tw >= Ws or th >= Hs:
            continue
        if cv2 is not None:
            tmpl = cv2.resize(cut_rgb, (tw, th), interpolation=cv2.INTER_AREA)
            mask = cv2.resize(cut_al, (tw, th), interpolation=cv2.INTER_AREA)
            try:
                res = cv2.matchTemplate(src, tmpl, cv2.TM_CCORR_NORMED, mask=mask)
                _, score, _, loc = cv2.minMaxLoc(res)
            except cv2.error:
                gsrc = cv2.cvtColor(src, cv2.COLOR_RGB2GRAY)
                gtmpl = cv2.cvtColor(tmpl, cv2.COLOR_RGB2GRAY)
                res = cv2.matchTemplate(gsrc, gtmpl, cv2.TM_CCOEFF_NORMED)
                _, score, _, loc = cv2.minMaxLoc(res)
        else:
            # Slow-ish but rare fallback: skip fine match, centre by opaque bbox later.
            score, loc = -1, (0, 0)
        if best is None or score > best[0]:
            best = (float(score), int(loc[0]), int(loc[1]), tw / float(Wc))
    if best is None or best[0] < 0.5:
        raise SystemExit(
            "extract shadow: could not locate the cut-out car in the generator image "
            "(best score %s)" % (None if best is None else round(best[0], 3)))
    return best[1], best[2], best[3], best[0]


def _extract_shadow_density(P, W, H, car_box, meta, scale, base_dir):
    """Use the generator side-view's OWN shadow, pixel-for-pixel.

    Load the white-background generator image, mask out the car with the cut-out
    alpha (aligned by template match), take darkening relative to white, and
    place it on the poster with the same scale and origin as the poster car.
    """
    S = P.get('shadow', {})
    src_path = _resolve_extract_src(S, base_dir)
    if not src_path:
        raise SystemExit(
            "shadow.style 'extract' needs the generator side-view image "
            "(shadow.extract_from, or car_gen.jpg in the work folder)")
    car_path = _resolve_extract_car(S, P, base_dir)
    if not car_path:
        raise SystemExit("extract shadow: no cut-out car image (car.image) to align with")

    gen = Image.open(src_path).convert('RGB')
    cut = Image.open(car_path).convert('RGBA')
    x0, y0, sc, score = _match_cut_in_src(gen, cut)
    print('extract: %s  cut %s  located at (%d,%d) scale %.4f  match %.3f' %
          (src_path, car_path, x0, y0, sc, score))

    src = np.asarray(gen).astype(np.float32)
    Hg, Wg = src.shape[:2]
    # robust white: median of a thin top/edge border
    border = np.concatenate([src[0:4].reshape(-1, 3), src[-4:].reshape(-1, 3),
                             src[:, 0:4].reshape(-1, 3), src[:, -4:].reshape(-1, 3)])
    bg = float(np.median(border))
    if bg < 200:
        bg = 255.0
    L = src.mean(2)
    dens_src = np.clip((bg - L) / max(bg, 1.0), 0.0, 1.0)

    # place cut alpha into generator coords
    tw, th = max(1, int(round(cut.width * sc))), max(1, int(round(cut.height * sc)))
    al = np.array(cut.resize((tw, th), Image.Resampling.LANCZOS if hasattr(Image, 'Resampling') else Image.LANCZOS).split()[-1]).astype(np.float32) / 255.0
    alpha_map = np.zeros((Hg, Wg), np.float32)
    ys0, xs0 = max(0, y0), max(0, x0)
    ys1, xs1 = min(Hg, y0 + th), min(Wg, x0 + tw)
    alpha_map[ys0:ys1, xs0:xs1] = al[ys0 - y0: ys1 - y0, xs0 - x0: xs1 - x0]

    # Kill the 1-px AA halo around the upper silhouette, but do not eat the
    # contact shadow under the tyres / sill (dilate only above the sill).
    sill = (meta or {}).get('sill_y')
    if sill is not None:
        sill_src = y0 + float(sill) * sc
    else:
        wheels = (meta or {}).get('wheels') or []
        if wheels:
            sill_src = y0 + (wheels[0][1] + 0.15 * wheels[0][2]) * sc
        else:
            sill_src = y0 + 0.75 * th
    al_img = Image.fromarray((np.clip(alpha_map, 0, 1) * 255).astype(np.uint8), 'L')
    rad = max(3, int(round(3 * sc / 0.5)))  # ~3 px at gen res (sc≈0.5 from hr cut)
    if rad % 2 == 0:
        rad += 1
    al_dil = np.asarray(al_img.filter(ImageFilter.MaxFilter(rad))).astype(np.float32) / 255.0
    rows = np.arange(Hg, dtype=np.float32)[:, None]
    alpha_kill = np.where(rows < (sill_src - 2), al_dil, alpha_map)
    dens_src = dens_src * (1.0 - alpha_kill)
    # tiny leftover edge dots: drop isolated very weak pixels far above the ground
    dens_src = dens_src.astype(np.float32)

    cx0, cy0, cx1, cy1 = car_box
    cw = float(cx1 - cx0)
    # gen pixel -> poster pixel, using the same origin/scale as the poster car
    # cut (u,v) -> poster (cx0 + u * cw/cut.w, cy0 + v * ch_ratio)
    # cut (u,v) -> gen (x0 + u*sc, y0 + v*sc)
    s = (cw / float(cut.width)) / sc
    dest_w = max(1, int(round(Wg * s)))
    dest_h = max(1, int(round(Hg * s)))
    strip_i = Image.fromarray((np.clip(dens_src, 0, 1) * 255).astype(np.uint8), 'L')
    strip_i = strip_i.resize((dest_w, dest_h), Image.Resampling.LANCZOS if hasattr(Image, 'Resampling') else Image.LANCZOS)
    strip_r = np.asarray(strip_i).astype(np.float32) / 255.0
    dx = int(round(cx0 - x0 * s))
    dy = int(round(cy0 - y0 * s))
    dens = np.zeros((H, W), np.float32)
    ys0, xs0 = max(0, dy), max(0, dx)
    ys1, xs1 = min(H, dy + dest_h), min(W, dx + dest_w)
    dens[ys0:ys1, xs0:xs1] = strip_r[ys0 - dy: ys1 - dy, xs0 - dx: xs1 - dx]
    dens *= S.get('opacity', 1.0)
    dens *= S.get('extract_gain', 1.0)
    return np.clip(dens, 0.0, 1.0)


def shadow_alpha(P, W, H, car_box, meta, scale, car_rgba=None, base_dir='.'):
    """Return a HxW float32 darkening map (0..1) for the under-car shadow.

    Styles:
      'extract' (DEFAULT when a generator image is available) - the side-view
                 render's own shadow, aligned to the poster car.
      'soft'    - procedural layered contact + sill + ambient (fallback / no gen image).
      'flat'    - original hard-edged solid band (legacy).
    """
    S = P.get('shadow', {})
    if not S.get('enabled', True):
        return None
    style = S.get('style')
    if not style:
        style = 'extract' if _resolve_extract_src(S, base_dir) else 'soft'
    if style == 'soft':
        return _soft_shadow_density(P, W, H, car_box, meta, scale, car_rgba)
    if style == 'flat':
        return _flat_shadow_alpha(P, W, H, car_box, meta, scale, car_rgba)
    if style == 'extract':
        return _extract_shadow_density(P, W, H, car_box, meta, scale, base_dir)
    raise SystemExit("shadow.style must be 'extract' (default), 'soft', or 'flat' (got %r)" % style)


def main():
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    pj = args[0]
    out = args[1] if len(args) > 1 else 'poster.png'
    no_shadow = '--no-shadow' in sys.argv
    base = os.path.dirname(os.path.abspath(pj))
    rel = lambda p: p if os.path.isabs(p) else os.path.join(base, p)
    P = json.load(open(pj))
    C = P['canvas']
    W, H = C['width'], C['height']
    bg = hexrgb(C['bg'])
    car_img_path = rel(P['car']['image'])
    meta_path = car_img_path.rsplit('.', 1)[0] + '.meta.json'
    meta = json.load(open(meta_path)) if os.path.exists(meta_path) else {}

    canvas = Image.new('RGBA', (W * SS, H * SS), bg + (255,))
    d = ImageDraw.Draw(canvas)

    # 1. top block
    B = P['block']
    col = B['color']
    if col == 'auto':
        col = meta.get('body_hex') or sys.exit('block.color=auto needs body_hex in the car .meta.json (run recolor.py)')
    bc = hexrgb(col)
    r, bh = B['radius'] * SS, B['height'] * SS
    d.rectangle((0, 0, W * SS, bh - r), fill=bc)
    d.rounded_rectangle((0, 0, W * SS - 1, bh), radius=r, fill=bc)

    # 2. brand row
    R = P['row']
    cy = R['center_y']
    logo = Image.open(rel(R['logo'])).convert('RGBA')
    lh = R['logo_height'] * SS
    lw = int(logo.width * lh / logo.height)
    logo = resize_rgba(logo, (lw, lh))
    fpath = find_font(R.get('font', 'auto'))
    var = R.get('font_variation', 'Bold Italic')
    size = fit_font_to_cap_height(fpath, var, R['cap_height'] * SS) if 'cap_height' in R else R['text_size'] * SS
    font = load_font(fpath, size, var)
    label = R['text']
    tcol = hexrgb(R.get('text_color', '#343434'))
    tb = d.textbbox((0, 0), label, font=font)
    tw = tb[2] - tb[0]
    shear = R.get('italic_shear', 0)
    if shear:
        tmp = Image.new('RGBA', (tw + 40 * SS, size * 2), (0, 0, 0, 0))
        ImageDraw.Draw(tmp).text((20 * SS - tb[0], 0), label, font=font, fill=tcol + (255,))
        tmp = tmp.crop(tmp.getbbox())
        tmp = shear_img(tmp, shear)
        tw = tmp.width
    sl = R['slash']
    sdx, sh, sw_ = sl['dx'] * SS, sl['height'] * SS, sl['width'] * SS
    g1, g2 = R['gap_logo_slash'] * SS, R['gap_slash_text'] * SS
    total = lw + g1 + sdx + g2 + tw
    x0 = (W * SS - total) // 2
    canvas.alpha_composite(logo, (x0, int(cy * SS - lh / 2)))
    sx = x0 + lw + g1
    scy = sl.get('center_y', cy) * SS
    d.line([(sx + sdx, scy - sh / 2), (sx, scy + sh / 2)], fill=tcol, width=sw_)
    tx = sx + sdx + g2
    cap_bb = font.getbbox('H')                 # baseline = bottom of H
    base_y = R['baseline_y'] * SS
    if shear:
        canvas.alpha_composite(tmp, (tx, int(base_y - tmp.height)))
    else:
        d.text((tx - tb[0], base_y - cap_bb[3]), label, font=font, fill=tcol)

    # 3. brand wordmark behind the roof
    Wm = P.get('wordmark')
    wm_geom = None
    if Wm:
        c = hexrgb(Wm.get('color', '#FFFFFF'))
        if Wm.get('text'):
            # plain-text lettering (e.g. a model name "RB20") in a given font; bottom_y = baseline
            wm, cap_px = render_lettering(Wm['text'], rel(Wm['font']), Wm.get('font_variation'),
                                          Wm.get('letter_spacing', 0.0), weight=Wm.get('font_weight'))
        else:
            wm = Image.open(rel(Wm['image'])).convert('RGBA')
            cap_px = None
        a = np.array(wm)
        a[..., 0], a[..., 1], a[..., 2] = c
        wm = Image.fromarray(a)
        wm = wm.crop(wm.getbbox())
        if 'cap_height' in Wm:       # size by letter height (reference lettering cap height)
            k = Wm['cap_height'] * SS / (cap_px or wm.height)
            ww = int(round(wm.width * k))
        else:
            ww = Wm['width'] * SS
        wh = int(wm.height * ww / wm.width * Wm.get('height_scale', 1.0))
        wm = resize_rgba(wm, (ww, wh))
        wx = int((Wm.get('center_x', W / 2) * SS) - ww / 2)
        canvas.alpha_composite(wm, (wx, int(Wm['bottom_y'] * SS - wh)))
        wm_geom = (wx / SS, (Wm['bottom_y'] * SS - wh) / SS, ww / SS, wh / SS, np.array(wm.resize((ww // SS, wh // SS), Image.LANCZOS))[..., 3])

    canvas = canvas.resize((W, H), Image.LANCZOS)

    # 4. car + shadow
    Cr = P['car']
    car = Image.open(car_img_path).convert('RGBA')
    cw = Cr['width']
    ch = int(car.height * cw / car.width)
    scale = cw / car.width
    src_w = car.width
    car = resize_rgba(car, (cw, ch))
    if Cr.get('sharpen', True):        # sharpen COLOUR only - sharpening the alpha would re-create jaggies
        al = car.getchannel('A')
        car = car.convert('RGB').filter(ImageFilter.UnsharpMask(1.0, 50, 2)).convert('RGBA')
        car.putalpha(al)
    cx, cby = Cr['x'], Cr['bottom_y']
    box = (cx, cby - ch, cx + cw, cby)
    sa = None if no_shadow else shadow_alpha(P, W, H, box, meta, scale, car, base_dir=base)
    base_canvas = canvas.copy()
    if sa is not None:
        style = P.get('shadow', {}).get('style', 'soft')
        # soft/extract: multiply-darken with black (density = darkening). flat: solid paint colour.
        if style == 'flat':
            sc = hexrgb(P.get('shadow', {}).get('color', '#1C1C1C'))
        else:
            sc = (0, 0, 0)
        ov = Image.new('RGBA', (W, H), sc + (0,))
        ov.putalpha(Image.fromarray((np.clip(sa, 0, 1) * 255).astype(np.uint8)))
        canvas = Image.alpha_composite(canvas, ov)
    canvas.alpha_composite(car, (cx, cby - ch))
    canvas.convert('RGB').save(out)
    if sa is not None:   # shadow-free twin used by compare.py for geometry measurements
        base_canvas.alpha_composite(car, (cx, cby - ch))
        base_canvas.convert('RGB').save(out.rsplit('.', 1)[0] + '_noshadow.png')
    layout = {'car_edge': edge_stairs(np.array(car)[..., 3]), 'car_source_scale': round(src_w / cw, 2)}
    if wm_geom is not None:       # how much of the wordmark does the car hide?  (roof overlap is wanted, wing/last letter is not)
        wx_, wy_, ww_, wh_, wa = wm_geom
        ca = np.zeros((H, W), bool)
        ca[cby - ch:cby, cx:cx + cw] = np.array(car)[..., 3] > 128
        ox, oy = int(round(wx_)), int(round(wy_))
        hh, wwid = wa.shape
        ys0, xs0 = max(0, oy), max(0, ox)
        sub = wa[ys0 - oy: min(H, oy + hh) - oy, xs0 - ox: min(W, ox + wwid) - ox] > 128
        hid = sub & ca[ys0: ys0 + sub.shape[0], xs0: xs0 + sub.shape[1]]
        n_all = max(1, int(sub.sum()))
        k = max(1, int(sub.shape[1] * 0.12))
        layout['wordmark'] = {
            'box': [ox, oy, int(ww_), int(wh_)],
            'hidden_pct': round(100 * hid.sum() / n_all, 1),
            'first_letter_hidden_pct': round(100 * hid[:, :k].sum() / max(1, sub[:, :k].sum()), 1),
            'last_letter_hidden_pct': round(100 * hid[:, -k:].sum() / max(1, sub[:, -k:].sum()), 1)}
        # roof overlap = rows of the wordmark covered by the car in its central 50 % (ignores the wing at the end)
        c0, c1 = int(sub.shape[1] * .25), int(sub.shape[1] * .75)
        rows_cov = np.where(hid[:, c0:c1].any(1))[0]
        layout['wordmark']['overlap_px_at_roof'] = int(sub.shape[0] - rows_cov.min()) if len(rows_cov) else 0
        layout['logo'] = {'width': lw // SS, 'height': lh // SS}
    json.dump(layout, open(out.rsplit('.', 1)[0] + '_layout.json', 'w'), indent=1)
    print('layout', json.dumps(layout.get('wordmark', {})), 'car_edge', layout['car_edge'], 'source/poster', layout['car_source_scale'])
    if layout['car_source_scale'] < 1.5:
        print('WARNING: car image is only %.2fx the poster size - run upscale.py + cutout.py for a >= 2x source' % layout['car_source_scale'])
    print('saved', out, canvas.size, 'block', col, 'car box', box)


if __name__ == '__main__':
    main()
