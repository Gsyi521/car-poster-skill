#!/usr/bin/env python3
"""Side-by-side + numeric diff report of result vs reference.

  python3 scripts/compare.py reference.jpg result.png out_prefix [--guides]

Writes <prefix>.png (full), <prefix>_small.png (1/3 size), <prefix>_shadow.png, <prefix>_edges.png
(4x zoom of front lip / rear lower edge / tyre, ref above result), <prefix>_report.json
and prints a table.  Status: OK within tolerance, FIX = change params.json and
re-render, INFO = expected to differ (different brand / car / shadow).
"""
import sys, os, json, argparse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PIL import Image, ImageDraw, ImageFont
from measure_ref import measure


def hx(c):
    c = c.lstrip('#'); return [int(c[i:i + 2], 16) for i in (0, 2, 4)]


def cdist(a, b):
    return sum(abs(x - y) for x, y in zip(hx(a), hx(b)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('ref'); ap.add_argument('res'); ap.add_argument('prefix')
    ap.add_argument('--guides', action='store_true')
    ap.add_argument('--roof-overlap', type=float, default=35,
                    help='px of the reference lettering hidden by the car top in the middle (BMW ref 35, AMG team ref 24)')
    n = ap.parse_args()
    ra, rb = Image.open(n.ref).convert('RGB'), Image.open(n.res).convert('RGB')
    rows = []
    size_ok = ra.size == rb.size
    rows.append(('canvas size', ra.size, rb.size, 'OK' if size_ok else 'FIX'))
    if not size_ok:
        rb = rb.resize(ra.size)
        rb.save('/tmp/_cmp_resized.png')
        res_path = '/tmp/_cmp_resized.png'
    else:
        res_path = n.res
    ns = n.res.rsplit('.', 1)[0] + '_noshadow.png'
    if os.path.exists(ns):          # measure geometry without the (intentional) extra shadow
        res_path = ns
        if Image.open(ns).size != ra.size:
            Image.open(ns).convert('RGB').resize(ra.size).save('/tmp/_cmp_ns.png'); res_path = '/tmp/_cmp_ns.png'
    A, B = measure(n.ref), measure(res_path)
    W = A['width']
    s = W / 1440.0

    def row(name, a, b, tol, info=False):
        diff = None
        if isinstance(a, (int, float)) and isinstance(b, (int, float)):
            diff = round(b - a, 1)
            st = 'INFO' if info else ('OK' if abs(diff) <= tol else 'FIX')
        else:
            st = 'INFO'
        rows.append((name, a, b, st if st != 'INFO' or info else st, diff, tol))

    rows.append(('background', A['bg'], B['bg'], 'OK' if cdist(A['bg'], B['bg']) <= 6 else 'FIX'))
    if 'block' in A and 'block' in B:
        row('block height px', A['block']['height'], B['block']['height'], 4 * s)
        row('block corner radius px', A['block']['radius'], B['block']['radius'], 8 * s)
        rows.append(('block colour (must = car body)', A['block']['color'], B['block']['color'], 'INFO'))
    else:
        rows.append(('top block', 'block' in A, 'block' in B, 'FIX'))
    ba, bb = A['bands'], B['bands']
    rows.append(('content bands', len(ba), len(bb), 'OK' if len(ba) == len(bb) else 'FIX'))
    if ba and bb:
        a0, b0 = ba[0], bb[0]
        row('brand row centre y', a0['cy'], b0['cy'], 6 * s)
        row('brand row height', a0['h'], b0['h'], 14 * s)
        row('brand row centre x', a0['cx'], b0['cx'], 6 * s)
        row('brand row width (differs by name length)', a0['w'], b0['w'], 0, info=True)
        sa, sb = a0.get('segments', []), b0.get('segments', [])
        if sa and sb:
            row('logo height', sa[0]['h'], sb[0]['h'], 0.15 * sa[0]['h'])
            # words = segments after logo + slash (italic words may merge into one segment).
            # top = median; baseline = the HIGHEST word bottom, so descenders (p, g, y) are ignored
            wa, wb = (sa[2:] or sa[-1:]), (sb[2:] or sb[-1:])
            med = lambda segs, k: sorted(x[k] for x in segs)[len(segs) // 2]
            row('text cap/ink top y (median of words)', med(wa, 'y0'), med(wb, 'y0'), 6 * s)
            row('text baseline y (word without descender)', min(x['y1'] for x in wa), min(x['y1'] for x in wb), 6 * s)
            if len(sa) >= 3 and len(sb) >= 3:
                row('gap logo -> slash', sa[1]['x0'] - sa[0]['x1'], sb[1]['x0'] - sb[0]['x1'], 8 * s)
                row('gap slash -> first word', sa[2]['x0'] - sa[1]['x1'], sb[2]['x0'] - sb[1]['x1'], 8 * s)
                row('slash height', sa[1]['h'], sb[1]['h'], 8 * s)
        if 'text_color' in a0 and 'text_color' in b0:
            rows.append(('text colour (title words)', a0['text_color'], b0['text_color'], 'OK' if cdist(a0['text_color'], b0['text_color']) <= 40 else 'FIX'))
            rows.append(('darkest colour of row (logo may differ)', a0['darkest_color'], b0['darkest_color'], 'INFO'))
        elif 'darkest_color' in a0 and 'darkest_color' in b0:
            rows.append(('text colour', a0['darkest_color'], b0['darkest_color'], 'OK' if cdist(a0['darkest_color'], b0['darkest_color']) <= 40 else 'FIX'))
    if 'car' in A and 'car' in B:
        row('car bottom (tyre) y', A['car']['bottom_dark_y'], B['car']['bottom_dark_y'], 6 * s)
        row('car+graphic band width % of canvas', A['car']['band_w_pct'], B['car']['band_w_pct'], 3)
        row('car band left x', A['car']['band_x0'], B['car']['band_x0'], 0.03 * W)
        row('car band right x', A['car']['band_x1'], B['car']['band_x1'], 0.03 * W)
    if 'graphic_top' in A and 'graphic_top' in B:
        row('brand graphic top y (INFO: wordmark is flatter than a logo)', A['graphic_top']['y'], B['graphic_top']['y'], 0, info=True)
        row('brand graphic centre x', A['graphic_top']['cx'], B['graphic_top']['cx'], 0.06 * W, info=True)
        row('brand graphic top width (wordmark vs reference logo)', A['graphic_top']['x1'] - A['graphic_top']['x0'], B['graphic_top']['x1'] - B['graphic_top']['x0'], 0, info=True)
    # --- shadow checks: flat band when the result still has one; soft natural otherwise ---
    SA = A.get('shadow')
    SB = measure(n.res, twin=ns if os.path.exists(ns) else None).get('shadow') if os.path.exists(ns) else None
    # Detect soft vs flat on the RESULT: a soft shadow has a blurred bottom edge and/or
    # a non-trivial soft skirt below the tyre line. Params may also declare the style.
    params_style = None
    for cand in (n.res.rsplit('.', 1)[0] + '_params.json',
                 os.path.join(os.path.dirname(n.res) or '.', 'params.json')):
        if os.path.exists(cand):
            try:
                params_style = json.load(open(cand)).get('shadow', {}).get('style')
            except Exception:
                pass
            if params_style:
                break
    soft = (params_style in ('soft', 'extract')) or (
        SB is not None and (SB.get('edge_rows_midpoint', 0) > 3 or SB.get('nonbg_px_below_tyre_line', 0) > 40))
    if soft and SB:
        # Soft / extract: sanity checks only (do NOT require a flat hard band).
        rows.append(('shadow style', params_style or 'soft-detected', 'soft', 'INFO'))
        # tips should still reach near / past the overhangs (x0_frac slightly negative or small)
        row('soft shadow left tip x (frac of car; expect ~-0.05..0.05)', -0.02, SB['x0_frac'], 0.08, info=True)
        row('soft shadow right tip x (frac of car; expect ~0.95..1.05)', 1.02, SB['x1_frac'], 0.08, info=True)
        # soft skirt may extend a little below the tyre line, but not a huge puddle.
        # measure_ref's nonbg_px counts every slightly-darkened bg pixel (huge for soft),
        # so instead estimate vertical extent from bottom_y vs car tyre line + edge blur.
        bys = SB.get('bottom_y') or {}
        tyre = B.get('car', {}).get('bottom_dark_y') or A.get('car', {}).get('bottom_dark_y')
        extents = []
        for k_ in ('0.25', '0.5', '0.75'):
            if bys.get(k_) is not None and tyre is not None:
                extents.append(bys[k_] - tyre)
        skirt_rows = max(extents) if extents else SB.get('edge_rows_midpoint', 0)
        # allow up to ~0.12 * wheel-ish ≈ 0.03 * canvas height, and at least the blur rows
        lim = max(25 * s, 0.03 * A['height'])
        rows.append(('soft shadow skirt below tyre line (rows; soft OK up to ~0.03*H)', '-', skirt_rows,
                     'OK' if skirt_rows <= lim else 'FIX', None, round(lim, 1)))
        # darkness: measured shadow colour should be darker than the bg (sum RGB small-ish)
        sc = SB.get('color', '#888888')
        dark = sum(hx(sc))
        rows.append(('soft shadow darkness (sum RGB of densest shadow; expect <= 120)', '-', dark,
                     'OK' if dark <= 120 else 'FIX', None, 120))
        rows.append(('soft shadow edge blur rows (expect > 0)', SA.get('edge_rows_midpoint') if SA else 0,
                     SB.get('edge_rows_midpoint', 0), 'OK' if SB.get('edge_rows_midpoint', 0) >= 1 else 'FIX', None, 1))
    elif SA and SB:
        rows.append(('shadow colour (flat, single colour)', SA['color'], SB['color'], 'OK' if cdist(SA['color'], SB['color']) <= 24 else 'FIX', None, 24))
        for k_, nm in (('0.25', '25 %'), ('0.5', '50 %'), ('0.75', '75 %')):
            if SA['bottom_y'][k_] and SB['bottom_y'][k_]:
                row('shadow bottom edge y at %s of car' % nm, SA['bottom_y'][k_], SB['bottom_y'][k_], 5 * s)
        row('shadow left tip x (fraction of car width)', SA['x0_frac'], SB['x0_frac'], 0.03)
        row('shadow right tip x (fraction of car width)', SA['x1_frac'], SB['x1_frac'], 0.03)
        rows.append(('shadow hard edge (rows of blur at bottom edge)', SA['edge_rows_midpoint'], SB['edge_rows_midpoint'], 'OK' if SB['edge_rows_midpoint'] <= 3 else 'FIX', None, 3))
        rows.append(('nothing below the tyre line (non-bg px)', SA['nonbg_px_below_tyre_line'], SB['nonbg_px_below_tyre_line'], 'OK' if SB['nonbg_px_below_tyre_line'] <= 20 else 'FIX', None, 20))
    elif SA and not SB:
        rows.append(('shadow (needs <res>_noshadow.png twin from compose.py)', 'yes', 'not measured', 'FIX'))
    # --- logo width (a wide/oval crest makes the row much wider than a round one) ---
    sa_, sb_ = (ba[0].get('segments', []) if ba else []), (bb[0].get('segments', []) if bb else [])
    if sa_ and sb_:
        ratio = sb_[0]['w'] / max(1, sa_[0]['w'])
        rows.append(('logo width ratio vs reference (wide crest: keep height >= -15 %, ratio <= 2.0)', sa_[0]['w'], sb_[0]['w'],
                     'FIX' if ratio > 2.0 else 'INFO', round(ratio, 2), 2.0))
    # --- wordmark occlusion (from compose.py's <res>_layout.json) ---
    lj = n.res.rsplit('.', 1)[0] + '_layout.json'
    if os.path.exists(lj):
        wmk = json.load(open(lj)).get('wordmark')
        if wmk:
            rows.append(('wordmark hidden by car (%, total)', '-', wmk['hidden_pct'], 'OK' if wmk['hidden_pct'] <= 30 else 'FIX', None, 30))
            rows.append(('wordmark first/last letter hidden (%)', '-', '%s / %s' % (wmk['first_letter_hidden_pct'], wmk['last_letter_hidden_pct']),
                         'OK' if max(wmk['first_letter_hidden_pct'], wmk['last_letter_hidden_pct']) <= 35 else 'FIX', None, 35))
            ov = wmk['overlap_px_at_roof']
            R0 = n.roof_overlap
            rows.append(('roof overlap of lettering px (reference, --roof-overlap)', R0, ov, 'OK' if abs(ov - R0 * s) <= 15 * s else 'FIX', ov - R0, 15))
    # --- sharpness / anti-aliasing of the car's lower edges (front lip, sills, diffuser) ---
    if os.path.exists(lj):
        L = json.load(open(lj))
        ce, scl = L.get('car_edge'), L.get('car_source_scale')
        if scl is not None:
            rows.append(('car source px / poster px (>= 1.5: car is downsampled = AA)', '-', scl, 'OK' if scl >= 1.5 else 'FIX', None, 1.5))
        if ce:
            rows.append(('car lower-edge stair-steps p95 px (jaggies; <= 0.25)', '-', ce['p95_px'], 'OK' if ce['p95_px'] <= 0.25 else 'FIX', ce['rms_px'], 0.25))
    # --- edge zoom (front lip / rear lower edge / front tyre bottom), ref above, result below, 4x nearest ---
    if A.get('car') and B.get('car'):
        def zooms(img, M):
            by, x0, x1 = M['car']['bottom_dark_y'], M['car']['band_x0'], M['car']['band_x1']
            cw_ = x1 - x0
            boxes = [(x0 - 5, by - 75, x0 + int(.13 * cw_), by + 5), (x1 - int(.13 * cw_), by - 75, x1 + 5, by + 5),
                     (x0 + int(.16 * cw_), by - 75, x0 + int(.29 * cw_), by + 5)]
            ims = [img.crop(b_).resize(((b_[2] - b_[0]) * 4, (b_[3] - b_[1]) * 4), Image.NEAREST) for b_ in boxes]
            row_ = Image.new('RGB', (sum(i.width for i in ims) + 20 * len(ims), max(i.height for i in ims)), (255, 255, 255))
            xx_ = 0
            for i in ims:
                row_.paste(i, (xx_, 0)); xx_ += i.width + 20
            return row_
        za, zb = zooms(ra, A), zooms(rb, B)
        ez = Image.new('RGB', (max(za.width, zb.width), za.height + zb.height + 20), (255, 255, 255))
        ez.paste(za, (0, 0)); ez.paste(zb, (0, za.height + 20))
        ez.save(n.prefix + '_edges.png')
    # --- shadow zoom side by side (review crop; every run writes a NEW file name prefix_shadow.png) ---
    if A.get('car') and SA:
        by = A['car']['bottom_dark_y']
        y0, y1 = max(0, by - 90), min(ra.height, by + 40)
        ex = int(0.16 * ra.width)
        def strip(img):
            full = img.crop((0, y0, img.width, y1))
            l = img.crop((0, y0, ex, y1)).resize((ex * 2, (y1 - y0) * 2), Image.LANCZOS)
            r_ = img.crop((img.width - ex, y0, img.width, y1)).resize((ex * 2, (y1 - y0) * 2), Image.LANCZOS)
            im = Image.new('RGB', (img.width, full.height + l.height + 20), (255, 255, 255))
            im.paste(full, (0, 0)); im.paste(l, (0, full.height + 20)); im.paste(r_, (img.width - r_.width, full.height + 20))
            return im
        sa_i, sb_i = strip(ra), strip(rb)
        sc_ = Image.new('RGB', (ra.width, sa_i.height * 2 + 30), (255, 255, 255))
        sc_.paste(sa_i, (0, 0)); sc_.paste(sb_i, (0, sa_i.height + 30))
        sc_.save(n.prefix + '_shadow.png')
    # side by side
    gap = 60
    c = Image.new('RGB', (ra.width * 2 + gap * 3, ra.height + gap * 2 + 40), (255, 255, 255))
    c.paste(ra, (gap, gap + 40)); c.paste(rb, (ra.width + 2 * gap, gap + 40))
    dr = ImageDraw.Draw(c)
    try:
        f = ImageFont.load_default(size=44)
    except TypeError:
        f = ImageFont.load_default()
    dr.text((gap, 20), 'Reference', fill=(0, 0, 0), font=f)
    dr.text((ra.width + 2 * gap, 20), 'Result', fill=(0, 0, 0), font=f)
    if n.guides:
        ys = [A.get('block', {}).get('height')] + [b['y0'] for b in ba] + [A.get('car', {}).get('bottom_dark_y')]
        for y in ys:
            if y:
                dr.line([(0, y + gap + 40), (c.width, y + gap + 40)], fill=(255, 0, 0), width=2)
    c.save(n.prefix + '.png')
    c.resize((c.width // 3, c.height // 3), Image.LANCZOS).save(n.prefix + '_small.png')
    out = []
    print('%-52s %-14s %-14s %-6s %s' % ('item', 'reference', 'result', 'status', 'diff (tol)'))
    for r_ in rows:
        name, a, b, st = r_[:4]
        diff = r_[4] if len(r_) > 4 else ''
        tol = r_[5] if len(r_) > 5 else ''
        print('%-52s %-14s %-14s %-6s %s %s' % (name, a, b, st, diff, ('(±%g)' % round(tol, 2)) if tol != '' and st != 'INFO' else ''))
        out.append({'item': name, 'ref': a, 'res': b, 'status': st, 'diff': diff})
    fix = [o['item'] for o in out if o['status'] == 'FIX']
    json.dump({'rows': out, 'fix': fix, 'ref': A, 'res': B}, open(n.prefix + '_report.json', 'w'), indent=1, default=str)
    print('\nFIX list:', fix if fix else 'none  -> layout matches within tolerance')


if __name__ == '__main__':
    main()
