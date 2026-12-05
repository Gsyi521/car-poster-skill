#!/usr/bin/env python3
"""Compose the poster from params.json  (see params.example.json).

  python3 scripts/compose.py params.json out.png

Layers (back to front): background -> rounded top colour block -> brand row
(team logo + slash + bold-italic team name) -> roof lettering (official wordmark image OR plain
text + font, partly hidden by the car) -> flat hard-edged under-car shadow band -> car.  All sizes in canvas pixels.  Relative paths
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


def shadow_alpha(P, W, H, car_box, meta, scale, car_rgba=None):
    """FLAT shadow = what the reference BMW poster has: a solid, hard-edged, single-colour
    lens/capsule under the car, lower edge flush with the tyre ground line, nothing below it,
    no blur/gradient.  Geometry is given as fractions of the car width (reference BMW: car 35-1403):
      x0_frac/x1_frac  start/end of the lens, measured from the car's left edge   (0.019 / 0.950)
      height           lens thickness in px at 1368 px car width (reference: 18); the slot between the
                       wheels is additionally filled up to the sill line (fill_between_wheels)
      cap_frac         length of the tapered, rounded ends                         (0.03)
      sag_frac         how much the bottom edge rises at the ends (shallow arc)    (0.003)
    """
    S = P.get('shadow', {})
    if not S.get('enabled', True):
        return None
    style = S.get('style', 'flat')
    cx0, cy0, cx1, cy1 = car_box
    cw = cx1 - cx0
    if style != 'flat':
        raise SystemExit("shadow.style must be 'flat' (soft shadows were removed: the reference has a hard flat band)")
    ground = S.get('bottom_y')
    if ground is None:
        ground = tyre_ground_y(car_rgba, car_box, meta, scale) if car_rgba is not None else cy1 - 3
        ground += S.get('bottom_dy', -1)
    sill = meta.get('sill_y')
    # lens thickness = reference thickness (BMW: 18 px at 1368 px car width) so the visible ends look the same
    top = ground - float(S.get('height', 18)) * cw / 1368
    # the slot between the wheels is filled up to the sill line (hidden behind the car, but a car whose sill sits
    # higher than the reference's would otherwise show a grey gap between sill and shadow)
    slab_top = max((cy0 + sill * scale - 3) if sill is not None else top, ground - 60 * cw / 1368)
    slab_top = min(slab_top, top)
    wheels = meta.get('wheels') or []
    slab = (cx0 + wheels[0][0] * scale, cx0 + wheels[1][0] * scale) if len(wheels) == 2 else (cx0 + .2 * cw, cx0 + .8 * cw)
    x0 = cx0 + S.get('x0_frac', 0.019) * cw
    x1 = cx0 + S.get('x1_frac', 0.950) * cw
    cap = S.get('cap_frac', 0.03) * cw
    sag = S.get('sag_frac', 0.003) * cw
    k = 4                                              # supersampling for clean 1-2 px antialiasing
    X0, X1 = int(x0) - 4, int(x1) + 5
    Y0, Y1 = int(slab_top) - 4, int(ground) + 6
    xs = X0 + (np.arange((X1 - X0) * k) + .5) / k
    ys = Y0 + (np.arange((Y1 - Y0) * k) + .5) / k
    xx, yy = np.meshgrid(xs, ys)
    xc, hw = (x0 + x1) / 2, (x1 - x0) / 2
    bot = ground + 1 - sag * ((xx - xc) / hw) ** 2     # shallow convex arc, flush with tyre bottoms in the middle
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
    sa = None if no_shadow else shadow_alpha(P, W, H, box, meta, scale, car)
    base_canvas = canvas.copy()
    if sa is not None:
        sc = hexrgb(P.get('shadow', {}).get('color', '#1C1C1C'))
        ov = Image.new('RGBA', (W, H), sc + (0,))
        ov.putalpha(Image.fromarray((sa * 255).astype(np.uint8)))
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
