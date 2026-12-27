# 10 · opus-motion-library 移植（3.5.0）

> 来源：https://github.com/GovinduSasanka/opus-motion-library（v1.2.0，2026-11-19 最后推送，MIT，Copyright (c) 2026 Govindu Sasanka）。
> 许可结论：**MIT，可商用**，保留版权声明即可（见根目录 `NOTICE-opus-motion.md`，其中同时列出它上游的 lemo-opuscar MIT）。
> 移植方式：**只学手法、重写成我们自己的 HTML/CSS/GSAP 配方**，不引入 Remotion 4 / React 19 / three.js / Node 20，不拷源码、字体、素材、TTS/Whisper 链路。
> 代码位置：`scripts/build_official_preview.py`（CSS `.v-doc / .v-keys / .v-strip`、`#broll .br-sheen`、`buildNode` / `animateNode` 的 `doc`/`keys`/`strip` 分支、`variantOf`）；音效见 `scripts/build_sfx_plan.py`。

## 1. 为什么不全量搬

| 维度 | opus-motion-library | 本技能 | 结论 |
|---|---|---|---|
| 规模 | 617 动效 / 97 转场 / 148 风格 / 33 配方，仓库约 96 MB | 单一竖版口播流水线（720×1272，30fps） | 只挑「口播 + 纸感」用得上的 5 个手法 |
| 技术栈 | Remotion 4 + React 19 + TS + three.js + Node 20 + npm 依赖 | Python 标准库 + 单页 HTML/CSS/GSAP + Edge-CDP 逐帧注入 | 不装 npm 依赖；配方以 GSAP 时间轴 + 纯 t 函数复刻 |
| 输出 | 16:9 / 1:1 / 9:16，任意 props | 竖版 720×1272，顶区卡片 + 右下 PIP + 底部字幕 | 只做竖版安全区内的构图，不复刻横版布局 |
| 授权 | 代码 MIT；`THIRD_PARTY_NOTICES` 里上游亦为 MIT | 可商用，须署名 | 加 `NOTICE-opus-motion.md` 并纳入 export |

**明确不移植**：three.js 3D 家族（46 个）、Worlds/weather、Characters/Mascots、Games、Maps、Audio/Music、TTS/Whisper 词对齐与配乐节拍对齐、148 个 `style` 换肤、97 个场景转场、`evidence-board`（多证据拼板）、`callout-labels` 六变体。原因：与竖版口播的时长/安全区/离线渲染约束不匹配，或需要额外依赖。

## 2. 移植清单（5 个手法 → 3 个新配方 + 1 个自动层 + 1 个修正）

| opus 动效 | 我们的配方 / 位置 | 竖版落地 | 用途 |
|---|---|---|---|
| `document-marker-highlight`（含 lemo-opuscar kino-montage 手法） | **`doc-mark`**（variant `doc`） | 斜 -2.2° 纸面证据页：手绘红圈圈住标题 → 红马克笔横扫正文第 1 行（multiply）→ 红块从 1.55× 砸下，黑硬投影，写 2–4 字大字 | 引标准/国标、合同条款、报价单、后台规则、「有据可查」 |
| `key-takeaway-highlight` | **`key-card`**（variant `keys`） | 白纸阅读卡：段落里 `*关键词*` 依次被荧光笔扫过（黄/蜜桃交替）→ 下方「记住这句」框（灯泡弹入）托出结论 | 方法论、观点句、金句收束（一段话 + 一句结论） |
| `paper-strip-title`（含 lemo-opuscar paper-lantern） | **`paper-strip`**（variant `strip`） | 1–2 条奶油纸条从左向右「展开」露出楷体标题（clip-path，字不被拉伸）→ 红色方印章砸在末条右下角 | 章节开场、宣言式标题（≤10 字） |
| `image light-sweep` / `star-glint` | **B-roll 光扫**（`#broll .br-sheen`） | 每张素材 0.20s 起 0.95s 扫过一道 100° 柔光（`sin(πp)` 淡入淡出，纯 t 函数）；奶油风 `soft-light`，深色风 `screen` | 所有风格、所有素材自动生效，无需配置 |
| （测试暴露的旧问题） | **圆角 PIP 底距 146 → 208** | 原 146 在**双行字幕**时字幕条压住 PIP 底部约 13%，`pip_match` 只剩 17%；上移后 PIP 底边 1064，距双行字幕顶 1085 留 21px | `templates/styles.json` cream `pip.bottom` |

新增配方**在所有 6 套风格都能用**：底色用纸/墨/红（`#FBF7EC / #1E1F22 / #E5533A`）；只有主题色随风格切换（`key-card` 的结论框/灯泡/标签：奶油红 `#E5533A`，深色蓝 `#2F7DF4`；奶油下 `tag` 统一改红）。深色风格下 `#fxLayer` 的网格/粒子对这 3 个配方**主动关掉**（`animateNode` 前 FX 循环里按 variant 跳过），避免科技网格压在纸面上。

## 3. 数据契约（`MOTION_PLAN.json` 的节点）

| recipe_id | preview_title | preview_body | preview_unit / 其他 |
|---|---|---|---|
| `paper-strip` | 标题，`|` 分最多 2 条（第 1 条 56/48/42/36px 按字数，第 2 条小 4px），建议 ≤10 字/条 | 印章单字（取第 1 个字符，空则「毕」） | — |
| `doc-mark` | 被红圈圈住的标题（≤14 字，最多 2 行） | 正文行，`|` 分 1–3 行，**第 1 行**被红笔横扫（每行 ≤16 字） | `preview_unit` = 红块大字（2–4 字；空则「依据」） |
| `key-card` | 「记住这句」结论（≤22 字最佳，>30 字自动缩到 26px） | 段落 ≤70 字最佳；用 `*关键词*` 标 2–3 处（>78 字自动缩到 23px） | 无 body 时退化为「只有大字的金句卡」，不显示结论框 |

- 三个配方都**顺序、不可重叠**，`core.validate` 要求 `preview_title` 非空。
- `semantic_tag` 影响标签与 `doc-mark` 页眉：`verify→依据 / result→结论 / number→数字 / warning→提醒 / list→要点 / question→问题`。
- 实测字数：`doc-mark` 标题 8 字 + 2 行正文 14 字 → 纸页高约 400px；`key-card` 41 字段落 = 3 行、结论 9 字 → 纸卡 + 结论框共约 380px，均落在 y≤500 的顶部安全区（PIP 顶 754、字幕顶 1085 均不碰）。

## 4. 时间表（秒，`s` = 节点 start；`exitAt = max(s+0.55, e-0.32)`）

**doc-mark**

| 拍点 | 时刻 | 动作 | 音效（`DEFAULT_SFX.doc` = whoosh, marker, stomp） |
|---|---|---|---|
| 纸页入 | s → s+0.30 | y -150 → 0，rotate 4.5° → -2.2°，power4.out | s +0.00 whoosh |
| 分隔线 | s+0.16 → +0.38 | scaleX 0→1 | — |
| 红圈 | s+0.34 → +0.68 | SVG 椭圆 dashoffset 1→0（`sketchEllipse` 归一化 0–100，`non-scaling-stroke`） | — |
| 马克笔 | s+0.52 → +0.78 | `.dm-hl` scaleX 0→1，rotation -0.8° | s+0.52 marker |
| 红块砸下 | s+0.82 → +1.07 | 1.55×(-5°) → 1.14× → 0.97× → 1.0×(-1.6°)；`wrap` 左右 3px 抖 4 次 | s+0.82 stomp |
| 退场 | exitAt → +0.32 | wrap y -16 淡出 | — |

**key-card**

| 拍点 | 时刻 | 动作 | 音效（`DEFAULT_SFX.keys` = marker, pop, ding；奶油包 = marker, pop, chime） |
|---|---|---|---|
| 纸卡入 | s → s+0.30 | y 26 → 0，scale 0.97 → 1 | s pop |
| 荧光笔 ×N | s+0.34+0.30i → +0.26 | `.kb` scaleX 0→1（rotation -1°） | 同刻 marker（声像左右交替） |
| 结论框 | s+0.46+0.30N → +0.34 | y 56 → 0，rotate 2° → 0，power3.out | 同刻 pop；+0.16 ding/chime |
| 灯泡 | 框后 +0.14 | scale 0.2 → 1，back.out(2.4)；停留 >2.8s 再左右摇 4 次 | — |

**paper-strip**

| 拍点 | 时刻 | 动作 | 音效（`DEFAULT_SFX.strip` = whoosh, pop, stomp） |
|---|---|---|---|
| 第 1 条 | s → s+0.36 | `clip-path inset(0 100% 0 0)` → `inset(0 0 0 0)`，power3.out | s whoosh |
| 第 2 条（若有） | s+0.34 → +0.70 | 同上 | s+0.37 pop |
| 印章 | s+0.34(N-1)+0.46 | scale 1.7×(-18°) → 0.94×(-6°) → 1.0×(-6°)；位置 = 末条右缘内收 58px、下缘内收 34px | 同刻 stomp；+0.16 chime |

**B-roll 光扫**：`sp = (t - start - 0.20) / 0.95`，`opacity = sin(π·sp)`，`translateX(-320 → 1180 px) skewX(-14°)`；换图/隐藏时归零。

## 5. AI 选型规则（什么时候用哪个）

| 内容信号 | 选 | 不要用 |
|---|---|---|
| 开场/章节/宣言，≤10 字，可拆两行 | `paper-strip` | 长句、数字、清单 |
| 引标准/合同/报价/报告/规则，有「依据」感 | `doc-mark`（正文写引用句，红块写 2–4 字定性） | 纯情绪句、无出处的观点 |
| 一段方法论/观点 + 一句要人记住的结论 | `key-card` | 短句清单（用 `check-chips` / `stagger-list`）、纯数字（用 `counter-roll`） |
| 流程/多步骤且会用序号讲出 | takeover `grid` / `terminal` / `deck`（不动） | — |
| 关键数字 | `counter-roll`（不动） | — |
| 短结论、盖章式判定 | `approval-stamp` / `stamp-slam`（不动） | — |

三条新配方**不进** `styles.json` 各语义的自动 `recipes` 池（自动轮换只产出基础卡；特殊配方按 09/10 文档手写），需要 AI 按内容判断时按上表挑，同一节点只放一个配方。

## 6. 踩坑记录（改代码前先看）

1. **GSAP 无法分解 `transform: scaleX(0) rotate(…)`**：计算矩阵退化（a=b=0），GSAP 会写成 `rotate(-90deg) skew(-90deg) scale(1,0)`，之后 tween `scaleX:1` 永远不显示（`doc-mark` 马克笔、`key-card` 荧光笔首版全隐形）。**规则：初始 transform 不要在 CSS 写 `scaleX(0)`**，一律 `tl.set(el,{scaleX:0, rotation:-1}, 0)` + `tl.to(el,{scaleX:1},…)`。
2. **不要用 `left:50% + translateX(-50%)` 做居中再叠加 GSAP 位移**：纸条首版被 GSAP 改写 transform 后整体偏右 150px。**规则：用 flex 列容器居中，子项只做 y/scale/clip 动画**。
3. **PIP 与双行字幕**：`#caption` 底 54、两行 42px 约 133px 高 → 顶在 y≈1085；PIP 底距 146 时底边 1126，被压 41px。改 `bottom:208` 后底边 1064。
4. **`pip_match` 的采样口径**：PIP 在 0.30–1.02s 收缩中、B-roll 段整屏被盖住，这两类帧本来就不该与母版 PIP 比。3.5.0 起 `pip_match(..., skip_ranges=broll窗口, settle_s=1.15)` 跳过；其余帧 27/27 通过（median 14.5、worst 15.8，阈值 18）。
5. **纸面配方在深色风格**：`#fxLayer` 的网格/粒子/光晕会压住纸卡，已在 FX 循环里对 `doc/keys/strip` 跳过；奶油风本就 `display:none`。

## 7. 验证记录（2026-12-25，`D:/BSY-Video/07_临时/opus_test/proj`，18.2s）

- 工程：7 条字幕 / 3 节点（`paper-strip` 0.35–3.05、`doc-mark` 3.45–7.25、`key-card` 8.05–13.25）+ 1 条 B-roll（13.70–17.30）；`cream_editorial`，无 BGM。
- 静帧：2.2s 纸条居中 + 印章贴角；5.6s 红圈圈住「有据可查才算数」、马克笔只盖住第 1 行、红块「依据」落位；9.6s 三处荧光笔（黄/蜜桃/黄）+ 结论框；14.6s B-roll 光扫；切 `tech_pulse` 对照三配方仍成立（结论框/标签转蓝）。
- 音效：15 条事件 15/15 ok，新配方标签齐全（`motion-001:in/line2/seal/seal-tone`、`motion-002:in/mark/slam`、`motion-003:in/mark1-3/box/take`）；修正后 0 dropped。
- 渲染：546/546 帧、785 音包；`pip_alive std≈50 alive=1.0`；`pip_match` 跳过 9 帧（收缩段 + B-roll）后 27/27 = 100%，median MAD 14.5。
- 回归：`check_skill.py --integration` 全项通过（详见交付说明）。

## 7.5 闸门口径：这些配方只适配奶油风（3.5.1 实测）

- **实测（第 2 期，warm_story 深色，2026-12-25）**：首版把 `key-card`×2、`check-chips`、`orbit` 接管排进 87s 成片，`render_parallel` 的 `footage_match`（比对母版 600×450+60+300 的人脸/胸口区，即 **y 300–750**，每帧 24×16 灰度、MAD≤6，仅排除 takeover/broll 窗口）只拿到 **81.2%** 并报「连续画面错位」——`key-card` 纸卡+结论框、`check-chips`（chips y330+108i）都压进了该区。改用顶部安全带配方（warning / hero / counter-roll / focus / stagger-list，≈y≤295）后 **99.64%** 通过。
- **规则**：`doc-mark` / `key-card` / `paper-strip` 以及奶油自带 `section-head` / `check-chips` / `stamp-slam` **只在 `theme:"cream"`（圆角 PIP + `pip_match`）下用**；深色 5 套风格不要用（`core.validate` 会 warning）。深色风格可用的安全配方：`punch`（大字）/ `warning-shake` / `impact-pop` / `counter-roll` / `connector-flow` / `stagger-list` / `focus-frame` / `approval-stamp` / takeover 各版式 / broll。
- **接管版式时基**：`orbit` = `max(s+1.5+0.9i, reveal)`、`terminal` = `s+1.3+0.9i`、`deck` = `s+1.15+0.9i`、`poster` = `s+1.2+0.9i`，只有 `rows`/`grid` 直接用 `reveal`。3 句快节奏（3–4s 内说完）只能用 `rows`/`grid`，否则第 3 条来不及露出。
- **接管标题安全长度**：深色 `tk-title` 62px、`tk-head` 宽 472px 且 `nowrap`（右上 PIP 圆心 610,113 r95）→ 标题 ≤7 个汉字（或「2027 三点建议」这类 4 数字+4 字）；`2027 给同行的三点建议` 会被 PIP 截掉「点建议」。
- **封面主标**：`bottom` 版式下主标末字若带贴底横画（干/王/生），会与橙色下划线粘连看起来像被裁字——换文案（如「千万别再 / 盲目追规模」）而不是改样式。

## 8. 边界与不确定项

- **已验证**：上述 3 配方在 `cream_editorial` 完整渲染通过（pip_match 100%）；深色主题只做静帧对照——2026-12-25 第 2 期实测证明深色整段会被 `footage_match` 拦（见 §7.5），不要用于深色风格。
- **未移植**：`doc-mark` 的粗糙纸纤维/feTurbulence 位移滤镜（逐帧滤镜在我们 Edge-CDP 截图链路上耗时不稳，用规则圆角 + 平纸替代）；`paper-strip` 的竖排书法列（竖版口播标题用横排更易读）；`key-card` 的 `takeawayLabel` 自定义（固定「记住这句」）。
- **未自动**：新配方不参与 `planner` 自动节点（避免无 body 时退化成空卡），需按第 3 节契约手写进 `MOTION_PLAN.json`；若要自动，建议在 planner 里加 cue 规则后再放开。
- **字数上限**（每行 16 字、段落 70 字、结论 22 字）来自本轮静帧试排；超过会自动缩字号但不折行（`white-space:nowrap`），超长请拆行或改用其他配方。
