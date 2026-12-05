---
name: car-poster-from-reference
description: Use when the user gives a reference poster/wallpaper (brand colour block + logo row + brand lettering + car + title) and a side-view photo of another car or model car and wants the SAME design remade for that car - measure the reference, build assets, generate a flat side-view car, compose, compare and iterate until the layout matches.
---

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
4. **Add a clearly dark contact shadow under the car** (peak ~85-95 % black in the slot between
   the wheels / under the sills and tyres, soft falloff, ~30-50 % wide penumbra) even if the
   reference has none or a faint one - the user wants the car grounded.
5. **Logo row = official brand crest/logo + thin slash + bold-italic model name**, text colour and
   cap height measured from the reference.
6. **Car = flat, clean side view of THIS car** (same colour, wheels, facing the same way as the
   reference), background removed, sitting on the poster's flat background.
7. Always finish with the side-by-side compare and fix every `FIX` row (max ~4 rounds).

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
car width %, car bottom y, shadow present or not.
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
background. Then cut it out:
```
python3 scripts/cutout.py work/car_gen.jpg work/assets/car_cut.png        # writes car_cut.meta.json + car_cut_check.png
```
Open `car_cut_check.png` (magenta background): no white halo, tyres whole, ground shadow gone,
sill/bumper not clipped. If the sill line was mis-detected pass `--sill-y N` / `--ground-y N`
(source pixels), wheels with `--wheels cx,cy,r cx,cy,r`, or `--bg-tol 12` for greyish backgrounds.
(`rembg` can be used instead for non-white backgrounds - then write the meta by hand.)

**d) Paint colour correction (rule 2).** Image generators drift (e.g. pale blue comes out mint).
Look up the car's official colour name and pick the hex that renders as that colour (colour
databases, press photos; for light metallics choose a mid-tone, not the highlight).
```
python3 scripts/recolor.py work/assets/car_cut.png work/assets/car_final.png --target "#7BA5C3"
```
It Lab-shifts only body pixels (wheels, tyres, black trim, glass-black, highlights are
protected) so a flat door area lands exactly on the target, prints before/after, and writes
`body_hex` into `car_final.meta.json` -> the top block uses `"color": "auto"`.
Check the result visually (wheels must keep their own colour).

## Step 3 - compose
Copy `params.example.json` to `work/params.json` and fill EVERY number from the step-1 spec:
* `canvas` size & `bg` = reference; `block.height`, `block.radius` = reference; `block.color: "auto"`.
* `row`: `center_y` (band cy), `logo_height` = reference logo segment height (+-5 %), `slash`
  dx/height/width/center_y from the slash segment, gaps = distances between segments, `cap_height`
  and `baseline_y` from a capital-letter segment (y1), `text_color` = `darkest_color`, `text` = title.
* `wordmark`: `width` (see sizing below), `bottom_y` = car roof top + overlap (reference overlap,
  ~35 px at 1440 wide), `color` = same as the reference graphic's main colour (white if white).
  Sizing: the official wordmark is flatter than the reference logo, so it cannot match the
  reference graphic's height. Choose the width so it is clearly large (typically 75-95 % of the
  car width) while its vertical centre sits near the reference graphic's centre; keep the aspect.
* `car`: `width` = reference car width (band_x1-band_x0), `x` = band_x0, `bottom_y` such that the
  tyre bottom lands on `car.bottom_dark_y` of the reference (tyre bottom is ~3 px above the image
  bottom edge; check in step 4).
* `shadow`: defaults are dark (umbra 0.9, penumbra 0.5, tyre 0.92). Do not lighten them.
```
python3 scripts/compose.py work/params.json work/out.png
```
(also writes `out_noshadow.png`, used by compare for geometry.)

## Step 4 - review loop (max 4 rounds)
```
python3 scripts/compare.py ref.jpg work/out.png work/cmp [--guides]
```
Writes `cmp.png`, `cmp_small.png` (side-by-side), `cmp_report.json`, prints a table with
FIX / OK / INFO. Then VIEW `cmp_small.png` and crops of the brand row and car at full size,
and walk the checklist:

| check | tolerance (at 1440 px width, scales with width) |
|---|---|
| canvas size equal | exact |
| block height / corner radius | +-4 px / +-8 px |
| block colour = car body hex | exact (same value) |
| brand-row centre y / x | +-6 px |
| logo height, slash height | +-8 px (logo +-15 %) |
| gap logo->slash, slash->text | +-8 px |
| text cap-height top/bottom y | +-6 px |
| text colour | close (sum RGB diff <= 40) |
| car tyre-bottom y | +-6 px |
| car width / left / right | +-3 % of canvas |
| roof overlaps wordmark about like the reference | +-15 px |
| shadow clearly dark under sills & tyres, soft edge | visual |
| wordmark official, not recoloured reference logo; car faces same way | visual |

INFO rows (row width, graphic footprint, block colour) are expected to differ. For every `FIX`
or visual miss: edit `params.json` (or redo a step 2 asset), re-render, re-compare. Stop when
the FIX list is empty and the visual checklist passes; after 4 rounds report what remains.

## Step 5 - outputs
* `<name>_wallpaper.png` (same size as the reference) and `compare_small.png` (and `compare.png`).
* Report to the user: files, layout spec used, colours (block hex = body hex, text hex), logo/
  wordmark sources, font, rounds and fixes, and honest remaining differences (wordmark flatter
  than the reference graphic, crest not round, AI-generated car details, name length).

## Pitfalls
* Image tool returned a mint/grey car for a blue car -> always run `recolor.py`.
* Car cropped by the generator or facing the wrong way -> regenerate / flip first.
* Wordmark SVG from a logo site includes a white background or a trademark symbol -> view it,
  use `prep_asset.py` (bg strip) or another source file.
* Do not skip the shadow; do not use the reference brand's colours/stripes/letters anywhere.
* `compare.py` measures geometry on `out_noshadow.png` automatically; keep that file next to `out.png`.
