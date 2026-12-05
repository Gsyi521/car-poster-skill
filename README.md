# car-poster-from-reference

**EN** – Give an agent (a) a reference car poster/wallpaper and (b) a side-view photo of another car
(a model car is fine) and it remakes the poster for that car: it measures the reference, fetches the
brand's official logo/wordmark, generates and cuts out a flat side-view car, corrects the paint colour,
composes the poster with `params.json`, then compares side-by-side with numeric tolerances and
iterates. The main instructions for agents are in [`SKILL.md`](SKILL.md) (copy this folder into an
agent's skills directory, or point the agent at it).

**中文** – 只要提供 (a) 一张参考设计图 (b) 一张汽车/车模的侧面图，智能体就能照参考图的版式给这辆车做同款设计图：
测量参考图版式 → 获取品牌官方车标/字标 → 生成并抠出扁平侧视图的车 → 校正车漆颜色 → 用 `params.json` 排版 →
并排对照、按容差逐项审核并返工。使用说明见 [`SKILL.md`](SKILL.md)。

## Hard rules baked in / 已固化的硬规则
* Strictly match the reference layout / 严格对照参考图版式
* Top colour block == car body colour (paint corrected to the real colour) / 顶部色块与车身同色
* Official brand wordmark behind the roof, never a recoloured copy of the reference logo / 车顶后用官方字标
* Sharp, anti-aliased output: car upscaled >= 2x, soft matte, downsampled; zoom-check the front lip / 清晰无锯齿：车图先放大到 2 倍以上、软边抠图、再缩小合成，放大检查前唇
* Shadow copied exactly from the reference: flat, solid, hard-edged band flush with the tyre line - no blur/halo / 车底阴影严格照参考图：实心硬边的扁平色带，不要虚化的一圈深一圈浅

## Layout
```
SKILL.md              agent instructions (frontmatter name/description)
params.example.json   all layout numbers, colours, asset paths, shadow
requirements.txt
scripts/
  measure_ref.py      measure reference -> JSON layout spec
  fetch_commons.py    search/download official logos from Wikimedia Commons
  prep_asset.py       SVG/PNG logo -> tight transparent PNG (+ recolour)
  upscale.py          Real-ESRGAN (ONNX) / LANCZOS 2x upscale of the generated car before cut-out
  cutout.py           remove white background + generator shadow, soft anti-aliased alpha matte, detect wheels/sill
  recolor.py          paint-colour correction in Lab (or --sample-only for black/carbon cars), writes body_hex
  compose.py          params.json -> poster PNG (+ _noshadow twin)
  compare.py          side-by-side + numeric diff report with tolerances (+ shadow / edge zooms, jaggies, logo width, wordmark occlusion checks)
examples/
  porsche_911st.params.json   params used for the Porsche 911 S/T poster
  reference_spec.example.json measure_ref.py output for the reference poster
```

## Quick start
```bash
pip install -r requirements.txt
python3 scripts/measure_ref.py ref.jpg --out work/ref_spec.json
python3 scripts/upscale.py work/car_gen.jpg work/car_gen_hr.png --download
python3 scripts/cutout.py work/car_gen_hr.png work/assets/car_cut.png
python3 scripts/recolor.py work/assets/car_cut.png work/assets/car_final.png --target "#7BA5C3"   # or --sample-only
python3 scripts/compose.py work/params.json work/out.png
python3 scripts/compare.py ref.jpg work/out.png work/cmp
```
The car illustration itself (`car_gen.jpg`) comes from any image-generation tool using the photo as a
reference (prompt template in SKILL.md). Logos are fetched with `fetch_commons.py` / worldvectorlogo.
