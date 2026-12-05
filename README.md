# car-poster-skill

A collection of generic agent skills for remaking car-model poster / phone-wallpaper designs from a reference image. Each folder is a self-contained skill (`SKILL.md` + `scripts/`).

| Skill | Use when |
|---|---|
| [`car-poster-from-reference/`](car-poster-from-reference) | Brand poster: body-colour block, brand logo + model name row, brand lettering behind the car. |
| [`team-poster-from-reference/`](team-poster-from-reference) | Racing-team poster: team-colour block, team logo + team name row, car brand / model lettering behind the car. |

## 中文
本仓库收录多个通用智能体 skill，用参考设计图 + 车模侧面图重做同款海报/壁纸。每个子文件夹都是独立的 skill：
- `car-poster-from-reference/`：品牌版（车身色色块 + 车标/车型标题 + 车顶品牌字标）
- `team-poster-from-reference/`：车队版（车队主色色块 + 车队 logo/队名 + 车顶赛车品牌或车型字）

Install: copy a folder into your agent's skills directory, `pip install -r requirements.txt`, then follow its SKILL.md. Licence: MIT (see LICENSE).
