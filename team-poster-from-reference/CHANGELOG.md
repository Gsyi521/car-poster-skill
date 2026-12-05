# Changelog

## v1.1
* `cutout.py` (shared with car skill v3.1): `--fill-holes` default on - enclosed white background (cockpit/halo, tyre-to-front-wing gap, rear-wing slot, airbox mouth) becomes transparent; thin white livery text is kept (thickness test). Skill: cut-out step + pitfall.
* Lettering style: imitate the reference lettering's typeface (user preference). Tested: reference serif `Mercedes-Benz` -> EB Garamond (SIL OFL) wght 450 for `RB20`; `wordmark.font_weight` (numeric variable-font weight) added to `compose.py`.
* Rule 5 rewritten: centre the lettering over the tallest element (airbox) with the reference overlap (~30 px) instead of shifting it sideways.
* Example replaced by the new Oracle Red Bull Racing RB20 result.

## v1 (team variant, forked from car-poster-skill v3)
* Layout semantics for racing-team posters: block = team primary colour (explicit hex), row = team logo + team
  name, roof lettering = free parameter (manufacturer / title sponsor / model name).
* `compose.py`: `wordmark` can be plain text (`text`, `font`, `font_variation`, `letter_spacing`) and can be
  sized by `cap_height` (reference letter height) instead of `width`; `bottom_y` = baseline.
* `prep_asset.py`: `--strip-bg-color HEX` removes a coloured backing panel of a lockup SVG; `--map SRC=DST`
  recolours fills (white-on-navy lockup -> dark letters for a grey row).
* `measure_ref.py`: `text_color` measured on the title word segments only (the logo can be a different colour);
  `compare.py` checks it (whole-row darkest colour becomes INFO).
* `compare.py`: `--roof-overlap N` (reference lettering overlap; AMG team ref ~30 px, BMW ref 35).
* SKILL.md: open-wheel cars (halo / engine cover is the "roof", airbox must not hide letters, `center_x` shift
  allowed and reported), `upscale.py --scale 4` for thin F1 parts, lettering cap height measured by hand.
* Test: Oracle Red Bull Racing RB20 on the AMG GT3 "Max Verstappen" team reference - FIX list empty.

Base pipeline history: see ../car-poster-from-reference/CHANGELOG.md (v1-v3).
