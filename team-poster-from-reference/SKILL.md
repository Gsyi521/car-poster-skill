---
name: team-poster-from-reference
description: >-
  Use when someone gives a reference racing-team poster/wallpaper (colour block
  + team logo/name row + big lettering behind the car + flat side-view race car)
  and a side-view photo of a team car or model and wants the same design remade
  for that team.
---
> Scripts: `scripts/` sits next to this SKILL.md. If it is missing, get the full folder from https://github.com/Gsyi521/car-poster-skill/tree/main/team-poster-from-reference (clone https://github.com/Gsyi521/car-poster-skill) and run from that folder.

# team-poster-from-reference

Remake a reference **racing-team** poster (phone wallpaper: rounded colour block on top, a centred
"logo / name" row, big lettering behind the car's roof, a flat side-view race car with a flat ground
shadow) for another team and car, from only:

* **(a)** the reference poster image, and
* **(b)** a side-view photo of the team's car (a 1:43 / 1:18 model in a display case is fine),
* plus the team name and what goes behind the roof (ask the user if not given).

This is the team variant of `car-poster-from-reference` (same scripts, same pipeline). Only the
layout **semantics** change:

| element | car poster | team poster (this skill) |
|---|---|---|
| top colour block | car body colour | **team primary colour** (official brand colour, checked against the livery) |
| row logo | car brand crest | **team logo / lockup** (official vector; recolour white-on-dark parts dark for the grey row) |
| row text | model name | **team name** (e.g. `Oracle Red Bull Racing`) |
| roof lettering | car brand wordmark | **free parameter `wordmark`**: whatever the user names - the car's manufacturer, the title sponsor, or the model name (e.g. `RB20`); an official wordmark SVG **or** plain text + font |

All scripts are plain `python3` (Pillow + numpy; `opencv-python-headless` for cut-out; `cairosvg` for
SVG logos; `onnxruntime` for Real-ESRGAN - see `requirements.txt`). Paths are relative to this skill
folder. Work in a scratch folder, e.g. `work/<team>/`, with `assets/` and `fonts/` inside it.

## HARD RULES (from user feedback - never break them)

1. **Match the reference layout strictly ("严格参照参考图").** Same canvas, block height/radius, row
   position/size/gaps, text style, car size/position/facing, lettering height, shadow. Measure (step 1),
   never eyeball. When in doubt, the reference wins over "looks nice".
2. **Top block = team primary colour.** Take the hex from the official team logo/brand asset (e.g. the
   navy panel of the team lockup SVG) and check it reads like the livery's main colour. Do not use
   the reference's hex. Write it as an explicit hex in `block.color` (or `"auto"` = car body median if
   the user wants the body colour).
3. **Row = official team logo + thin slash + bold-italic team name**, text colour / cap height /
   baseline / gaps measured from the reference. Use the user's logo reference to pick the right
   lockup and fetch the OFFICIAL vector (Wikimedia Commons, worldvectorlogo, brand press kit) -
   never upscale a small PNG. A lockup made for a dark panel: strip the panel
   (`prep_asset.py --strip-bg-color`) and map its white parts to the reference logo colour
   (`--map "#fff=#000000"`); keep brand colours (red/yellow) as they are. Height = reference logo
   height within +15 % (stacked lockups need the upper end to stay legible).
4. **Roof lettering = exactly what the user asked for**, official form: an official wordmark SVG of the
   named brand, or - for a model name / plain word - text in a typeface that IMITATES THE REFERENCE LETTERING
   (the user's preference: "仿照图一"; e.g. the reference's Mercedes-Benz high-contrast serif -> a free/OFL serif
   such as EB Garamond; pick by rendering candidates at the reference cap height and comparing width, ink
   density and glyph shapes), with a free/OFL font (state font + licence). Only if the reference lettering is a
   neutral/generic face and the user wants a team look, use a face matching the team identity. Same colour as the reference lettering, same CAP HEIGHT
   as the reference lettering (measure the capital letter top to baseline), same occlusion: the car's
   top covers the bottom of the letters by the reference amount (`--roof-overlap`). Never a recoloured
   copy of the reference's brand lettering.
5. **Open-wheel / low cars (F1, IndyCar, LMP):** the airbox / engine intake and fins stick up much higher than
   the halo and cockpit. The user's preference: **centre the lettering horizontally over the tallest element
   (the airbox / intake mouth), sitting on top of it, with the airbox top covering the bottom of the letters by
   the reference amount (`--roof-overlap`, ~30 px at 1440 wide)** - like the reference's roof covering its
   lettering. Only the bottoms are covered, every letter stays legible (compose's `layout` line:
   first/last letter hidden <= 15 %, total <= 15 %). Find the airbox centre from the car's alpha profile
   (highest columns), set `wordmark.center_x` to it and tune `bottom_y` (baseline) until `overlap_px_at_roof`
   equals the reference overlap. (Replaces the older "shift sideways to avoid the airbox" rule.)
6. **Shadow = the generator side-view's OWN shadow (DEFAULT).** Same method as
   car-poster-from-reference: keep `car_gen.jpg` and use `shadow.style: "extract"` so the poster
   gets that render's real contact patch, sill curtain and ambient falloff, aligned to the poster
   car. Multiply as black onto the poster background. `style: "soft"` is the procedural fallback
   only when no generator image is kept. `style: "flat"` only if the user asks for the old hard
   band. Do NOT paint a solid grey pill.
7. **Car = flat, clean side view of THIS car** in its real livery, facing the same way as the reference,
   whole car incl. front and rear wing, no display case / reflections.
8. **Sharp, anti-aliased output - no jaggies.** Upscale the generated car (`upscale.py --scale 4` for
   thin open-wheel cars, >= 2 otherwise), soft matte cut-out (`cutout.py`, never `--hard-alpha`),
   premultiplied LANCZOS downsampling in compose (colour-only sharpening). compare.py FIXes
   `source/poster < 1.5` and lower-edge stair-steps p95 > 0.25 px; look at `cmp_edges.png`.
9. Always finish with the side-by-side compare; fix every `FIX` row (max ~4 rounds).

## Step 1 - deconstruct the reference
```
python3 scripts/measure_ref.py ref.jpg --out work/ref_spec.json
```
Gives canvas, background, block `{color,height,radius}`, row band (segments = logo / slash / each word,
`text_color` = colour of the title words, `darkest_color` = whole row incl. logo), car band
(`car.bottom_dark_y` tyre bottom, `band_x0/x1` incl. wings), `shadow` (colour, x0_frac/x1_frac, bottom y).
Then LOOK and measure by hand (crops saved under NEW names - the viewer caches by path):
* **Lettering:** cap top and baseline of a capital (e.g. the "M" left of the car: dark rows in that
  column range) -> `cap_height`; its colour; its x span / centre.
* **Roof overlap:** baseline minus the car's top at the lettering centre (zoom with a 10 px grid).
  AMG team reference: cap 2064-2215 (cap height ~150), roof top ~2183 -> overlap ~30 px.
* Shadow: for the *reference*, crop the tyre line to note layout geometry. For the result, use the generator side-view's own shadow (rule 6), not a copy of a flat reference band.
`examples/reference_spec.example.json` is the AMG team reference's output.

## Step 2 - assets
**a) Team logo (row).**
```
python3 scripts/fetch_commons.py search "<team> logo"
curl -L -o work/assets/team.svg https://cdn.worldvectorlogo.com/logos/<team-slug>.svg
python3 scripts/prep_asset.py work/assets/team.svg work/assets/team_logo.png --strip-bg-color "#001e3c" --map "#fff=#000000"
```
View it on the grey background; compare with the user's logo reference (same lockup/version).

**b) Roof lettering.** Either an official wordmark
(`prep_asset.py wordmark.svg wordmark.png`, then `wordmark.image`) or text:
```
curl -L -o work/fonts/EBGaramond.ttf "https://github.com/google/fonts/raw/main/ofl/ebgaramond/EBGaramond%5Bwght%5D.ttf"
```
`wordmark: {"text": "RB20", "font": "fonts/EBGaramond.ttf", "font_weight": 450, "cap_height": <ref cap>, "color": <ref>, "center_x": ..., "bottom_y": <baseline>}`
(`font_weight` = numeric weight of a variable font; `font_variation` = a named style instead).
Choose the face by imitating the reference lettering: render the same word in 8-10 free serif/sans candidates at
the reference cap height, compare ink width and ink density with the reference word and look at the glyphs
(M, e, r, B, z, R, 2, 0). Reference `Mercedes-Benz` (width 1335 px at cap 150, ink density 0.24) -> EB Garamond
wght 450 (1315 px, 0.24; SIL OFL). State font + licence in the report. Free fonts only.

**c) Team-name font**: bold italic sans as in the reference (compose auto-finds Open Sans Bold Italic).

**d) Car illustration.** Image generator, the photo as reference:
> Clean high-detail automotive illustration of the exact <car> in the reference photo: <year team car>, in its real livery: <main colour, key graphics, sponsor names, tyre markings>. Perfect orthographic side profile, car facing <LEFT|RIGHT> (same as the reference poster), whole car visible and centred, filling about 92 % of the image width. Studio configurator render, soft even lighting, crisp edges. Plain solid pure white background, no ground, no shadow, no display case, no reflections.

16:9. Check facing (flip if needed), whole car, livery right. Then:
```
python3 scripts/upscale.py work/car_gen.jpg work/car_gen_hr.png --scale 4 [--download]
python3 scripts/cutout.py work/car_gen_hr.png work/assets/car_cut.png
python3 scripts/recolor.py work/assets/car_cut.png work/assets/car_final.png --sample-only
```
`cutout.py` also clears ENCLOSED studio background (`--fill-holes`, default on): cockpit / halo opening, the
gap between the front tyre and the wing/floor, rear-wing slots, airbox mouth, see-through windows. It prints
`hole cleared: ...` for every blob. Look at `car_cut_check.png` (magenta) at full resolution and zoom every gap
(front end, cockpit/windows, under the floor, rear wing): no halo, wings/tyres whole, generator shadow gone, NO WHITE
left inside the car, no white livery (text, swooshes, stripes) removed. Tools when it is not right:
* a hole must equal the studio colour (`--hole-tol`, default 8) AND be thicker than `--hole-min-thickness`; painted
  white (shaded ~230-245) and thin stripes survive. The outer flood fill can leak along pure-white stripes that touch
  the silhouette: `--leak-open` (default on) cuts such tentacles.
* window glass is often flat light grey (e.g. 224), not white: `--hole-extra '#E0E1E1@x0,y0,x1,y1'` (colour AND a box
  around the window, input pixels; the box is mandatory because shaded white livery has the same grey).
* a swoosh painted exactly studio-white (touching the roof line) is wrongly cleared: protect it with
  `--hole-keep x0,y0,x1,y1` (blob centre inside the box).
* generator ground shadow left between a low splitter/diffuser and the tyre line (sill_y detected too low): pass
  `--sill-y <underside of the body in source px>`; everything under it except the tyre discs is removed.
A livery is not recoloured (`--sample-only`), unless the generator drifted from the real colour (`--target HEX`).

## Step 3 - compose
Copy `params.example.json` (AMG team reference numbers) to `work/params.json` and refill every value
from step 1: `canvas`, `block` (height, radius, team hex), `row` (center_y, logo_height, gaps, slash,
cap_height, baseline_y, text_color = `text_color`, text = team name), `wordmark` (image+width or
text+font+cap_height; `color`; `center_x`; `bottom_y` = baseline), `car` (width = band_x1-band_x0 incl.
wings, x = band_x0, bottom_y so tyres land on `bottom_dark_y`), `shadow` (default `{"enabled": true, "style": "extract", "extract_from": "car_gen.jpg"}`; `soft` fallback; `flat` only if asked).
```
python3 scripts/compose.py work/params.json work/out.png
```
The `layout` line prints the lettering's hidden % (total / first / last letter) and
`overlap_px_at_roof`; tune `bottom_y` until the overlap equals the reference, then `center_x`/size per rule 5.

## Step 4 - review loop (max 4 rounds)
```
python3 scripts/compare.py ref.jpg work/out.png work/cmp1 --roof-overlap <ref overlap px>
```
New prefix every round. FIX rows must be empty; then view `cmp_small.png`, `cmp_shadow.png`,
`cmp_edges.png` and crops of the row and the lettering. Tolerances as in the car skill (block +-4/8 px,
row centre +-6, logo height +-15 %, gaps +-8, baseline +-6, title-word colour sum diff <= 40, tyre y +-6,
car width +-3 %, roof overlap +-15 px, lettering hidden <= 30 % total / 35 % per end letter (aim <= 15 %
for legibility), soft-shadow sanity rows (or flat-band rows if style=flat), source/poster >= 1.5, stair-steps p95 <= 0.25). INFO rows (block colour,
row width, graphic width/centre/top) are expected to differ - but check the lettering cap height
against the reference by hand.

## Step 5 - outputs
`<team>_wallpaper.png` (reference size), `compare_small.png`, `compare.png`, `shadow_compare.png`,
`edge_zoom.png`. Report: colours (block hex + source, text hex, lettering hex), logo/wordmark/font
sources + licences, rounds and fixes, honest deviations (lettering narrower than a long reference word,
narrower lettering than a long reference word, AI-generated livery details).

## Pitfalls
* White left INSIDE the car (cockpit/halo opening, gap between tyre and front wing/diffuser, rear-wing slot, airbox mouth):
  enclosed background survives the outer flood fill; `cutout.py` clears it by default (`--fill-holes`). Always check
  `car_cut_check.png` zoomed; a vanished white livery panel: `--hole-keep x0,y0,x1,y1`, raise `--hole-min-thickness`, or `--no-fill-holes`;
  window glass left grey: `--hole-extra`; ground shadow left under the splitter: `--sill-y`.
* White-on-navy lockup on a grey row: strip the panel and `--map` white -> dark, otherwise white text vanishes.
* compare's "darkest colour" is the logo; the title colour check uses the word segments (`text_color`).
* Thin F1 parts (front wing, floor edge, wheel tethers): use `--scale 4` upscale or the stair-step metric
  may FIX at ~0.26 px.
* Lettering words with descenders/serifs: measure cap height on a capital without descender.
* Short lettering (4 chars like RB20) is much narrower than a long reference word at the same cap height: keep the
  cap height, centre it over the airbox (rule 5) and mention the width difference in the report.
* Default shadow is the generator image's own (`style: "extract"`, keep `car_gen.jpg`). Use `style: "flat"` with the reference shadow colour from `measure_ref.py` only when the user asks for the old hard band (BMW #1C1C1C, AMG team #1E1E1E, etc.). Use `style: "soft"` only if the generator image was not kept.
* Viewer caches images by path: new file names for every crop.
