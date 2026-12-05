#!/usr/bin/env python3
"""Upscale the generated car image BEFORE cut-out (sharper detail + sub-pixel edges -> no jaggies).

  python3 scripts/upscale.py work/car_gen.jpg work/car_gen_hr.png [--scale 2] [--model PATH|auto|none]

Image generators return ~1024-1536 px wide images; the car is then drawn ~1370 px wide on the poster,
i.e. at <= 1:1 or even UPSCALED, so every hard edge of the cut-out shows staircase steps
(worst on long, nearly horizontal dark edges: front lip / splitter, sills, diffuser).
Fix: make the car source >= 2x the poster size, cut it out there, and let compose.py DOWNSAMPLE it
(LANCZOS, premultiplied alpha) -> natural anti-aliasing.

--model auto  : use Real-ESRGAN (realesr-general-x4v3, ONNX, ~5 MB) if found in models/ next to
                scripts/ or $CAR_POSTER_ESRGAN; download it with --download (Hugging Face
                tamnvcc/Real-ESRGAN-General-x4v3_float). Falls back to LANCZOS + mild unsharp mask.
--model none  : LANCZOS only.
The x4 result is reduced to --scale with LANCZOS (x4 -> x2 also removes ESRGAN artefacts).
Needs: pillow, numpy; onnxruntime for the ESRGAN path.
"""
import os, sys, argparse, urllib.request
import numpy as np
from PIL import Image, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
MODEL_URL = 'https://huggingface.co/tamnvcc/Real-ESRGAN-General-x4v3_float/resolve/main/onnx/model.onnx'
DEFAULT_MODEL = os.path.join(HERE, '..', 'models', 'realesr-general-x4v3.onnx')


def find_model(spec):
    if spec == 'none':
        return None
    cands = [spec] if spec not in (None, 'auto') else [os.environ.get('CAR_POSTER_ESRGAN', ''), DEFAULT_MODEL,
                                                        '/workspace/models/realesr-general-x4v3.onnx']
    for c in cands:
        if c and os.path.exists(c):
            return c
    return None


def esrgan_x4(img, model, tile=128, pad=12):
    import onnxruntime as ort
    sess = ort.InferenceSession(model, providers=['CPUExecutionProvider'])
    inp = sess.get_inputs()[0]
    fixed = isinstance(inp.shape[2], int)
    t = inp.shape[2] if fixed else tile
    a = np.asarray(img.convert('RGB')).astype(np.float32) / 255.0
    H, W, _ = a.shape
    out = np.zeros((H * 4, W * 4, 3), np.float32)
    step = t - 2 * pad
    ap = np.pad(a, ((pad, pad + t), (pad, pad + t), (0, 0)), mode='reflect')
    for y in range(0, H, step):
        for x in range(0, W, step):
            blk = ap[y:y + t, x:x + t].transpose(2, 0, 1)[None]
            r = sess.run(None, {inp.name: np.ascontiguousarray(blk)})[0][0].transpose(1, 2, 0)
            core = r[pad * 4:(pad + step) * 4, pad * 4:(pad + step) * 4]
            hh, ww = min(step, H - y) * 4, min(step, W - x) * 4
            out[y * 4:y * 4 + hh, x * 4:x * 4 + ww] = core[:hh, :ww]
    return Image.fromarray((np.clip(out, 0, 1) * 255 + .5).astype(np.uint8))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('src'); ap.add_argument('dst')
    ap.add_argument('--scale', type=float, default=2.0)
    ap.add_argument('--model', default='auto')
    ap.add_argument('--download', action='store_true', help='download the Real-ESRGAN ONNX model to models/')
    n = ap.parse_args()
    if n.download and not os.path.exists(DEFAULT_MODEL):
        os.makedirs(os.path.dirname(DEFAULT_MODEL), exist_ok=True)
        print('downloading', MODEL_URL)
        urllib.request.urlretrieve(MODEL_URL, DEFAULT_MODEL)
    im = Image.open(n.src).convert('RGB')
    W, H = im.size
    tw, th = int(round(W * n.scale)), int(round(H * n.scale))
    model = find_model(n.model)
    if model:
        try:
            big = esrgan_x4(im, model)
            out = big.resize((tw, th), Image.LANCZOS)
            how = 'Real-ESRGAN x4 -> LANCZOS'
        except Exception as e:
            print('ESRGAN failed (%s) -> LANCZOS fallback' % e)
            model = None
    if not model:
        out = im.resize((tw, th), Image.LANCZOS).filter(ImageFilter.UnsharpMask(1.2 * n.scale, 60, 2))
        how = 'LANCZOS + unsharp (no ESRGAN model; run with --download for sharper detail)'
    out.save(n.dst)
    print('saved', n.dst, out.size, 'from', (W, H), 'via', how)


if __name__ == '__main__':
    main()
