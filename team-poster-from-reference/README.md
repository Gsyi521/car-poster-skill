# team-poster-from-reference

**EN** – Give an agent (a) a reference racing-team poster/wallpaper and (b) a side-view photo of a team's car
(a model car is fine) and it remakes the poster for that team: it measures the reference, fetches the team's
official logo, builds the roof lettering (official wordmark or text + free font), generates and cuts out a flat
side-view car, composes with `params.json`, then compares side-by-side with numeric tolerances and iterates.
Agent instructions: [`SKILL.md`](SKILL.md). Team variant of
[car-poster-skill](../car-poster-from-reference) - same pipeline, layout semantics changed.

**中文** – 提供 (a) 一张赛车车队参考设计图 (b) 一张车队赛车/车模的侧面图，智能体就能照参考图版式做该车队的同款设计图：
顶部色块 = 车队主色调；标题行 = 车队 logo + 车队名；车顶后面的大字 = 用户指定的内容（赛车品牌 / 冠名商 / 车型名，如 RB20）。
测量参考图 → 获取官方 logo → 生成车顶大字 → 生成并抠出侧视图赛车 → 排版 → 并排对照、按容差审核返工。

## Hard rules / 硬规则
* Strictly match the reference layout / 严格参照参考图版式
* Top block = team primary colour / 顶部色块 = 车队主色调
* Row = official team logo (vector, white parts mapped dark for the grey row) + team name / 标题行 = 官方车队 logo + 车队名
* Roof lettering = what the user names, official wordmark or text in a free font, reference cap height & roof overlap, every letter legible / 车顶大字按用户指定，高度和遮挡量照参考图，字母不能被挡到看不清
* Flat, hard-edged shadow copied from the reference / 阴影照参考图：实心硬边扁平色带
* Sharp, anti-aliased car (upscale x4, soft matte, downsample) / 清晰无锯齿

## Layout
```
SKILL.md              agent instructions (frontmatter name/description)
params.example.json   layout numbers of the AMG GT3 team reference (refill for another reference)
requirements.txt
scripts/
  measure_ref.py      reference -> JSON spec (block, row segments, title text colour, car band, shadow)
  fetch_commons.py    search/download official logos from Wikimedia Commons
  prep_asset.py       SVG/PNG -> tight transparent PNG; --strip-bg-color, --map "#fff=#000000", --fill
  upscale.py          Real-ESRGAN (ONNX, --download) / LANCZOS upscale of the generated car
  cutout.py           white background + generator shadow removal, soft anti-aliased matte, wheels/sill
  recolor.py          paint correction or --sample-only
  compose.py          params.json -> poster (+ _noshadow twin, _layout.json); wordmark = image or text+font
  compare.py          side-by-side + tolerance report (+ shadow / edge zooms); --roof-overlap
examples/
  redbull_rb20.params.json        Oracle Red Bull Racing RB20 test poster
  redbull_rb20_wallpaper_720.jpg  result (half size)
  redbull_rb20_compare_small.jpg  reference vs result
  reference_spec.example.json     measure_ref.py output of the AMG team reference
models/README.md      how to get the Real-ESRGAN model (not in git)
```

## Quick start
```bash
pip install -r requirements.txt
python3 scripts/measure_ref.py ref.jpg --out work/ref_spec.json
python3 scripts/prep_asset.py team.svg work/assets/team_logo.png --strip-bg-color "#001e3c" --map "#fff=#000000"
python3 scripts/upscale.py work/car_gen.jpg work/car_gen_hr.png --scale 4 --download
python3 scripts/cutout.py work/car_gen_hr.png work/assets/car_cut.png
python3 scripts/recolor.py work/assets/car_cut.png work/assets/car_final.png --sample-only
python3 scripts/compose.py work/params.json work/out.png
python3 scripts/compare.py ref.jpg work/out.png work/cmp1 --roof-overlap 30
```
Logos and car liveries are trademarks of their owners; the example is a fan-art test.
Fonts are not shipped: download free fonts (e.g. Barlow Condensed, SIL OFL) as described in SKILL.md.
