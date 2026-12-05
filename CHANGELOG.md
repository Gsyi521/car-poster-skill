# Changelog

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
