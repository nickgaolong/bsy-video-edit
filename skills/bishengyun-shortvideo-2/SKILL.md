---
name: bishengyun-shortvideo-2
description: 为毕昇云、高龙（毕昇云图文广告品牌创始人）和图文广告门店制作竖版口播视频（3.7.0）。用于原片把关（只留 IP 本人：按基频+提示语剔除女编导领读/拍摄提示）、压缩长停顿、人脸美颜、粗剪、剪后字幕、图文行业素材筛选与本地识别、分项动效与右上角圆形画中画、每期差异化风格包（6 套：5 套深色动效 + 奶油编辑浅色纸感；按口播内容自动推荐风格、动效/版式/音效/封面/配乐轮换）、音效合成与配乐混音、成片复核和可重渲工程交付。
metadata:
  version: "3.7.0"
---

# 毕昇云专属短视频自动剪辑 3.7

统一入口 `scripts/studio.py`（Windows：`运行.bat <动作>`）。工程/工程包/临时文件统一放 **D:/BSY-Video/**（见 `D:/BSY-Video/README_存放方案.md`；C 盘只留已安装技能）。所有工程使用独立目录，原片、已有成片和手工草稿保留；**任何产物不覆盖同名文件**（换版本名或先移走旧文件）。对话里给出的文件优先。历史工程用于参考时复制到新目录。未经要求不发布，不登记剪映，不上传视频和客户资料。

**3.7.0 sfx-kit（CC0）采样音效库 + 「什么时候用什么音效」**：参考 https://github.com/wyzowl/sfx-kit （Wyzowl，v1.0.0，CC0，320 个原创 48k/24bit WAV，每个带 `use_for/avoid_for/sync.at/level.lufs/under_voiceover_db/adapt.rate/tuning`；详见 `references/12-sfx-kit.md`、`NOTICE-sfx-kit.md`），**打包 48 个**（`assets/sfxkit/`，6.0 MB，sha256 与上游一致）+ 新模块 `scripts/sfxkit.py`；`sfx_synth.py` 新增 **kit 采样引擎**（`--engine auto|kit|synth`，默认 auto：有库且计划带 sid 就播采样，缺库/`--engine synth` 回落旧 stdlib 17 音色，行为不变）。四条 kit 规矩全部照做：
① **落点** `start = 该响的瞬间 − sync.at`（`build_sfx_plan` 给每个事件写 `sid / sync_at / rate / t_play / trim_s / kit_gain / duck_db / in_speech`，计划升 `bishengyun-sfx-plan-v3`；riser 到达点=接管 whoosh 即 `t+0.5`；`t_play<0` 裁音头）。
② **强度档** 每套风格 `sfx.tier`：tech=medium、warm=soft、sharp=hard、clean=soft、bold=hard、cream=soft；`sfxkit.KINDS[kind][tier]` 取同族更轻/更重那个音（如 `whoosh-medium-soft/-medium/-hard`、`cinematic-drum-big` vs `boom-hit-soft`）。
③ **让位** `build_sfx_plan` 读 `edit/script-aligned.srt` 判断事件压不压在人声上 → 压上就按 `under_voiceover_db` 往下让（**封顶 −4 dB**，原始值记 `kit_duck_db`；口播全程说话，全量 −8 大标题会听不见）；`make_audio` 音效窗口校验改用 `t_play`。
④ **贴合时长** `countup` 按计数动作 0.90s 变速（`data-countup-medium` span 1.214 → `rate≈1.35`）。
**语义映射**（kind→音）：tick/soft_tick→`tone-step-1..5`（列表/接管条目按 idx 升调的 C 大调马林巴阶梯）、pop→`pop-*-in`、whoosh→`whoosh-medium-*`、whoosh_big→`whoosh-slow-*`、riser→`riser-1s-*`、impact→`impact-*`、stomp→`impact-heavy-soft/heavy-firm/deep-hard`、slam→`boom-hit-soft / cinematic-drum-big / cinematic-slam-big`、vs→`swish-*`、chime→`tone-ding-*`、ding→`shimmer-short-soft/tone-ding-mid/high`、success→`notification-success-warm/chime/clear`、qpop→`pop-*-bubble/in`、wobble→`move-spring`、marker→`writing-highlighter`、shutter→`mechanical-shutter-*`；**新增两个语义 kind**：`countup`（`data-countup-medium`）+ `number-land`（`data-number-land`）—— 5 套风格的 `number` 配置由 impact/ding 改 `["countup","number-land"]`（clean_minimal 仍 `["impact"]`）。**风格覆盖** `sfx.kit_overrides`：cream `whoosh→foley-paper-slide`、`pop→foley-card-touch`（纸感）；bold_poster `success→celebration-popper`（礼花）。**响度校准**：`OLD_L150[kind]`（旧合成音响度）vs `SID_L150[sid]`（采样实测），`gain=10^((旧+SLOPE−采样)/20)`，`SLOPE=soft −1.5 / medium 0 / hard +1.5 dB`（同 kind 同档替换后与旧音同听感，软风格 slam 不会掉到 −40）。旧工程 `style.json` 无 tier/旧 number → 照旧能跑（tier 默认 medium）。**验证**：4 套风格合成工程全部 `ok==events`；第 2 期工程副本 `studio audio --replace` → `engine=kit`、36/36、min_diff −0.1 dB、混音 −16.5 LUFS / TP −1.6 / 人声-配乐差值中位 17.5；`check_skill --integration` 93 项全过。**未做/边界**：没用人耳验收；只打包 48/320（money/time/digital/sting 未收）；countup rate 1.35 超出 kit 1.2 上限一点。

**3.6.0 koubou-video-edit（MIT）方法论移植**：参考 https://github.com/lishanglong90/koubou-video-edit （李尚龙「一人公司剪辑」开源 skill，2026-12-26，MIT，29 文件；详见 `references/11-koubou-lessons.md`、`NOTICE-koubou.md`），只抽方法、用本技能代码重写，**不引入它的模型/包（DeepFilterNet、Silero VAD、sherpa-onnx、ISNet、VSCO 采样）**。落地 6 件：
① **`scripts/gaps.py` 语义空档**——按「有没有在说字」（词轴，口气词 呃嗯啊哎哦唉 不算开口）找空档，把空档里夹的短促杂声（吸鼻子/清嗓子/咂嘴）合并计时长，报「没说话 X 秒，中间夹着 Y 秒杂声」；`studio init` 自动落 `qa/gaps.json` 并打印「≥1s 空档 N 处」，`studio gaps` 单跑。弥补 `silencedetect` 能量口径被杂声切碎漏报长空档的盲区。
② **停顿策略**——`studio init --gap-policy tight|natural|off`（tight 旧默认 >0.38s→0.28s；**natural** = 只压 ≥1.0s 的到 0.42s，0.38–1.0s 自然停顿与包袱气口保留）＋ `--protect "12.3,45.6-47.0"`（源视频秒，这几处不压，`protected_skipped` 记数）。
③ **`scripts/subs_align.py` 定稿对齐**——人工改错字/人名后的台词写 `edit/lines.txt`（一行一条），按**字符级 difflib** 对齐回 `edit/word-timeline.json` 重排 SRT（对不上的字按前后插值）；<60% 点名去听；可读性硬提示（单行 >15 字、语速 >9 字/秒）。
④ **字幕热词点黄**——`preview/punch.json` 加 `"hot_words": ["低成本","轻资产"]`（一行最多点一处、长词优先；深色 `#FFD35C` / 奶油 `#FFC974`；与 emphasis 重叠时 emphasis 优先；热词没在任何字幕里出现 → build warning）。
⑤ **声音**——`make_audio.py` 默认 `--voice-master soft`（人声母带链：高通 70Hz + 220/380/3k/8.5k 均衡 + 两级压缩 + 去齿音，koubou 参数按口播调轻）＋ `--target-lufs -16`（默认；线性补增益 + 限幅 0.83 留 AAC 过冲余量；`0`=旧行为）＋ **人声-配乐差值分窗报告**（每 2s 说话窗 `voice−bed` dB，中位 <12 dB 硬门；第 2 期实测中位 17.5 / 最低 12.0，混音 −16.3 LUFS / TP −1.6，旧版 −20.7）。**注意：旧工程重做 audio 后响度会从约 −21 提到 −16，属预期。**
⑥ **`scripts/avcheck.py` 成片自检**——解码报错、响度峰值、**音画同步**（成片音轨 vs 母版，2 kHz 互相关，±1 帧=33ms，第 2 期实测全 0.0ms）、黑场/定格只记录；`studio avcheck --project … --name …` 写 `qa/avcheck.json`，FAIL 退出码 1。
未搬（见 11 号文档「没搬的」）：网页截图卡（真截图+虚化+打码+荧光笔+推镜——撞 `footage_match` y300–750，留作 3.7 走奶油/圆角 PIP 通道）、视频层推近/景别切换（同样撞闸门）、采样拼配乐、ISNet 抠图封面（许可未明）、横屏版。

**3.5.1 奶油向配方的适用边界（实测）**：3.5.0 的 `doc-mark` / `key-card` / `paper-strip` 以及奶油风自带的 `section-head` / `check-chips` / `stamp-slam` 只在 **cream_editorial** 下成立（圆角 PIP + `pip_match` 闸门）；**深色风格整段渲染会被 `footage_match` 拦**——它按 600×450+60+300 比人脸/胸口区（y 300–750），这些卡片下沿会盖进去（第 2 期 v1 用 key-card×2 + check-chips 只剩 81.2%、v2 换回顶部安全带配方 99.6%）。`core.validate` 现对深色风格误用这些配方给出 warning；深色风格请用 `punch / warning-shake / impact-pop / counter-roll / connector-flow / stagger-list / focus-frame / approval-stamp / takeover / broll`（≈y≤295）。另修 `check_episode_diff.py` 从目录读上期 `qa/episode_diff.json` 时丢 `fp` 导致永远「基线不足」。

**3.5.0 opus-motion-library 手法移植（MIT）**：参考 https://github.com/GovinduSasanka/opus-motion-library （617 动效/97 转场/148 风格，Remotion+React+three.js；**MIT 可商用**），只学手法、用我们的 HTML/CSS/GSAP 重写，**不引入 npm/React/three.js 依赖**。新增 3 个纸感配方（6 套风格通用，奶油下自动转红/纸配色）：① `doc-mark`（来源 `document-marker-highlight`）—— 斜 -2.2° 纸面证据页：红手绘圈圈标题 → 红马克笔横扫正文第 1 行 → 红块 1.55× 砸下写 2–4 字大字；`preview_title` 标题 / `preview_body` 正文 `|` 分 1–3 行 / `preview_unit` 红块大字；② `key-card`（来源 `key-takeaway-highlight`）—— 白纸阅读卡：`*关键词*` 依次荧光笔扫过（黄/蜜桃交替）→ 下方「记住这句」框灯泡弹出结论（`preview_title` 为结论）；③ `paper-strip`（来源 `paper-strip-title`）—— 1–2 条奶油纸条 clip-path 从左展开（楷体，`|` 分条）→ 红色方印章砸在末条右下角（`preview_body` 首字为印文）。另：B-roll 每张自动加 0.95s 柔光扫过（`#broll .br-sheen`，来源 `light-sweep`/`star-glint`）；**圆角 PIP 底距 146→208**（原 146 被双行字幕压住 13%，`pip_match` 只剩 17%）；`pip_match` 跳过收缩段(<1.15s)与 B-roll 段。新配方不自动进 planner（按 `references/10-opus-motions.md` 手写契约）；`NOTICE-opus-motion.md` 记 MIT 归属。

**3.4.0 第 6 套风格 `cream_editorial`（奶油编辑）+ 按内容选风格**：浅色纸感新风格（纸底 `#F4EEE4` / 墨 `#1E1F22` / 戳红 `#E5533A` / 高亮 `#FFC974` / 勾绿 `#57B54A` / 白卡），**原有 5 套深色风格全部保留**。奶油风的三件事与深色风不同：① 讲者 0.30–1.02s 从全屏白边圆角卡缩进**右下圆角 PIP（w216×h310，底距 146，白边 4px，圆角 26）并全程保持**，所有卡片/章节头/红章都落在纸面上；② 新配方 `section-head`（红色大号 `01` + 黑体标题 + 黄色高亮扫过 + 灰副标，装在纸色卡片里，可跨节点长驻）/ `check-chips`（绿勾白 chip 阶梯弹出）/ `stamp-slam`（红章 1.42×→0.90→1.05→1.0 砸下 + 黑波浪线）；③ emphasis 新增 `callout`（红椭圆 + 折线箭头 + 楷体手写标注，白描边；字幕在底部时用 `dir:"tr"` 让标注朝上）。**按内容选风格**：`style.py` 先按各风格 `content_fit` 关键词给口播打分（`style.py --project <p> --recommend` 或 `--text "..."`），选最高分且不是上一期的那套（`chosen_by:"content"`，`reason` 写命中词与得分，`recommend[]` 存排行）；口播无明显信号时才退回原来的「差异最大 + 最久未用」轮换。渲染闸门在圆角 PIP 模式下自动切换为 `pip_match`（PIP 内画面逐段比母版）+ 全程 `pip_alive`；`compare_pip` 支持圆角取景。详见 `references/09-cream-editorial.md`。

**3.3.0 HyperFrames marker-highlight 接入**：`build_official_preview.py` 的 caption emphasis 新增 4 种手绘笔触（`highlight` 荧光笔粗刷 / `circle` 手绘圈 / `underline` 手绘波浪线 / `scribble` 三过涂鸦，笔触路径来自 HyperFrames `registry/components/marker-highlight`，Apache-2.0，见 `NOTICE-hyperframes.md`）；用 `preserveAspectRatio="none"` 把固定 viewBox 的路径拉伸进词框（笔锋自然粗细），SVG `getTotalLength()` + `strokeDashoffset` 由 `updateEmph(t)` 逐帧确定绘制（不是 GSAP timeline）；未移植原组件的 settle pop 缩放。**笔触参数按字幕可读性调过**：scribble `sw 2.6 / op 0.45`（默认 5/0.65 会盖住字；试过 4.2/0.42、3.4/0.30、2.6/0.45，定稿细线版）、underline `sw 6`、circle `sw 3.2`、highlight `sw 26 / op 0.5`。`punch.json` 的 `emphasis` 项照旧：`{cap, idx, phrase, style, color?, start, dur, end}`，style 传这 4 个之一即走手绘笔触（`box` 保留旧矩形）。

**3.2.1 接管与素材补齐**：① `scripts/approx_words.py` 由 SRT 生成**近似词轴**（按字符宽度比例分配，`synthetic:true`，误差 ~±0.1s，仅供 takeover reveal / 句尾判断）——`studio init` 在没有 `--words` 时自动生成（`--no-approx-words` 关）；② `planner.detect_sequence` 识别**无序号顺序列举**（连续「怎么…的」步骤：进场/拆门头/还原现场/保证营业 → `grid` 接管板，label 取自原话）；③ `asset_fetch.py` 的 HTTP 改走 curl（本机 urllib 直连挂起、代理 TLS 握手超时），可用；④ 素材 B-roll 需走「搜索 → 下载 → 看缩略图核准 `review=approved`+`approved_tags` → `asset_scan` 建索引」流程才有图可插（`assets/` 空 = 0 张，不是内容不合适）。

**3.2.0 原片把关**：每期剪前先跑 `scripts/ip_guard.py`（基频 f0 + 提示语正则）——**原片常是「女编导领读一句 → 高龙跟说一句」两条并存**，领读不是 IP 的话，绝不能进成片；只有 `ip` 段进 EDL（含 `other/prompt` 即 exit 1）。`studio init` 默认再压一次长停顿（`--max-pause 0.38`，>0.38s 的停顿压到 0.28s 并重排 SRT）并做**人脸美颜**（`--beauty 0.55`，Haar 正脸 → 椭圆羽化遮罩 → 双边磨皮 + 提亮 + 暖肤；0=关）。`ip_guard.py` / `tighten.py` / `beauty.py` 可单独用。

**3.1.0 在 3.0.0 之上回填并加强**：每期风格包（动效/版式/音效/封面/配乐一起换）、音效合成器 `sfx_synth.py`（17 种纯 stdlib 音色，按风格变音高与组合）、内容判断五问 `content_brief.json`（render 硬门）、10 维内容指纹 + 风格硬门槛（`check_episode_diff.py` 不过不许交付）、`studio audio` 一条命令出音轨。

## 每期必须不一样（3.1.0 核心规则）

- **风格包（6 套）**：`tech_pulse` 科技脉冲 / `warm_story` 故事暖调 / `sharp_contrast` 硬核对撞 / `clean_minimal` 极简原声 / `bold_poster` 大字海报 / **`cream_editorial` 奶油编辑**（浅色纸感，见 `references/09-cream-editorial.md`）。
- **AI 每次按内容判断用哪套**：开工先读口播，按每套的 `content_fit`（适合词 + 禁区词）判断：观点吐槽/测评/对比举证（实测、买家秀、割韭菜、截图、到底是…）→ `cream_editorial`；AI/工具/效率/数字 → `tech_pulse`；创业经历/客户故事/过程 → `warm_story`；反常识纠错/对撞 → `sharp_contrast`；极简原则/金句 → `clean_minimal`；活动/招生/数字冲击（大课、报名、倒计时）→ `bold_poster`。`studio init/plan` 不传 `--style` 时**先按内容打分推荐**（`chosen_by:"content"`，`reason` 记命中词，`recommend[]` 存 6 套排行），取最高分且不是上一期的；分都为 0 才退回「差异最大 + 最久未用」轮换；`--style <id>` 可强制指定并写 `chosen_by:"manual"`。**相邻两期不得同风格**（硬门）。选定后整包写入 `preview/style.json`，后续 build / 音效 / 混音 / 封面都以它为准（`scripts/style.py --list` / `--recommend`）。
- **动效差异是结构性的**，不是换文案：开场形式（`bigtext` 大字 / `question` 问句 / `card` 卡片）、每个语义的配方轮换（warning / number / question / list / result 各有 1–2 个候选，同一期里也会轮换）、接管版式映射（2/3/4/5 条分别用 poster/deck/orbit/terminal/grid/rows 中的哪个）、接管最小间隔、网格动效密度 `fx_stride`、素材预算与时长（2.2–2.8s，8%–12%）。
- **音效差异是听得见的**：风格决定每个拍点用什么音色（`chip_kind`: tick/soft_tick/pop、`chip_step`、hero/number/stamp/takeover_enter/footer/question/broll/closing 的 kind 组合）、`tick_pitch`（0.90–1.12）、`chord_pitch`、`gain_scale`、`min_gap`；`clean_minimal` 只隔行响、无收尾大字、收尾是 `ding`；`warm_story` 全用软音 + `chime`；`tech_pulse/sharp_contrast` 用 `success` 和弦。
- **硬门槛**：交付前 `check_episode_diff.py --project <本期> --prev <上期目录或记录> [--min-diff 5]` 必须 **PASS**：10 维内容指纹（`opening_form / motion_sequence / takeover_layouts / broll_assets / cover_layout / bgm / rhythm / sfx_density / sfx_palette / footage_ratio`）至少 5 维不同，**且 `style_id` 不得与上期相同**。只改标题、文件名、节点编号、素材顺序、−1 dB 一律不算。上期缺可比指纹记「基线不足」不拦。记录写 `qa/episode_diff.json` + `qa/episode_history.json`（最近 10 期）。
- 详细规则与踩坑：`references/07-style-variation.md`。

## 原片把关（3.2.0 核心规则）

- **只留高龙本人说的（IP）**：`python scripts/ip_guard.py --edl 剪前EDL.json --base 原片目录`（或 `--source 原片.mp4 --segments ASR.json`）。按每段**基频中位数**判定：高龙男声 `85–195 Hz` → `ip`；女编导领读/拍摄者 `195–330 Hz` → `other`；`再说一遍/下一句/结个尾/就上次那个/看镜头…` → `prompt`。EDL 里出现 `other`/`prompt` 即 **exit 1**，必须换成同句的男声版，没有男声版就删掉（宁缺毋滥）。第 1 期复检：25 段里 **11 段是女声**（5 段原片1 + 4 段原片2 + 2 段边界），修正版 21 段全 `ip`。
- **停顿**：`tighten.py`（`studio init` 自动调用）用 silencedetect(-32dB) 找最长段，`> --max-pause 0.38s` 的压到 `--keep 0.28s`，重排 SRT/词轴；`--max-pause 0` 关。
- **美颜**：`beauty.py`（`studio init` 自动调用，默认 `--beauty 0.55`）：只取最大一张正脸 → 椭圆遮罩（含下巴/上颈）高斯羽化 → 双边滤波磨皮 `k=0.62·s` → 肤色提亮 7.5%·s + 暖肤；背景不动，无矩形接缝。`--beauty 0` 关。参数记 `edit/prep.json`。
- 详细见 `references/08-source-guard-beauty.md`。

## 先理解内容

读完整口播，识别目标听众、具体困难、引起反差的事实和能执行的下一步。按句标出真人、数字、对比、分项、现场证据，核对 `CONTENT_LOGIC.json` 的规则初稿（`decisions` 逐句给 choice + reason，带 `style_id`）。保留口气、否定、价格单位、时间、近似词和实际品牌。没有依据不改业务数字或补承诺。封面默认资料在 `templates/brand.json`，项目可单独覆盖。默认 **320+ 家门店**；IP 名称默认 **高龙**、身份 **毕昇云图文广告品牌创始人**（`templates/brand.json` 的 `speaker/role`，项目根 `brand.json` 可覆盖；旧称不再使用）。

- **传播判断五问**（必填）：`preview/content_brief.json` 的 `audience / pain / emotion / contrast / reason_to_watch`。planner 只生成带空值的模板和 `auto_hints`；**五问没填完 `studio render` 直接拒绝**（build 阶段只警告）。模板见 `templates/content_brief.template.json`。
- 只提到「四大类」而没有展开，保留真人。条目齐全且有剪后词轴时才按首字点亮（`planner.detect_board` 只在逐项念出「第一类…第二类…」且词轴有首字时间才做接管；**没有序号词但连续用「怎么进场的 / 门头怎么拆的 / 怎么还原现场的 / 怎么保证营业的」这类步骤列举，`planner.detect_sequence` 也做接管**，需词轴——没有真实词轴时用 `approx_words.py` 的近似词轴）；右上角按母版 20%/50%/80% 抽样正脸自动估算固定圆形取景，可在 `takeover.json` 顶层加 `pip` 手动覆盖。只讲一种、说得太快、屏幕演示或多人错位时保留真人或局部强调。选型见 `references/02-takeover-pip.md`。
- 报价、改稿、返工、交付等优先实拍证据；素材数量可为零。找图、本地视觉识别与 `review=approved` 授权门见 `references/04-asset-sourcing.md`。
- 人物表情和观点落点留给原声。开场短句或问题可直接来自原话（开场大字只在首句起于 0.8s 内时取用）。保留自然停顿，版式及配色参考 `references/01-motion-atlas.md`。旧版本的样例数量、秒数和节点编号不作为配额。

## 执行顺序

Windows 下从本目录运行 `运行.bat`；本机批处理负责选择已有 Python 和本地人脸依赖。其他环境用 Python 3.11–3.13，安装 `requirements.txt`、FFmpeg、Node 22+ 和 Edge 或 Chrome，可用 `BSY_BROWSER` 指定浏览器。命令中的工程路径改成真实绝对路径；独立脚本使用同一个 Python 环境。

1. `运行.bat check` 检查运行时与异常样例（含风格轮换、音效合成、指纹门槛、黑屏拦截、无人物图冒充讲者等集成测试）。遇到路径冲突换版本名。
2. 需要转写或粗剪时先读 `references/05-fixed-format.md`（`transcribe.py` → `rough.py plan/apply`）。已有剪后母版和同轴字幕可以直接初始化；没有词轴时省略 `--words`，自动规划不会猜分项时间。
3. **原片把关**：`ip_guard.py --edl <剪前EDL> --base <原片目录>` 全 `ip` 才许剪；EDL 里的每段只取高龙男声版（同句女声领读一律不要）。再由 EDL 生成剪后母版+同轴字幕。如需自动插入已审图片，在 init 前完成工程 `assets/index.json`（只认 `review=approved` + 摘要一致 + 许可明确）。执行
   ``运行.bat init --project "D:\本期" --source "D:\剪后.mp4" --srt "D:\剪后.srt" [--words "D:\剪后词轴.json"] --history "D:\期数根目录"`（可加 `--style <id>`；默认 `--gap-policy tight --beauty 0.55`；想保留自然停顿用 `--gap-policy natural`，包袱处用 `--protect "秒,秒-秒"`；旧参数 `--max-pause/--keep-pause` 仍可覆盖）。init 先压长停顿（重排 SRT/词轴）→ 人脸美颜 → 再把母版存为 `edit/rough_cut_v3.mp4` → 写 `qa/gaps.json`（≥1s 空档报告，看留的停顿是否都说得清），生成 `preview/style.json`、句子决策、动效计划、`content_brief.json` 模板和可预览页面（`edit/prep.json` 记录压掉多少秒/策略/保护跳数/人脸命中率）。已有 `MOTION_PLAN.json` 的旧工程从下一步开始。
4. 复核并按语义修订 `MOTION_PLAN.json`、`preview/takeover.json`、`broll.json`、`punch.json`；**填完 `preview/content_brief.json` 五问**；运行 `运行.bat build --project "D:\本期"`（`core.validate` 硬校验；warning 逐条处理）。
5. **做音轨（推荐在预览前一次做完）**：`运行.bat audio --project "D:\本期" [--bgm 文件名或路径 | --no-bgm] [--replace]`。它依次运行 `build_sfx_plan.py`（按风格出 `preview/sfx.json`，带预算与 `dropped[]`；3.7.0 起每条带 sfx-kit `sid/t_play/rate/duck_db`）→ `sfx_synth.py`（`engine=kit` 播 `assets/sfxkit` 采样，缺库回落合成；出 `final/audio/sfx_bus.wav` + `sfx_bus_report.json`，逐条电平校验）→ `make_audio.py`（人声母带 + 侧链混音 + −16 LUFS 目标 + 人声-配乐差值门禁 → `audio_mix.m4a` + `audio_report.json` + `sfx_verify.json`）。不给 `--bgm` 时用风格建议曲（`assets/audio/`，CC BY 4.0 换曲必须改 CREDITS/发布文案署名）；`--replace` 把旧音轨移到 `final/audio/_bak_<ts>/`。**改了节点/接管/素材/时间表后必须重做音轨**（快照与时间表哈希会拦旧音轨）。
6. `运行.bat preview --project "D:\本期"`（自动带上混音）。核对开场、全部切换、各条揭示、圆框内发顶与下巴、字幕断行、数字和声音，确认后关闭预览服务。配置修改后重新预览。应在确认当前预览后才使用 `--reviewed`；用户要求先看预览时等其确认。**确认版 = 交付版**：快照含构建版本、输入哈希、母版哈希、音轨哈希与时间表哈希。
7. `运行.bat render --project "D:\本期" --name 第一期 --reviewed`。只渲染已核对的版本；同名输出已存在会拒绝，换版本名。失败查 `final/第一期_seg/render_report.json` 与日志（黑屏/冻结/PIP 同秒校验），纠正后换新名称。检查成片关键帧和接缝，口型及文字仍需目检。
8. `运行.bat avcheck --project "D://本期" --name 第一期`（或 `python scripts/avcheck.py --out final/第一期.mp4 --master edit/rough_cut_v3.mp4`）：解码报错、响度峰值、**音画同步**（±1 帧）过一遍，写 `qa/avcheck.json`。再 `python scripts/check_episode_diff.py --project "D:/本期" --new 第一期 --prev "D:/上期目录" --force`：生成本期指纹记录并校验与上期差异 **PASS 且风格不同**；FAIL 必须换风格（`--style` 重跑 plan/手动换组合）或真的改版式/素材/音效组合。
9. 需要工程包时 `运行.bat export --project "D:\本期" --name 第一期`（拒绝覆盖已有 zip）。在新目录解压验证；只交付实际生成的文件，说明是否有配乐、识别降级、人工取景和剪映打开验证等情况。

## 脚本速查

| 脚本 | 管什么 |
|---|---|
| `scripts/studio.py` | 统一入口：`init / plan / build / preview / audio / render / export / gaps / avcheck`（`--style`、`--history`、`--bgm`、`--no-bgm`、`--replace`、`--reviewed`、`--beauty`、`--gap-policy tight|natural|off`、`--protect`、`--voice-master soft|off`、`--target-lufs`） |
| `scripts/gaps.py` | 语义空档：词轴（去掉口气词）定「没在说字」的区间，统计区间里的夹层杂声；`--min`、`--json`（init 自动写 `qa/gaps.json`） |
| `scripts/subs_align.py` | 定稿 `lines.txt` + 词轴 → 字符级 difflib 对齐 → SRT；<60% 点名、>15 字/行 与 >9 字/秒 提醒 |
| `scripts/avcheck.py` | 成片自检：解码报错 / 真峰值 / 音画偏移（2kHz 互相关，±1 帧 FAIL）/ 黑场定格（只记录） |
| `scripts/ip_guard.py` | **只留 IP**：按基频中位数（男声 85–195 / 领读 195–330）+ 提示语正则逐段判定；`--edl` 模式含 other/prompt 即 exit 1，`--json` 写报告 |
| `scripts/tighten.py` | 压长停顿：silencedetect(-32dB) > `--max-pause` 压到 `--keep`，重排 SRT；写 report（before/after/removed/kept） |
| `scripts/beauty.py` | 人脸美颜：Haar 最大正脸 → 椭圆羽化遮罩 → 双边磨皮 + 提亮 + 暖肤；`--strength`（默认 0.55，0 关）、`--preview` 出原图｜美颜对比 |
| `scripts/planner.py` | 保守自动规划（开场形式/配方轮换/接管版式/素材位/收尾大字，全部按风格包） |
| `scripts/style.py` | 风格包选取与落盘（`--list`、`--recommend [--text/--project]` 按口播内容打分推荐；`chosen_by=content/manual/auto`；避开上一期；`preview/style.json` 固定整包） |
| `scripts/core.py` | 路径/载荷完整性、`validate()` 硬校验、`brief_status()` 五问、`timeline_hash()`、`inputs()` |
| `scripts/build_official_preview.py` | 生成自包含 `preview/index.html` + `build.json`（含 `pip` 取景/模式与版本哈希）；caption emphasis 5 种（marker-highlight：highlight/circle/underline/scribble + callout 引线标注）；奶油主题 `t-cream` 与配方 section-head / check-chips / stamp-slam；圆角右下 PIP 全程模式 |
| `scripts/render_parallel.py` + `render_segments.mjs` | 4 段并行帧注入渲染 + `--build-id` 防旧页 + 黑屏/冻结/错位/PIP 同秒校验 |
| `scripts/quality.py` | 人脸正脸检测取景估计、PIP 同秒比对、黑屏检测 |
| `scripts/build_sfx_plan.py` | 按风格把可见拍点排成 `preview/sfx.json`（预算 0.36s 间隔 / 0.5s≤3 / 1s≤6；遮挡逐事件；`dropped[]`） |
| `scripts/sfxkit.py` | **sfx-kit 采样子库**：48 个 CC0 音效语义映射（kind×档位→sid）、`sync.at` 落点、`under_voiceover_db` 让位（封顶 −4 dB）、`countup` 变速、响度校准（`OLD_L150/SID_L150/SLOPE`）；`resolve/annotate/speech_windows` |
| `scripts/sfx_synth.py` | `--engine auto|kit|synth`：kit=播 `assets/sfxkit` 采样（48k→44.1k 重采样 + rate + 裁头 + 校准增益 + 让位）；synth=旧纯 stdlib 17 音色（+countup/number-land 合成臂）→ `final/audio/sfx_bus.wav` + `sfx_bus_report.json`（engine/rows/逐条电平，ok==events） |
| `scripts/make_audio.py` | 人声母带链（默认 soft：EQ+两级压缩+去齿音）+ 音效总线 + 可选配乐（侧链闪避）→ 线性补增益到 `--target-lufs`（默认 −16）+ 限幅 → `audio_mix.m4a`；门禁：时长/音效窗口/响度峰值/**人声-配乐差值中位 ≥12 dB**；报告含 `balance` 分窗明细 |
| `scripts/asset_fetch.py` / `stock.py` / `asset_scan.py` / `vision.py` | 联网找图（Pexels/Commons）→ 本地 MobileNetV2 分类 + dhash + `review=approved` 授权门 |
| `scripts/transcribe.py` / `rough.py` | 本地 faster-whisper 词级转写 / 非破坏性粗剪（plan → 审核 → apply） |
| `scripts/approx_words.py` | 由 SRT 生成**近似词轴**（字符宽度比例分配，`synthetic:true`，误差 ~±0.1s：只供接管 reveal / 句尾判断，不做卡拉OK）；`studio init` 无 `--words` 时自动生成 |
| `scripts/make_cover.py` | 封面（文案 6 参必填；品牌 `brand.json` 默认 320+ 家门店；拒绝覆盖） |
| `scripts/build_jianying_draft.py` | 剪映参考草稿（默认不登记；只可编辑轨道，动效以网页工程为准） |
| `scripts/check_episode_diff.py` | 10 维指纹 + 风格硬门槛；`--new` 写记录与历史；`--prev/--history` 比对 |
| `scripts/check_skill.py` | 发布自检（`--integration` 真跑黑屏/冒充讲者/风格轮换/音效/指纹/brief 等） |
| `scripts/export_project.py` | 校验成片与许可版本一致后打工程包（含脚本/模型/模板/音频/封面/草稿） |

## 交付与边界

- 只交付实际生成的文件；`project.json` 记录帧数/音轨包数/指纹、接管 PIP 检查、素材、`style_id`。
- `qa/episode_diff.json`、`qa/episode_history.json` 必带；`qa/review.json` 与 `final/<name>_seg/approved.json` 证明确认版=渲染版。
- `qa/ip_guard.json`（EDL 全 ip）、`edit/prep.json`（tighten 省了多少秒 / beauty 人脸命中率）随工程交付。
- 剪映 12.1 明文草稿未实机验证时，交付说明里必须写明；识别模型置信度低/无模型降级、人工改过取景、是否混了配乐都要写明。
- **剪什么、留什么**（koubou 规则）：口气词、即兴发挥、自然的停顿、包袱前后故意空的那一下——**留**；讲错重说的、重复的、说了半句的、看稿找词的——**剪**（同句多遍留最顺那遍）。≥1s 的空档每一处要能说出为什么留（`qa/gaps.json` + 目检）；≥1.5s 的除煽情/包袱外收到 0.3–0.5s。
- **改一处只改一处**：用户点名改某处，只改那一处；同样的毛病把整条再查一遍。改了 `lines.txt`/字幕要重跑 `subs_align.py`→`build`→`preview`/`render`；改了节点/时间表必须重做 `audio`；回复先说原因再说改了什么。
- **交片时告诉用户四件事**：① 现在最长的停顿在哪、多长、为什么留；② 因为内容删了哪几句（让他能要回去）；③ 哪些人名/字是听音写的，请他确认；④ 配乐没用耳朵听过（只核对了音量/音准）。
- 未经要求绝不发布、不上传视频和客户资料、不登记剪映。

详细规则：`references/07-style-variation.md`（差异化/音效/五问/指纹/内容选风格）、`references/08-source-guard-beauty.md`（IP 把关/压停顿/美颜）、`references/09-cream-editorial.md`（奶油编辑：配方/写法/限制）、`references/02-takeover-pip.md`、`04-asset-sourcing.md`、`05-fixed-format.md`、`06-v8-motion-sfx-music.md`；契约机器可读：`templates/format.v5.json`（5.14）、`templates/styles.json`；`references/10-opus-motions.md`（opus 移植：3 个新配方/选型/踩坑）、`references/11-koubou-lessons.md`（koubou 对照/移植/没搬的）、`references/12-sfx-kit.md`（sfx-kit 声音选型/落点/让位/校准/加音）；第三方归属见 `NOTICE-hyperframes.md`、`NOTICE-opus-motion.md`、`NOTICE-koubou.md`、`NOTICE-sfx-kit.md`。

## 版本记录

- **3.7.0**：sfx-kit（CC0）采样音效库 + 语义选型 —— 新增 `scripts/sfxkit.py`、`assets/sfxkit/`（48/320 音 + index.json + LICENSE，sha256 核对）、`NOTICE-sfx-kit.md`、`references/12-sfx-kit.md`；`build_sfx_plan.py` 计划升 v3：读 `style.sfx.tier`/`kit_overrides`、读字幕判 `in_speech`，给每条事件写 `sid/sync_at/rate/t_play/trim_s/kit_gain/duck_db`，新增 `countup`/`number-land` kind（counter-roll 改 `data-countup-medium`→`data-number-land`）；`sfx_synth.py` 新增 kit 引擎（24bit WAV 读入、重采样+rate、裁头、校准增益、让位、`--engine auto|kit|synth`；synth 回落加 countup/number-land 合成臂；verify 支持 start 与 floor）；`make_audio.py` 音效窗口校验改用 `t_play`；`styles.json` 六套加 `tier`（medium/soft/hard/soft/hard/soft）、五套 `number=[countup,number-land]`、cream/bold `kit_overrides`（foley-paper-slide/foley-card-touch、celebration-popper）；`format.v5.json`→5.14；`export_project.py` 3.7.0 + 纳入 assets/sfxkit 与 NOTICE-sfx-kit；`check_skill` 新增 9 条。**验证**：4 套风格合成工程 `ok==events`；第 2 期副本 `studio audio --replace` → engine=kit 36/36、min_diff −0.1 dB、bus peak 0.14、混音 −16.5 LUFS/TP −1.6/差值中位 17.5；`--engine synth` 回落自检通过；`check_skill --integration` 93 项全过。
- **3.6.0**：koubou-video-edit（MIT）方法论移植 —— 新增 `scripts/gaps.py`（词轴语义空档 + 夹层杂声，`qa/gaps.json`，`studio gaps`）、`scripts/subs_align.py`（`lines.txt` 字符级 difflib 对齐 + 可读性提醒）、`scripts/avcheck.py`（解码报错/真峰值/音画互相关 ±1 帧，`studio avcheck`）；`tighten.py` 增 `--protect` 与 `protected_skipped`；`studio init` 增 `--gap-policy tight|natural|off`（natural：只压 ≥1.0s 到 0.42s）并在 init 末尾自动写 `qa/gaps.json`；`studio audio` 增 `--voice-master soft|off`、`--target-lufs`（默认 −16）并转发给 `make_audio.py`；`make_audio.py` 重写为「人声母带链（EQ+两级压缩+去齿音）→ 混音 → 线性补增益+限幅 0.83（留 AAC 过冲）→ 人声-配乐差值分窗门禁（中位 ≥12 dB）」，报告含 `balance`；`build_official_preview.py` 字幕支持 `punch.json` `hot_words` 点黄（`.cap-hot`，奶油 `#FFC974`，未命中 warning）；`format.v5.json`→5.13；`export_project.py` 3.6.0 + 纳入 `NOTICE-koubou.md`；新增 `references/11-koubou-lessons.md`、`NOTICE-koubou.md`、SKILL 交付纪律三条。**验证**：第 2 期工程副本重做 audio → −16.3 LUFS / TP −1.6 / balance 中位 17.5 dB（最低 12.0）PASS、36/36 音效；avcheck 第 2 期成片 4 窗 0.0ms；gaps 第 2 期母版 ≥0.8s 仅 1 处；subs_align 40 行回归对齐率 100%（起止差 ≤0.04s）；热词点黄静帧确认；`check_skill --integration` 82 项全过（新增 11 条）。
- **3.5.1**：奶油向配方适用边界 + 工具修复 —— 第 2 期（warm_story）首渲 v1 用 `key-card`×2 / `check-chips` / `orbit` 接管，`footage_match` 81.2% 失败（卡片下沿进入 600×450+60+300 的人脸/胸口比对区；`orbit` 最小 reveal 时基 `s+1.5+0.9i` 也与 3 句快节奏主张对不上），改用 `warning-shake / impact-pop / counter-roll×3 / focus-frame / stagger-list`+`rows` 接管后 99.64% 通过；`core.validate` 对非 cream 风格使用 `section-head/check-chips/stamp-slam/doc-mark/key-card/paper-strip` 出 warning；`check_episode_diff._load_prev` 合并顶层 `fp`（原先从目录读上期永远基线不足；第 2 期 vs 第 1 期复测 10/10 维不同 PASS）；`export_project.py` version 3.5.1；`format.v5.json`→5.12（`theme_cream.gate_note`）；`references/10-opus-motions.md` 增「闸门口径」节。
- **3.5.0**：opus-motion-library（MIT，GovinduSasanka，v1.2.0）手法移植 —— `build_official_preview.py` 新增 `.v-doc/.v-keys/.v-strip` CSS 与 `buildNode`/`animateNode` 的 `doc`/`keys`/`strip` 分支（`variantOf`：`doc-mark`/`key-card`/`paper-strip`），全部 GSAP 时间轴 + 确定性；**踩坑**：GSAP 无法分解 `CSS scaleX(0) rotate()` 退化矩阵（首版马克笔/荧光笔全隐形）→ 初始 transform 一律 `tl.set(...,{scaleX:0,rotation})`；纸条居中改 flex 列（不用 left:50%+translateX）。`build_sfx_plan.py` 新增 `doc/keys/strip` 事件（whoosh+marker+stomp / marker×N+pop+ding / whoosh+pop+stomp+chime）与 `variant_of` 映射；`styles.json` cream sfx 补三组、`pip.bottom` 146→208；`core.validate` 要求三配方有 `preview_title`；`render_parallel.pip_match` 增 `skip_ranges`/`settle_s=1.15`（收缩段与 B-roll 段不比 PIP）；`export_project.py` version 3.5.0 并纳入 `NOTICE-opus-motion.md`；`format.v5.json`→5.11；新增 `references/10-opus-motions.md`。**验证**：18.2s 奶油测试片（纸条 → 证据页 → 划重点卡 + B-roll）546 帧、785 音包、15 音效 15/15、PIP 匹配 27/27（median MAD 14.5）、`pip_alive` 1.0；深色 `tech_pulse` 静帧对照成立。
- **3.4.0**：第 6 套风格 `cream_editorial`（浅色纸感，源自 2026-12-25 参考片拆解，`D:/BSY-Video/06_参考拆解/2026-12-25_cream-editorial/`）：`theme:"cream"` —— 纸底+点阵+白边圆角视频框；讲者 0.30–1.02s 缩进右下圆角 PIP（216×310，底距 146，圆角 26）并全程保持（`clipPath inset(…round 26)` + `PIP.s/tx/ty`）；新配方 `section-head`（`01`、`*关键词*` 黄高亮、副标；纸色卡；`preview_body` 可写 `01|副标`；可跨节点长驻，`core.validate` 放行其重叠）；`check-chips`（`preview_body` 用 `|` 分条，绿勾白 chip 阶梯 x56+82i/y330+108i，0.10+0.24i 弹入）；`stamp-slam`（红章斜 -8°/1.42×→0.90→1.05→1.0 + 黑波浪线）；emphasis `callout{label,dir,color}`（红椭圆+折线箭头+楷体白描边标注；字幕在上方时朝上）；`hero/counter-roll/focus-frame/stagger-list/approval-stamp/takeover(rows/grid)/punch` 全套奶油配色覆盖；**原有 5 套深色风格不受影响**（只有 `body.t-cream` 生效）。
  **按内容选风格**：`styles.json` 六套各带 `content_fit{label,keywords,avoid}`；`style.py recommend()` 加权打分（长词更重、重复递减、禁区扣分），`choose()` 默认走内容优先（`chosen_by:"content"` + `reason` 命中词 + `recommend[]`），最高分是上一期则取次优；无信号回退旧轮换；`--recommend` 可单独出 6 套排行（参考片口播 → cream_editorial 7.1 居首；第 1 期口播 → warm_story 12.26 居首）。
  **闸门**：`render_parallel.py` 圆角 PIP 模式改跑 `pip_match`（每 15 帧比 PIP 区 vs 母版对应区，MAD≤14、≥90%）+ 全程 `pip_alive` + 接管段 `compare_pip`（支持 `mode:"rounded"`：源 `cx±0.80r / cy±1.15r`，目标 `dest`）；`quality.compare_pip` 圆角分支；`export_project.py` version 3.4.0。`format.v5.json`→5.10；`check_skill.py` 加 3.4.0 用例（6 套包、内容推荐、按内容选且不连用、模板符号、format 契约）。
- **3.0.0**：cortex 重写版骨架（studio 单入口 / planner 保守规划 / core.validate / 真视觉模型 / 人脸 PIP 同秒校验 / 快照审批 / 不覆盖策略 / rough·transcribe·stock）。
- **3.3.0**：`build_official_preview.py` caption emphasis 换成 HyperFrames `marker-highlight` 手绘笔触（Apache-2.0；highlight/circle/underline/scribble 4 种，固定 viewBox + `preserveAspectRatio=none` 非等比拉伸、`getTotalLength()` dash 绘制、`updateEmph(t)` 纯 t 函数）；新增 `NOTICE-hyperframes.md`；`format.v5.json`→5.9；check_skill 加 marker 静态校验。第 1 期 v2 试点加 4 处标注：circle「24 小时营业」@18.50 / highlight「对得上」@42.30 / underline「有据可查」@47.35 / scribble「第一步」@50.30（音效 marker×4 → 40 条 40/40，dropped 3；1926 帧 footage 99.3% PASS）。**调参**：原样 scribble 5/0.65 在字幕条上把字盖住 → 4.2/0.42 仍重 → 3.4/0.30 太淡 → 定稿 2.6/0.45 细线涂鸦；underline 4.5→6、circle 2.8→3.2 更清楚。
- **3.2.1**：① `scripts/approx_words.py` 近似词轴（`synthetic:true`；init 无 `--words` 默认生成，`--no-approx-words` 关）；② `planner.detect_sequence`：无序号顺序列举（连续「怎么…的」步骤，如 进场/拆门头/还原现场/保证营业）→ 自动出 4 条 `grid` 接管板，label 取自原话、reveal 取词轴首字时间（间隔 ≥0.45s）；③ `asset_fetch.py` `_get` 改走 curl（修本机 urllib 挂起/代理 TLS 超时），Pexels 搜图可用；④ `export_project.py` 纳入 `edit/prep.json`、`qa/ip_guard.json`；第 1 期 v2 补齐接管板 + 3 条 B-roll（门店/设计/培训）重出：36 音效 36/36、混音 PASS、1926 帧、footage 99.4%。
- **3.2.0**：原片把关三件套 —— ① `scripts/ip_guard.py`：原片常是「女编导先领读 → 高龙跟说」两条并存，旧流程把女声也剪了进去；现按基频中位数（高龙 85–195 Hz / 领读 195–330 Hz）+ 提示语正则（再说一遍/下一句/结个尾/就上次那个…）逐段判 `ip / other / prompt / unknown`，`--edl` 模式出现非 IP 段 exit 1；第 1 期旧 EDL 复检 25 段中 11 段为 other，修正版 21 段全 ip（剪后 67.1s → 压停顿 64.2s）。② `scripts/tighten.py`：silencedetect(-32dB) 找长停顿并压到 `--keep`（默认 0.38→0.28s），帧精确重剪 + 重排 SRT/词轴；实测 67.18→64.22s（8 处，残留 ≤0.38s）。③ `scripts/beauty.py`：Haar 最大正脸 → 椭圆羽化遮罩（含下巴/上颈）→ 双边磨皮 `0.62·s` + 提亮 7.5%·s + 暖肤，背景不动、无矩形接缝；`studio init` 默认 `--beauty 0.55`、`--max-pause 0.38`（0 可关），参数记 `edit/prep.json`。④ `check_skill --integration` 加 ip_guard/tighten/beauty 用例；文档新增 `references/08-source-guard-beauty.md`，`format.v5.json`→5.7。
- **3.1.3**：`export_project.py` 修复 Windows 下临时目录清理异常（改用 mkdtemp + finally rmtree(ignore_errors)，不再在 zip 写完后抛错导致重复导出/残留 bsy-* 暂存目录）。
- **3.1.2**：planner 修正（中文数字金额只在货币/百分比上生效、「一家饭店」不再误判数字；数字与单位间可有空格；数字卡同片去重；后续问句转卡片而不是丢弃；收尾大字独占片尾（之后的卡片丢弃）；开场钩子放宽到 10 字且 sub 不重复）；render_parallel 的 footage_match 改为 RGB 解码后再算亮度，修复母版 bt709/tv 与成片 yuvj420p/pc 标签不一致时误报 0% 匹配（实测 99.6%）。
- **3.1.1**：IP 名称统一为 **高龙**、身份 **毕昇云图文广告品牌创始人**（`templates/brand.json` 增 `role`、`make_cover.py` 默认值与读取 brand.role、`build_official_preview.py` PIP 标签兜底、SKILL/06 文档口径）。
- **3.1.0**：在 3.0.0 上回填并加强——① 5 套风格包 + `style.py` 自动轮换（避开上期、按观感/音色差异度优选、整包落 `preview/style.json`）；② planner 用风格包决定开场形式/配方轮换/接管版式/网格密度/素材预算，并扩了口播语义识别（问句、中文数字金额、利好/痛点短句、开场钩子词、收尾短句）；③ 回填 `build_sfx_plan.py`（风格音色组合 + 预算 + `dropped[]` + 收尾和弦）并新增 `sfx_synth.py`（17 种纯 stdlib 音色、变调、逐条电平校验）；④ `studio audio` 一条命令出音轨（自动按风格选配乐/增益，`--replace` 备份旧音轨）；⑤ `content_brief.json` 五问：build 警告、render 硬拒；⑥ `check_episode_diff.py` 改为 10 维内容指纹 + 风格硬门槛（≥5 维不同且风格不同，基线不足不拦），记录 `qa/episode_history.json`；⑦ 文档重写（SKILL + 02/04/05/06 扩写 + 新增 07-style-variation.md），`format.v5.json`→5.6；⑧ `check_skill.py --integration` 17 项→41 项（含风格轮换/音效/合成确定性/五问/指纹/黑屏/冒充讲者），3.1.0 全过；⑨ 真实一期（第 2 期母版）实测 init→audio→render→diff→export 见交付说明。
