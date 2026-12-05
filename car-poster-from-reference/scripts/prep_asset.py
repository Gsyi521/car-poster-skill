#!/usr/bin/env python3
"""Turn a logo / wordmark (SVG or PNG/JPG) into a tight, transparent PNG.

  python3 scripts/prep_asset.py in.svg out.png [--width 2000] [--fill "#FFFFFF"] [--keep-bg]

* SVG needs cairosvg (pip install cairosvg).  A full-canvas white <rect>/<path>
  background (common in worldvectorlogo files) is stripped unless --keep-bg.
* Raster input: near-white background is made transparent (flood fill from edges).
* --fill recolours every opaque pixel to one colour (for single-colour wordmarks).
* The result is cropped to its opaque bounding box.
"""
import sys, re, io, argparse
import numpy as np
from PIL import Image


def load_svg(path, width, keep_bg):
    import cairosvg
    s = open(path, encoding='utf-8', errors='ignore').read()
    if not keep_bg:
        # remove a white background rect or a full-size white path that starts the drawing
        s2 = re.sub(r'<rect[^>]*fill="(?:#fff(?:fff)?|white)"[^>]*/>', '', s, count=1, flags=re.I)
        s2 = re.sub(r'<path[^>]*fill="(?:#fff(?:fff)?|white)"[^>]*d="M0 0h[\d.]+v[\d.]+H0V0z"[^>]*/>', '', s2, count=1, flags=re.I)
        s2 = re.sub(r'<path[^>]*d="M0 0h[\d.]+v[\d.]+H0V0z"[^>]*fill="(?:#fff(?:fff)?|white)"[^>]*/>', '', s2, count=1, flags=re.I)
        s = s2
    png = cairosvg.svg2png(bytestring=s.encode('utf-8'), output_width=width)
    return Image.open(io.BytesIO(png)).convert('RGBA')


def load_raster(path):
    im = Image.open(path).convert('RGBA')
    a = np.array(im)
    if a[..., 3].min() < 250:      # already has transparency
        return im
    try:
        import cv2
        rgb = np.ascontiguousarray(a[..., :3][..., ::-1])
        h, w = rgb.shape[:2]
        m = np.zeros((h + 2, w + 2), np.uint8)
        for seed in [(0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1)]:
            cv2.floodFill(rgb.copy(), m, seed, 0, (12, 12, 12), (12, 12, 12), 4 | cv2.FLOODFILL_MASK_ONLY | cv2.FLOODFILL_FIXED_RANGE | (255 << 8))
        a[..., 3] = np.where(m[1:-1, 1:-1] > 0, 0, 255)
    except ImportError:
        sys.exit('raster background removal needs opencv-python-headless')
    return Image.fromarray(a)


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('src'); ap.add_argument('dst')
    ap.add_argument('--width', type=int, default=2000)
    ap.add_argument('--fill')
    ap.add_argument('--keep-bg', action='store_true')
    n = ap.parse_args()
    im = load_svg(n.src, n.width, n.keep_bg) if n.src.lower().endswith('.svg') else load_raster(n.src)
    bb = im.getchannel('A').point(lambda v: 255 if v > 8 else 0).getbbox()
    im = im.crop(bb)
    if n.fill:
        c = n.fill.lstrip('#')
        rgb = tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))
        a = np.array(im)
        a[..., :3] = rgb
        im = Image.fromarray(a)
    im.save(n.dst)
    print('saved', n.dst, im.size, 'aspect %.2f' % (im.width / im.height))
