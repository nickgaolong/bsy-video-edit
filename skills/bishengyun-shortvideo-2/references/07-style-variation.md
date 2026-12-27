# 07 · 每期差异化：风格包 / 音效 / 内容判断 / 指纹门槛（3.1.0 → 3.4.0）

> 用户要求：**每条视频的动效不要剪出来都一样，音效也要有差异化**。这件事不能靠"换个标题/换个顺序/−1dB"，必须让观众第一眼看到的开场、版式、接管和听到的音效都变。本文件是设计口径与验收规则。

## 一、风格包（`templates/styles.json`，5 套）

| id | 名字 | 适合内容 | 开场 | 接管版式(2/3/4/5条) | fx 密度 | 素材预算/时长 | 音效气质 | 封面 | 配乐 |
|---|---|---|---|---|---|---|---|---|---|
| `tech_pulse` | 科技脉冲 | 工具/效率/AI 快讯 | 大字 | poster/deck/grid/rows | 每 3 节点 | 12% / 2.4s | 硬朗：tick 逐条、impact+ding、success 收尾 | top | Inspired −19 |
| `warm_story` | 故事暖调 | 门店/客户故事、复盘 | 问句（无问句退大字） | terminal/orbit/rows/rows | 每 4 节点 | 10% / 2.6s | 柔和：soft_tick、全曲 tick 0.94、chime 收尾、无收尾大字 | bottom | Brain Dance −20 |
| `sharp_contrast` | 硬核对撞 | 观点/打假/反常识 | 大字 | terminal/deck/grid/rows | 每 2 节点 | 8% / 2.4s | 重：gain×1.08、pitch 1.06、success 收尾 | top | Realizer −20 |
| `clean_minimal` | 极简原声 | 避坑/干货口播 | 卡片（无开场大字） | poster/orbit/rows/rows | 每 4 节点 | 8% / 2.2s | 稀疏：隔行才响、无 whoosh、pitch 0.90、gain×0.85、ding 收尾、无收尾大字、无标注音 | bottom | Rising Tide −21 |
| `bold_poster` | 大字海报 | 金句/观点输出 | 大字 | poster/poster/grid/rows | 每 3 节点 | 12% / 2.8s | 厚：pitch 1.12、chord 0.92、success 收尾 | top | Inspired −18 |

每套包还定义：`recipes`（每个语义 warning / number / question / list / result 的候选配方，planner 在**同一期内也轮换**，不是固定一个）、`takeover.min_gap_s`（两段接管最少间隔秒数，10–18）、`question_mode`（`punch` = 问句做全屏问号大字；`card` = 问句做 `focus-frame` 卡片）、`closing.mode`（`bigtext` 收尾大字 / `none`）。

### 选取规则（`scripts/style.py`）

1. `--style <id>` 手动指定优先（`chosen_by: manual`）。
2. 否则读 `--history <目录>`：目录本身或一层/两层子目录里的工程（看 `preview/style.json` 或 `qa/episode_diff.json`），按修改时间从新到旧。
3. **LRU + 避开上一期**：候选排除「上一期用过的 id」，其余按「多久没用过」降序取第一个；从未用过的按 `styles.json` 顺序。
4. 没有任何历史时，按工程名 sha1 散列取一套（不同工程名天然错开）。
5. 结果（含**完整 pack**）写入 `preview/style.json`；之后模板改了也不影响已开工的工程。`build.json` 的 inputs、`timeline_hash()` 都包含它，改风格必须重建/重做混音。

## 二、动效差异落在哪

- **开场**：`bigtext`（0s 大字定调，取首句 ≤8 字；首句不是 0.8s 内开始就不硬造）／`question`（前两句里的短问句做问号大字）／`card`（0s 直接上 `impact-pop` 卡片，无大字）。
- **配方**：planner 每个语义用 `pick_recipe()` 按顺序轮换候选；如 `tech_pulse` 的 warning = `warning-shake` 与 `impact-pop` 交替；`warm_story` 的 list = `connector-flow` 与 `stagger-list` 交替。
- **接管**：张数→版式映射随风格变（3 条：deck / orbit / poster 三种都有）；最小间隔 10–18s 影响条数；条目仍需逐条念出且有词级时间才自动识别（`detect_board`）。
- **网格/粒子**：`fx_nodes` 由 `fx_stride` 决定（每 2/3/4 个节点亮一次，跳过接管节点）。
- **素材**：预算 8–12%、单张 2.2–2.8s，均来自风格包；`planner` 只用 `review=approved` 且 sha256 对得上的图片，没有宁可 0 张。
- **收尾**：只有 `closing.mode=bigtext` 的风格会从片尾 8 句里挑 ≤10 字短句生成 `closing:true` 的收尾大字（不与接管/素材/其它大字重叠）。

## 三、音效差异落在哪（`build_sfx_plan.py` + `sfx_synth.py`）

1. **拍点**（what & when）由 `build_sfx_plan.py` 按节点类型生成：hero / warn / versus / number / flow / list / focus / stamp / takeover（进入、逐条、footer）/ punch（slam / qpop+wobble）/ broll（入、出）/ emphasis / closing。
2. **音色组合**由风格包 `sfx` 决定：
   - `chip_kind`：逐条/逐行的声音（`tick` 五声音阶递升 / `soft_tick` 更轻 / `pop`），`chip_step`（1=每条都响，2=隔条响，极简风）；
   - `hero`（[whoosh,pop,soft_tick] / [pop] / [whoosh,pop]）、`number`（[impact,ding] / [soft_tick,ding] / [impact]）、`stamp`（[stomp,chime] / [impact,chime] / [stomp]）、`takeover_enter`（[riser,whoosh_big] / [whoosh_big] / [whoosh]）、`takeover_item`、`takeover_footer`（ding / pop / none）、`question`、`broll`、`emphasis`（marker / tick / none）、`closing`（success / chime / ding）；
   - `warn_whoosh`、`focus_whoosh` 开关；`tick_pitch`（0.90–1.12）、`chord_pitch`、`gain_scale`（0.85–1.08）、`min_gap`（0.08–0.20s；逐条 tick 节拍要密，防过密主要靠下面的密度上限）。
3. **预算与遮挡**（所有风格共同）：事件被 punch / broll 窗口覆盖就丢弃（窗口自己的事件保留），日志写进 `preview/sfx.json` 的 `dropped[]` 与 `reason`；任意两条间隔 ≥ `min_gap`（0.08–0.20s）；任意 0.5s ≤3 条、1s ≤6 条；按 kind 优先级贪心保留。
4. **收尾和弦**：只给 `closing:true` 且时间上最后一条大字、且 `end ≥ 片长 − 2.5s`，音色用风格的 `closing`（tech/sharp/bold = `success`，warm = `chime`，clean = `ding`）。没有收尾大字的风格不出收尾和弦。
5. **合成**（`sfx_synth.py`）：纯 stdlib 17 种音色（tick/soft_tick/pop/whoosh/whoosh_big/impact/vs/riser/stomp/chime/ding/success/qpop/wobble/marker/shutter/slam）；按 `tick_pitch/chord_pitch/gain_scale` 变调变响；总线严格等于母版时长；`sfx_bus_report.json` 逐条比对「该条前 0.35s 实测 RMS vs 期望 RMS」（≥期望−2dB，且 >−55dB），`ok` 必须等于 `events`，否则 exit 1。
6. **混音**（`make_audio.py`）：人声 + 音效总线 + 可选配乐（侧链闪避 0.03/5:1/25ms/380ms、淡入 1.5s/淡出 3s、`alimiter`）；门禁：音画时长差 ≤60ms、音效窗口全部有信号、混音与口播响度差 ≤1.5 LU、真峰值 ≤−1 dBFS；报告写 `sha256 / master_sha256 / timeline`，过期即被 `studio.snapshot()` 拒绝。

## 四、内容判断五问（`preview/content_brief.json`）

| 字段 | 写什么 | 不合格 |
|---|---|---|
| `audience` | 具体是谁（身份/规模/城市） | "老板" |
| `pain` | 此刻卡在哪件具体事 | "效率低" |
| `emotion` | 要唤起的感受（焦虑/好奇/共鸣/解气/紧迫） | "有用" |
| `contrast` | 大众以为的 X vs 片子的 Y | 只写 Y |
| `reason_to_watch` | 看完得到什么/怕错过什么（具体收益） | "讲干货" |

- planner 只写模板（五问留空 + `auto_hints.topics`）；`core.validate` 在 build 时给 warning；**`studio render` 的五问硬门**不过直接拒绝。
- `sentences[]` 可选：`{t, text, shot, enumeration, expanded, items}`；选了 `takeover` 的句子必须 `enumeration && expanded` 都为 true（后面真的逐条展开）——planner 的 `detect_board` 已经按这个原则守门。

## 五、10 维指纹与硬门槛（`check_episode_diff.py`）

| 维度 | 怎么算 | 什么改动**不算**差异 |
|---|---|---|
| `opening_form` | 首条 punch（≤0.5s）→ `punch:<type>`；否则 0s 节点 → `card:<配方>` / `takeover:<layout>`；否则 `person` | 换开场文案 |
| `motion_sequence` | 按时间排的配方缩写链（接管记为 `tk:<layout>`） | 改节点编号 |
| `takeover_layouts` | `layout(条数)>…` 或 `none` | 只改 label 文字 |
| `broll_assets` | 图片内容 sha256 前 10 排序 | 同图改名、换顺序 |
| `cover_layout` | `<layout>|t<time>` | 只改封面文案 |
| `bgm` | 配乐文件名 | 同曲 −1dB |
| `rhythm` | 每 10s 节点数 / 每 10s 字幕数 | — |
| `sfx_density` | 音效事件数 / 秒 | 删两条凑数（密度略有变化但 ≤5 维仍 FAIL） |
| `sfx_palette` | kind 计数签名 + `chip/step/pitch/close/emph` | — |
| `footage_ratio` | (接管+素材) 时长 / 片长 % | — |

- **PASS 条件**：≥ `--min-diff`（默认 5）维不同 **且** `style_id` 不等于上期。
- 上期记录没有 `fp`（旧版本）或可比维度 <5 → 输出「基线不足」，**不拦截**（`--prev <目录>` 会直接现算上期指纹；`--prev <记录.json>` 也接受旧格式的 `fp`）。
- 记录：`qa/episode_diff.json`（`bishengyun-episode-diff-v3`：`fp / style_id / features / comparisons`）；追加 `qa/episode_history.json`（最近 10 期）。
- FAIL 的处置顺序：① 上期风格 → 换一套 `--style` 重新 `plan`（新工程）或人工把本期的配方/接管/音效替换成另一风格的组合；② 真换内容：换开场形式、换接管版式、换素材、换配乐、换封面构图或取帧。

## 六、常见坑

- **旧工程接续**：已有 `MOTION_PLAN.json` 的工程不能重跑 `init/plan`（会拒绝），手动放 `preview/style.json` 或用 `style.py --project <p> --style <id> --history <dir>` 生成，再 `build`。没有 `style.json` 时音效按 `tech_pulse` 默认包生成，指纹 `style_id=none`。
- **改了风格忘重做音频**：`timeline_hash()` 含 `preview/style.json`，`make_audio` 会报「请更新音效计划」；`studio audio --replace` 一步重做（旧文件进 `_bak_<ts>/`）。
- **`preview/sfx.json` 过期**：任何节点/接管/素材/大字/风格改动后重跑 `build_sfx_plan.py`；`sfx_synth` 也会核对 `plan.timeline == timeline_hash(p)`。
- **音效被误丢**：看 `preview/sfx.json` 的 `dropped[].reason`：`punch_hidden`（正常遮挡）、`broll_hidden`（素材期间不响卡片）、`min_gap`/`density`（预算裁剪，换风格或减少同刻事件）。
- **收尾没响**：确认有 `closing:true` 的大字、它是时间上最后一条 punch、`end ≥ 片长−2.5s`，且风格 `closing.mode` 不是 `none`。
- **风格轮换看起来没生效**：`--history` 要指到「上一期工程目录」或它上层的期数根目录；只看 `preview/style.json` 与 `qa/episode_diff.json` 两处记录。

## 七、3.4.0：第 6 套风格 + 按内容判断用哪套

| id | 名字 | 主题 | 适合内容（content_fit） | 新配方 / 特点 | 音效气质 | 配乐 |
|---|---|---|---|---|---|---|
| `cream_editorial` | 奶油编辑 | `cream` 浅色纸感 | 观点吐槽 / 测评 / 对比举证（实测、买家秀、卖家秀、截图、割韭菜、到底是…） | `section-head` / `check-chips` / `stamp-slam` / `callout`；右下圆角 PIP 全程；无开场大字、无收尾大字、问句做卡片 | 轻快：pop 逐条、stomp+chime 印章、whoosh 进场、chime 收尾 | Brain Dance −20 |

**AI 每次怎么选**（先内容、后轮换）：

1. 读口播 → `style.py --recommend --project <工程>`（或 `--text "..."`）：6 套各按 `content_fit.keywords` 命中加权、`avoid` 扣分，输出排行与命中词。
2. 取**最高分且不是上一期**的那套；`chosen_by:"content"`，`reason` 写「像哪类内容 + 命中词 + 得分」，`preview/style.json` 的 `recommend[]` 存 6 套排行（人工复核用）。
3. 若最高分恰好是上一期 → 自动取次优并在 `reason` 说明；若全部 0 分（开头还没字幕/口播无信号）→ 回退旧的「与上期差异最大 + 最久未用」，`chosen_by:"auto"`。
4. `--style <id>` 永远优先（`chosen_by:"manual"`）。**相邻两期不得同风格**的硬门不变。

内容→风格速查：AI/工具/效率/数字 → `tech_pulse`；创业经历/客户故事/过程 → `warm_story`；反常识纠错/对撞 → `sharp_contrast`；极简原则/金句 → `clean_minimal`；活动/招生/数字冲击（大课、报名、倒计时）→ `bold_poster`；**观点吐槽/测评/对比举证 → `cream_editorial`**。禁区词：如 cream 的 `加盟/报名/游学`、tech 的 `大课/报名` 会扣分——活动招生片不会误判成奶油风。

奶油风的写法与限制见 `references/09-cream-editorial.md`。
