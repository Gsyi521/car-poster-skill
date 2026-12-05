---

name: car-poster-from-reference
description: >-
  Use when someone gives a reference car poster/wallpaper (colour block + logo
  row + brand lettering + car) and a side-view photo of another car or model car
  and wants the same design remade for that car.
---
> Scripts: `scripts/` sits next to this SKILL.md. If it is missing, get the full folder from https://github.com/Gsyi521/car-poster-skill/tree/main/car-poster-from-reference (clone https://github.com/Gsyi521/car-poster-skill) and run from that folder.

# car-poster-from-reference

Remake a reference car poster (typical: phone wallpaper with a rounded colour block on top,
a centred "logo / model name" row, a big brand graphic behind the roof, a flat side-view car
with a ground shadow) for a different car, from only:

* **(a)** the reference poster image, and
* **(b)** a side-view photo of the target car (a model-car photo is fine).

All scripts are plain `python3` (Pillow + numpy; `opencv-python-headless` for cut-out;
`cairosvg` for SVG logos - see `requirements.txt`). Paths below are relative to this skill folder.
Work in a scratch folder, e.g. `work/<car>/`, with `assets/` inside it.

## HARD RULES (learned from user feedback - never break them)

1. **Match the reference layout strictly.** Same canvas size/aspect, same block height and corner
   radius, same logo-row position/size/gaps, same text style, same car size/position/facing.
   Measure it (step 1) - do not eyeball. When in doubt, the reference wins over "looks nice".
2. **Top colour block = the car's actual body colour**, the same hex as the car's paint in the
   poster. If the generated car's paint drifted from the real named colour, correct the car's
   paint (step 2d) and take the block colour from the corrected car (`"color": "auto"`).
3. **Behind the roof use the target brand's OFFICIAL wordmark / lettering** (e.g. the real
   PORSCHE / BUGATTI / FERRARI logotype SVG). Never a recoloured imitation of the reference
   brand's graphic (no fake "M stripes" in other colours, no number art standing in for a logo).
   Same role as the reference graphic: large, centred, roof overlapping its bottom by about the
   same amount as in the reference.
4. **Shadow = the generator side-view's OWN shadow (DEFAULT).** Do not invent a flat hard band, and
   do not substitute a procedural stand-in, when the generated image is available. Keep
   `car_gen.jpg` (the white-background studio render from step 2c) in the work folder. `compose.py`
   default is `shadow.style: "extract"`: it locates the cut-out car in that image, takes the
   darkening relative to white everywhere the car is transparent (the real contact patch, sill
   curtain and ambient falloff), and places it under the poster car with the same scale and origin.
   Set `shadow.extract_from` if the file is not named `car_gen.jpg`. Multiply the density as black
   onto the poster background (do not paste the white-background RGB, or you will get a light halo
   on a grey poster). `style: "soft"` is the procedural fallback only when no generator image is
   kept. `style: "flat"` is the old hard band, only if the user asks for it. Do NOT paint a solid
   grey pill.
5. **Logo row = official brand crest/logo + thin slash + bold-italic model name**, text colour and
   cap height measured from the reference.
6. **Car = flat, clean side view of THIS car** (same colour, wheels, facing the same way as the
   reference), background removed, sitting on the poster's flat background.
7. **Output must be sharp and anti-aliased - no jaggies anywhere.** The user spotted staircase
   steps on a Porsche front lip. The car must be DOWNSAMPLED onto the poster, never drawn at 1:1 or
   upscaled: upscale the generated image to >= 2x first (`upscale.py`, Real-ESRGAN), cut it out with
   the soft sub-pixel matte (`cutout.py`, never a binary mask), and let `compose.py` resize with
   premultiplied LANCZOS (it sharpens colour only, never alpha; vector layers are 4x supersampled).
   Zoom-check the lowest edges (front lip/splitter, sills, diffuser) and the wheels at 4x
   (`cmp_edges.png`); compare.py FIXes `car source px / poster px < 1.5` and stair-steps p95 > 0.25 px.
8. Always finish with the side-by-side compare and fix every `FIX` row (max ~4 rounds).

## Inputs
| name | meaning |
|---|---|
| `ref` | reference poster image |
| `photo` | side-view photo of the target car (the model/car to put in the poster) |
| brand / model name | e.g. brand "Porsche", title "Porsche 911 S/T" (ask or read from the user's text) |
| real paint colour | the car's official colour name (e.g. "Shore Blue") - needed for rule 2 |

## Step 1 - deconstruct the reference
```
python3 scripts/measure_ref.py ref.jpg --out work/ref_spec.json
```
Output (all px of the reference): canvas size, background hex, top block `{color,height,radius}`,
`bands[]` (brand row: bbox, `segments` = logo / slash / each word, `darkest_color` = text colour),
the last band (graphic + car): `graphic_top`, `car.bottom_dark_y` (tyre bottom), `car.band_x0/x1`.
Also LOOK at the reference (crop the car band and the brand row with PIL and view them) and
write a short layout spec: block % of height, logo size, slash size/gaps, text cap height (the
height of a capital letter segment), graphic footprint, how much the roof covers the graphic,
car width %, car bottom y, and the SHADOW of the *reference* (kept for layout geometry). For the result poster use the soft
natural shadow (rule 4), not a copy of a flat reference band. Crop the generator side-view under
the tyres (save crops under NEW file names) and match that look.
`examples/reference_spec.example.json` shows a real output.

## Step 2 - assets
**a) Official logo (crest) and wordmark.** Fetch SVGs, never redraw from memory.
```
python3 scripts/fetch_commons.py search "Porsche Wortmarke"        # Wikimedia Commons
python3 scripts/fetch_commons.py get "File:Porsche Wortmarke.svg" work/assets/wordmark.svg
curl -L -o work/assets/crest.svg https://cdn.worldvectorlogo.com/logos/<brand>-<n>.svg   # alt. source
python3 scripts/prep_asset.py work/assets/wordmark.svg work/assets/wordmark.png --fill "#FFFFFF"
python3 scripts/prep_asset.py work/assets/crest.svg   work/assets/crest.png
```
`prep_asset.py` strips a white background rect, crops to the opaque bbox, optional single-colour
fill (use for wordmarks; keep the full colour for crests). Look at the PNGs on grey before using
them (wrong/old/partial logos are common on logo sites). Prefer the *horizontal wordmark*
(letters only) for the roof lettering and the *crest/roundel* for the brand row. Wordmarks are
usually very wide and flat (aspect 8-15:1); keep the aspect (never stretch) and size it by width.

**b) Font** for the model name: bold italic sans. Reference style is usually Segoe UI / Open Sans
Bold Italic. `compose.py` auto-finds Open Sans / Noto Sans / Roboto / DejaVu italic fonts; for a
better match download Open Sans (OFL):
`curl -L -o OpenSans-Italic.ttf "https://github.com/google/fonts/raw/main/ofl/opensans/OpenSans-Italic%5Bwdth%2Cwght%5D.ttf"`
and set `row.font`. A variable font uses `font_variation: "Bold Italic"`. If only an upright font
exists use `row.italic_shear: 0.2`. Text size is set by `cap_height` (measured from the reference).

**c) Car illustration.** Generate a flat, clean, studio side view with an image-generation tool,
giving the photo as reference image. Prompt template (fill the <>):
> Clean high-detail automotive illustration of the exact car in the reference photo: a <brand model year/generation> in <real paint colour name, described: pale sky blue ...>, <wheel colour/style>, <distinctive details: spoiler, roof, fenders>. Perfect orthographic side profile, car facing <LEFT|RIGHT> (same as the reference poster), whole car visible and centred, filling about 90 % of the image width. Studio configurator render, soft even lighting, crisp edges. Plain solid pure white background, no ground, no shadow, no text, no display case, no reflections of surroundings.

Aspect 16:9. Check: same facing as the reference (flip horizontally with PIL if not), whole car
in frame, wheels/colour sensible. Regenerate if the car is cropped, 3/4 view or has a busy
background. Then upscale it (rule 7) and cut it out at the high resolution:
```
python3 scripts/upscale.py work/car_gen.jpg work/car_gen_hr.png --scale 2 [--download]   # Real-ESRGAN x4 -> 2x
python3 scripts/cutout.py work/car_gen_hr.png work/assets/car_cut.png     # writes car_cut.meta.json + car_cut_check.png
```
`upscale.py` uses the Real-ESRGAN ONNX model (`realesr-general-x4v3`, ~5 MB, needs `onnxruntime`);
`--download` fetches it into `models/` once. Without it, it falls back to LANCZOS + unsharp mask (still
fixes the jaggies, a bit softer). The cut-out should be >= 2000 px wide (cutout.py warns otherwise).
`cutout.py` makes a soft alpha matte on the edge ring (colour un-mixing against the measured studio
background, no white fringe); `--hard-alpha` is the old jagged binary mask - do not use it.
**Enclosed background (holes):** white studio background that is NOT connected to the outside - the cockpit /
halo opening, the gap between a tyre and the wing/floor, rear-wing slots, an open-top cabin, the airbox mouth -
is NOT removed by the outer flood fill. `cutout.py --fill-holes` (default on; `--no-fill-holes` to disable)
makes blobs transparent that equal the studio colour (`--hole-tol`, default 8) AND are thick (opening radius
`--hole-min-thickness` x car width, default 0.35 %), so painted (shaded) white livery and thin white lettering / logos /
stripes / tyre print are kept; it prints each `hole cleared: bbox ...`. Extra tools: `--leak-open` (default on) cuts
thin background tentacles that leak into the car along pure-white stripes touching the silhouette;
`--hole-extra '#E0E1E1@x0,y0,x1,y1'` also clears flat grey window glass inside a box (box mandatory);
`--hole-keep x0,y0,x1,y1` protects a swoosh painted exactly studio-white; `--sill-y N` removes a generator ground
shadow left under a low splitter/diffuser. The poster background shows through the cleared holes.
Open `car_cut_check.png` (magenta background): no white halo, NO WHITE INSIDE THE CAR (gaps between wheels/wings, cockpit, windows of open cars), tyres whole, ground shadow gone,
sill/bumper not clipped, and zoom the front lip / lowest edges: they must be smooth (no steps). If the sill line was mis-detected pass `--sill-y N` / `--ground-y N`
(pixels of the image you pass in, i.e. the upscaled one), wheels with `--wheels cx,cy,r cx,cy,r`, or `--bg-tol 12` for greyish backgrounds.
(`rembg` can be used instead for non-white backgrounds - then write the meta by hand.)

**d) Paint colour correction (rule 2).** Image generators drift (e.g. pale blue comes out mint).
Look up the car's official colour name and pick the hex that renders as that colour (colour
databases, press photos; for light metallics choose a mid-tone, not the highlight).
```
python3 scripts/recolor.py work/assets/car_cut.png work/assets/car_final.png --target "#7BA5C3"
```
If the generated colour is ALREADY the real paint (black / carbon / white / any car that
came out right) do not recolour: `python3 scripts/recolor.py assets/car_cut.png assets/car_final.png --sample-only`
(or `--target` omitted) copies the car and records the body colour as `body_hex` (median of all body
pixels, wheels excluded - robust on glossy/carbon bodies where one door box varies a lot; the same
`--sample median` option works together with `--target`). Otherwise it Lab-shifts only body pixels (wheels, tyres, black trim, glass-black, highlights are
protected; for dark paints the black protection moves below the paint's lightness) and iterates
until a flat door area lands exactly on the target, prints before/after, and writes
`body_hex` into `car_final.meta.json` -> the top block uses `"color": "auto"`.
Check the result visually (wheels must keep their own colour).

## Step 3 - compose
Copy `params.example.json` to `work/params.json` and fill EVERY number from the step-1 spec:
* `canvas` size & `bg` = reference; `block.height`, `block.radius` = reference; `block.color: "auto"`.
* ALL numbers come from THIS reference's spec. `params.example.json` and `examples/*.json` hold the
  BMW reference's numbers: they are only valid if your reference IS that BMW poster; for any other
  reference refill every value (canvas, block, row, wordmark, car, shadow) from `measure_ref.py`.
* `row`: `center_y` (band cy), `logo_height` = reference logo segment height (+-5 %), `slash`
  dx/height/width/center_y from the slash segment, gaps = distances between segments, `cap_height`
  and `baseline_y` from a capital-letter segment (y1), `text_color` = `darkest_color`, `text` = title.
  Wide/oval crest (e.g. Bugatti macaron, aspect 2:1): the row gets much wider. Keep the height
  within -15 % of the reference logo height (use ~-12 %: 118 vs 136) and check the width ratio
  (compare.py: logo width ratio must be <= 2.0).
* `wordmark`: `width` (see sizing below), `bottom_y` = car roof top + overlap (reference overlap,
  ~35 px at 1440 wide), `color` = same as the reference graphic's main colour (white if white).
  Sizing: the official wordmark is flatter than the reference logo, so it cannot match the
  reference graphic's height. Choose the width so it is clearly large (typically 75-95 % of the
  car width) while its vertical centre sits near the reference graphic's centre; keep the aspect.
  The rear wing / spoiler must not hide the wordmark's last letter: shift `center_x` left or shrink
  the width until compose.py's `layout` line shows first/last letter hidden <= 35 % (compare.py
  checks it). Set `bottom_y` from the measured roof overlap (compose prints `overlap_px_at_roof`,
  target ~35 px at 1440 wide, +-15), not from a guess: the roof peak is not the top of the car image
  (a wing is higher).
* `car`: `width` = reference car width (band_x1-band_x0), `x` = band_x0, `bottom_y` such that the
  tyre bottom lands on `car.bottom_dark_y` of the reference (tyre bottom is ~3 px above the image
  bottom edge; check in step 4).
* `shadow`: default `{"enabled": true, "style": "extract", "extract_from": "car_gen.jpg"}`.
  This lifts the generator image's own shadow and aligns it to the poster car. Leave
  `extract_gain` at 1.0 unless the user asks to strengthen or weaken it. `style: "soft"` is the
  procedural fallback (tyre contact + sill curtain + ambient) when no generator image is kept.
  `style: "flat"` with `color` is the legacy hard band only.
```
python3 scripts/compose.py work/params.json work/out.png
```
(also writes `out_noshadow.png`, used by compare for geometry, and `out_layout.json` with the
wordmark occlusion / roof overlap / logo size.)

## Step 4 - review loop (max 4 rounds)
```
python3 scripts/compare.py ref.jpg work/out.png work/cmp [--guides]
```
Writes `cmp.png`, `cmp_small.png` (side-by-side), `cmp_shadow.png` (shadow zoom, ref above result),
`cmp_edges.png` (4x zoom of front lip / rear lower edge / front tyre, ref above result - look at it for jaggies),
`cmp_report.json`, prints a table with FIX / OK / INFO. Use a NEW prefix every round (cmp1, cmp2 ...)
and new names for every crop you view: the image viewer shows a cached picture when the path is unchanged. Then VIEW `cmp_small.png` and crops of the brand row and car at full size,
and walk the checklist:

| check | tolerance (at 1440 px width, scales with width) |
|---|---|
| canvas size equal | exact |
| block height / corner radius | +-4 px / +-8 px |
| block colour = car body hex | exact (same value) |
| brand-row centre y / x | +-6 px |
| logo height, slash height | +-8 px (logo +-15 %) |
| gap logo->slash, slash->text | +-8 px |
| text cap-height top / baseline y (word without descender) | +-6 px |
| text colour | close (sum RGB diff <= 40) |
| car tyre-bottom y | +-6 px |
| car width / left / right | +-3 % of canvas |
| roof overlaps wordmark about like the reference | +-15 px |
| shadow matches the generator side-view (same shape, softness, tyre contact); not a flat hard pill | compare.py extract/soft rows + view a crop of `car_gen.jpg` above the poster shadow |
| logo width ratio <= 2.0 (oval crest) | compare.py |
| wordmark: not hidden by wing (first/last letter <= 35 %), roof overlap 35 +-15 px | compare.py |
| car source px / poster px >= 1.5; lower-edge stair-steps p95 <= 0.25 px; `cmp_edges.png` smooth | compare.py + visual |
| wordmark official, not recoloured reference logo; car faces same way | visual |

INFO rows (row width, graphic footprint, block colour) are expected to differ. For every `FIX`
or visual miss: edit `params.json` (or redo a step 2 asset), re-render, re-compare. Stop when
the FIX list is empty and the visual checklist passes; after 4 rounds report what remains.

## Step 5 - outputs
* `<name>_wallpaper.png` (same size as the reference), `compare_small.png` (and `compare.png`),
  `shadow_compare.png` (= `cmp_shadow.png`) and `edge_zoom.png` (= `cmp_edges.png`).
* Report to the user: files, layout spec used, colours (block hex = body hex, text hex), logo/
  wordmark sources, font, rounds and fixes, and honest remaining differences (wordmark flatter
  than the reference graphic, crest not round, AI-generated car details, name length).

## Pitfalls
* White left INSIDE the car (cockpit/halo opening, gap between tyre and wing/diffuser, rear-wing slot, airbox mouth):
  enclosed background survives the outer flood fill. `cutout.py` clears it by default (`--fill-holes`); check
  `car_cut_check.png` (magenta) at full resolution - zoom every gap - and tune `--hole-min-thickness` / `--hole-extra` / `--hole-keep` / `--sill-y`.
  A big white livery area that vanished: `--hole-keep x0,y0,x1,y1`, raise `--hole-min-thickness`, or `--no-fill-holes`.
* Image tool returned a mint/grey car for a blue car -> always run `recolor.py`.
* Jagged front lip / sills -> the car was cut out at generator resolution or with a hard mask:
  rerun `upscale.py` + `cutout.py` (soft matte). Never sharpen the alpha channel.
* Upscaling can shift a dark paint slightly (ESRGAN adds contrast): if the block colour must stay a
  value the user already approved, pass it as `--target` so body and block land on it exactly.
* Titles with descenders (p, g, y): compare.py takes the baseline from a word without descender;
  italic words can merge into one measured segment - that is fine.
* Open-top cars (roadster/spider): the "roof" for the wordmark overlap is the top of the windscreen
  frame / roll hoops; compose.py's `overlap_px_at_roof` measures the central 50 % of the wordmark,
  so check visually that the hoops, not just the windscreen, cover the letters about as in the reference.
* Car cropped by the generator or facing the wrong way -> regenerate / flip first.
* Wordmark SVG from a logo site includes a white background or a trademark symbol -> view it,
  use `prep_asset.py` (bg strip) or another source file.
* Do not skip the shadow. Default is the generator image's own shadow (`style: "extract"`, keep `car_gen.jpg`). Do not go back to a flat hard pill unless the user asks for `style: "flat"`. Use `style: "soft"` only if the generator image was not kept.
  Soft is the default: contact + sill + ambient, multiply-darkened. A soft skirt a few px below the
  tyre line is expected; a huge puddle is not. Do not use the reference brand's colours/stripes/letters anywhere.
* Black / carbon / white cars: `recolor.py --sample-only` (no recolour), block colour = body median.
* Oval crest, long title, wide wordmark: INFO rows are expected, but obey the logo-width and wordmark
  occlusion checks above.
* Review images: re-reading the same path shows a cached image; save crops under new names.
* `compare.py` measures geometry on `out_noshadow.png` automatically; keep that file next to `out.png`.
