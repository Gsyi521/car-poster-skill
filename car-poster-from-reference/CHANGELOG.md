
## Unreleased
- Default shadow is now a soft natural ground shadow (tyre contact + sill curtain + ambient falloff, multiplied onto the poster background). The old hard-edged band remains as `style: "flat"`.
# Changelog

## v3.2
* `cutout.py`: hole fill rewritten - candidates are pixels equal to the measured studio colour (`--hole-tol`, replaces `--hole-white`) kept only where thick (morphological opening), so thin pure-white stripes connected to a window no longer get cleared with it and shaded white livery is kept. New: `--leak-open` (outer flood fill leaking along white stripes touching the silhouette), `--hole-extra '#RRGGBB@x0,y0,x1,y1'` (flat grey window glass), `--hole-keep x0,y0,x1,y1` (pure-white swoosh protection). SKILL.md documents them + `--sill-y` for generator shadow under splitters.
* Found on BMW M4 GT3 DTM 2024 (white livery on a white studio background, closed cabin).

## v3.1
* `cutout.py`: `--fill-holes` (default on): enclosed white studio background (cockpit/halo opening, gap between tyre and wing/floor, rear-wing slots, open-top cabins) is made transparent instead of being painted over as car. Detection = flat near-white (`--hole-white`, default 225) and thick (`--hole-min-thickness` x car width, default 0.35 %) so white lettering/logos/tyre print are kept; `--no-fill-holes` restores the old behaviour. Each cleared hole is printed.
* SKILL.md: cut-out step + pitfall about white left inside the car (check `car_cut_check.png` at full resolution, zoom every gap).

## v3
* **Anti-aliasing / sharpness (new hard rule 7).** Cause of the jagged Porsche front lip: the car was cut out with a
  binary flood-fill mask at generator resolution (1154 px), drawn UPscaled 1.19x on the poster, and the unsharp mask
  was applied to the RGBA image, i.e. it re-sharpened the alpha steps.
* New `scripts/upscale.py`: Real-ESRGAN x4 (ONNX, `--download`) -> LANCZOS to 2x, fallback LANCZOS + unsharp.
* `cutout.py`: soft sub-pixel alpha matte on the edge ring (un-mixing against the measured studio background,
  edge colours decontaminated, no white fringe); `--edge-erode` default 0; `--hard-alpha` keeps the old mask;
  warns if the cut-out is < 2000 px wide.
* `compose.py`: premultiplied-alpha LANCZOS for car/logo/wordmark, unsharp on colour only, vector layers 4x
  supersampled (was 2x); writes `car_edge` (lower-silhouette stair-step metric) and `car_source_scale` to `_layout.json`.
* `compare.py`: FIX rows `car source px / poster px >= 1.5` and `stair-steps p95 <= 0.25 px`; new `<prefix>_edges.png`
  4x zoom (front lip, rear lower edge, tyre; ref above result).
* `recolor.py`: dark paints (black/carbon) can now reach the target (black protection moves below the paint
  lightness) and the shift iterates until the sample equals the target exactly.
* `compare.py`: text baseline taken from a word without descender (the LaFerrari test 'Aperta' gave a false FIX).
* SKILL.md: pipeline order upscale -> cutout -> recolor, edge zoom review, open-top roof note, outputs list.

## v2
* **Shadow = flat, hard-edged band copied from the reference** (hard rule 4 rewritten). `compose.py`: `shadow.style: "flat"` is the only style
  (colour #1C1C1C, x 1.9 %-95 % of car width, 18 px thick, tapered round tips, shallow bottom arc, bottom edge = detected tyre bottom,
  slot between wheels filled up to the sill, no blur, nothing below the tyre line). The soft penumbra/umbra/tyre defaults were removed.
* `measure_ref.py` now measures the reference shadow (`shadow`: colour, x0/x1 fractions, bottom y, edge softness, px below tyre line).
* `compare.py`: shadow rows (colour, bottom edge, tips, hard edge, nothing below tyre line), shadow zoom image `<prefix>_shadow.png`,
  logo width ratio check (FIX > 2.0), wordmark occlusion checks (total / first / last letter hidden, roof overlap) from `<res>_layout.json`.
* `compose.py` writes `<out>_layout.json` (wordmark hidden %, roof overlap px, logo size).
* `recolor.py`: `--sample-only` / omitted `--target` for cars whose colour is already right (black/carbon/white); `--sample median` = body median.
* SKILL.md: refill every param for a different reference (examples hold BMW numbers), wide/oval logo sizing, wing must not hide the wordmark,
  roof overlap from the measured value, new file names for review crops (viewer caches by path).

## v1
Initial release.
