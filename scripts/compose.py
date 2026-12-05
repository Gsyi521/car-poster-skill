#!/usr/bin/env python3
"""Compose the poster from params.json  (see params.example.json).

  python3 scripts/compose.py params.json out.png

Layers (back to front): background -> rounded top colour block -> brand row
(logo + slash + bold-italic model name) -> brand wordmark (partly hidden by the
roof) -> under-car shadow -> car.  All sizes in canvas pixels.  Relative paths
in params.json are resolved against the params file's folder.
"""
import sys, os, json, glob
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

SS = 2  # supersampling for the vector-ish layers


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


def blur(a, r):
    return np.array(Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(r))).astype(np.float32) / 255


def shadow_alpha(P, W, H, car_box, meta, scale):
    S = P.get('shadow', {})
    if not S.get('enabled', True):
        return None
    cx0, cy0, cx1, cy1 = car_box           # car box on canvas (cy1 = ground line)
    wheels = meta.get('wheels') or []
    if len(wheels) == 2:
        fx, rx = [cx0 + w[0] * scale for w in wheels]
        r = wheels[0][2] * scale
    else:
        fx, rx, r = cx0 + 0.2 * (cx1 - cx0), cx0 + 0.8 * (cx1 - cx0), 0.08 * (cx1 - cx0)
    sill_y = cy0 + meta.get('sill_y', 0.9 * (cy1 - cy0) / scale) * scale if meta.get('sill_y') is not None else cy1 - 0.1 * (cy1 - cy0)
    ground = cy1
    layers = []
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    # 1. penumbra: wide soft ellipse centred on the ground line
    p = S.get('penumbra', {})
    pa = p.get('opacity', 0.5)
    ex0, ex1 = cx0 - p.get('pad_x', 20), cx1 + p.get('pad_x', 20)
    eh = p.get('height', 90)
    ec_y = ground + p.get('dy', -6)
    ell = (((xx - (ex0 + ex1) / 2) / ((ex1 - ex0) / 2)) ** 2 + ((yy - ec_y) / (eh / 2)) ** 2) <= 1
    layers.append(blur(ell.astype(np.float32), p.get('blur', 22)) * pa)
    # 2. umbra: the dark slot between the wheels, from the sill down to the ground (+ a little below)
    u = S.get('umbra', {})
    ua = u.get('opacity', 0.9)
    ub = np.zeros((H, W), np.float32)
    y_top = sill_y - u.get('up', 4)
    y_bot = ground + u.get('below', 10)
    ub[int(y_top):int(y_bot), int(fx):int(rx)] = 1
    layers.append(blur(ub, u.get('blur', 7)) * ua)
    # 3. tyre contact patches
    t = S.get('tyre', {})
    ta = t.get('opacity', 0.9)
    tb = np.zeros((H, W), np.float32)
    for wx in (fx, rx):
        w2 = r * t.get('width_frac', 1.25)
        tb[(((xx - wx) / w2) ** 2 + ((yy - (ground - 2)) / t.get('height', 15)) ** 2) <= 1] = 1
    layers.append(blur(tb, t.get('blur', 5)) * ta)
    a = 1 - np.prod([1 - np.clip(l, 0, 1) for l in layers], axis=0)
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
    logo = logo.resize((lw, lh), Image.LANCZOS)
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
    if Wm:
        wm = Image.open(rel(Wm['image'])).convert('RGBA')
        a = np.array(wm)
        c = hexrgb(Wm.get('color', '#FFFFFF'))
        a[..., 0], a[..., 1], a[..., 2] = c
        wm = Image.fromarray(a)
        wm = wm.crop(wm.getbbox())
        ww = Wm['width'] * SS
        wh = int(wm.height * ww / wm.width * Wm.get('height_scale', 1.0))
        wm = wm.resize((ww, wh), Image.LANCZOS)
        wx = int((Wm.get('center_x', W / 2) * SS) - ww / 2)
        canvas.alpha_composite(wm, (wx, int(Wm['bottom_y'] * SS - wh)))

    canvas = canvas.resize((W, H), Image.LANCZOS)

    # 4. car + shadow
    Cr = P['car']
    car = Image.open(car_img_path).convert('RGBA')
    cw = Cr['width']
    ch = int(car.height * cw / car.width)
    scale = cw / car.width
    car = car.resize((cw, ch), Image.LANCZOS)
    if Cr.get('sharpen', True):
        car = car.filter(ImageFilter.UnsharpMask(1.2, 40, 2))
    cx, cby = Cr['x'], Cr['bottom_y']
    box = (cx, cby - ch, cx + cw, cby)
    sa = None if no_shadow else shadow_alpha(P, W, H, box, meta, scale)
    base_canvas = canvas.copy()
    if sa is not None:
        sc = hexrgb(P.get('shadow', {}).get('color', '#0A0B0D'))
        ov = Image.new('RGBA', (W, H), sc + (0,))
        ov.putalpha(Image.fromarray((sa * 255).astype(np.uint8)))
        canvas = Image.alpha_composite(canvas, ov)
    canvas.alpha_composite(car, (cx, cby - ch))
    canvas.convert('RGB').save(out)
    if sa is not None:   # shadow-free twin used by compare.py for geometry measurements
        base_canvas.alpha_composite(car, (cx, cby - ch))
        base_canvas.convert('RGB').save(out.rsplit('.', 1)[0] + '_noshadow.png')
    print('saved', out, canvas.size, 'block', col, 'car box', box)


if __name__ == '__main__':
    main()
