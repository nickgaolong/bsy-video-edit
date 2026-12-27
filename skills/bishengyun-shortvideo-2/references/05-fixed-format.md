# 05 · 从素材到剪后时间轴 + 固定版式要点（3.1.0）

直接使用用户提供的成片母版、匹配 SRT 和词轴最简便。只有原片时用本地转写，或用户已启用的转写工具生成原片词轴和 SRT；不默认把视频发到外部。原始转写和正式工程放在两个独立目录。

## 一、转写与粗剪（`transcribe.py` / `rough.py`，非破坏）

1. 本地转写（需 `faster-whisper` 与本地多语模型）：`python scripts/transcribe.py 原始工程 原片.mp4 --model 模型目录` → `edit/local.srt` + `edit/word-timeline.json`。只解码本地文件（`-protocol_whitelist file,pipe`），术语表只作提示词，不把识别结果改写成品牌承诺。
2. 粗剪计划：`python scripts/rough.py plan 原始工程 原片.mp4 --srt 原始工程/edit/local.srt` → `edit/rough-plan.json`。**核对**每一条停顿/口误候选：保留否定、转折、强调、情绪；重复与语气词默认禁用；按审核结果设 `enabled` 与 `warnings_reviewed`。
3. 应用：`python scripts/rough.py apply 原始工程 --approve`（必须审核过）。按帧合并保留区间，原片不动；产出 `edit/rough-cut.mp4`、`rough-cut-edl.json`、`rough-cut.srt`（有词轴时同步 `rough-cut-words.json`）。把这四份剪后文件交给新工程 `init`，**不混用原片时间戳**。

## 二、固定版式契约（机器可读：`templates/format.v5.json` 5.6）

- **画布** 720×1272、30fps CFR（母版不符由 `studio init` 的 ffmpeg 归一：等比缩放 + 补边 + `fps=30` + `setsar=1`，CRF17 / AAC 192k）。
- **层级 z**：takeover 1 / media 2 / fxLayer 3 / hudWrap 4 / pipRing 20 / broll 25 / cards 30 / punch 31 / flash 34 / caption 35 / emphSvg 36（controls 50 仅预览）。
- **安全区**：顶部卡片带 y=28..278；字幕底 54、宽 668、42px/900、最多 2 行、最高 142px；断行 = 标点均衡 → 安全切点 → 降号（42→24，步长 2），禁止 nowrap 溢出。
- **8 种配方**（`layout_recipes`）：`impact-pop`(hero 问句/结论) / `warning-shake`(warn 警示) / `compare-split`(versus 对比) / `counter-roll`(number 数字) / `connector-flow`(flow 流程因果) / `stagger-list`(list 清单) / `focus-frame`(focus 聚焦提问) / `approval-stamp`(stamp 收尾金句)。另支持引擎内置的 `glass-notification`、`before-after-reveal`、`scan-verify`、`timeline-lock`、`seekable-type`、`split-reveal`、`spotlight-mask`。
- **接管（takeover）**：6 种 layout —— `grid` 2–4 条 / `rows` 2–5 / `deck` 3 / `orbit` 3–5 / `terminal` 2–3 / `poster` 2–3；窗口 ≥3s；`reveal` 必须落在剪后词轴 ±0.08s 内、`start+0.3 ≤ reveal ≤ end−0.65`、相邻 ≥0.4s；`title` 不得与条目同字；条目 label 非空；每段取 `layout(条数)` 由 `preview/style.json` 决定（见 07）。
- **圆框 PIP**：右上圆心 (610,113) 半径 95（`#pipRing` 515,18 190×190）；取景 `pip={cx,cy,r}` 由 `quality.estimate()` 从母版每个接管窗 20%/50%/80% 抽帧做正脸检测取中位数，也可在 `takeover.json` 顶层手动 `"pip"` 覆盖；`64 ≤ r ≤ min(cx,720−cx,cy,1272−cy)`。
- **大字（punch）**：`preview/punch.json` 的 `punch[]` 按时间排序、互不重叠、不压接管、不压素材；`text` 来自原话；收尾大字标 `closing:true`（只在风格允许时生成）。
- **强调（emphasis）**：`{idx,cap,phrase,style,color,start,end}`；`cap` 是 **0 基**字幕索引；`phrase` 必须逐字出现在该字幕，且 interval 必须与该字幕重叠（否则 build 直接报错）。
- **素材（broll）**：`preview/broll.json` `{id,start,end,img,cat,credit,note}`；图片必须在 `preview/` 内、格式 jpg/png/jpeg/webp、`credit` 非空；起点 ≥2.4s（不放开场）；不与任何节点/大字重叠；总占比 >12% 只 WARN 但要说明必要性；单张时长与预算来自风格包（2.2–2.8s / 8%–12%）。
- **时间轴**：`MOTION_PLAN.json` 的 `nodes` 必须按 start 升序、互不重叠、在片长内；`timeline_duration` 与母版帧数/30 差 <0.05s；`fx_nodes` 决定哪些节点亮网格粒子（由风格 `fx_stride` 生成）。

## 三、`core.validate()` 硬门（`build` 时执行，任一不过直接报错）

1. 母版 720×1272 恒定 30fps；时间轴与母版一致；字幕非空、按时间升序不重叠。
2. 节点编号唯一；接管节点必须存在；接管 layout ∈ 6 种且条数在各自范围、窗口 ≥3s、reveal 对齐词轴且不递减过密。
3. 大字不遮接管、互不重叠；素材文件存在 + 署名非空 + 不撞开场/节点/大字；emphasis 逐字命中且落在目标字幕时间窗。
4. `preview/style.json`（若存在）`style_id` 必须在 `templates/styles.json` 里。
5. `preview/content_brief.json` 五问有空缺 → **warning**（`studio render` 会升级为硬拒绝）。
6. 路径逃逸（`local()`）与多层草稿名（`safe_name()`）拒绝。

## 四、确认与版本

- `qa/review.json`（`--reviewed` 时写入）与 `final/<name>_seg/approved.json` 都是**快照**：`build.json` 版本哈希 + 输入哈希（MOTION_PLAN/字幕/词轴/takeover/broll/punch/style/index.html/gsap/brand/素材）+ 母版 SHA + 音轨 SHA。
- 任何改动（字幕、节点、接管、素材、风格、品牌、音频）都会让旧快照失效 → 必须重预览/重渲；正式输出不能复用旧版本名；`render_parallel.py` 会把 `build-id` 传给渲染 worker，页面版本对不上直接报错（防连到旧页面/旧端口）。
- 成片质检（`render_report.json`）：帧数=母版；音轨包数=音源包数；音画时长差 ≤0.06s；`footage_match`（人脸区 24×16 灰度，MAD 阈值默认 6，可 `--match-mad`）≥85% 且排除接管/素材窗口；窗口外 **连续错配 ≥0.3s 即失败**；窗口外 **静止 ≥1.5s 即失败**；全片 `blackdetect d=0.20 pix_th=0.08` 任何黑段失败；接管窗 PIP 三重校验（亮度活动 + 与母版同秒人脸区 20×20 MAD<18 + 正脸命中≥2 + 裁切警告）。低运动讲解需要人工复核。
- 常见坑：`python -m http.server` 不支持 Range → 视频静默停在首帧（必须用 `serve_range.py` 或 `studio.py preview/render` 内置服务）；抽帧别用 `-ss`（用 `select='between(n,S,E)'` + `-fps_mode passthrough`）；`.bat` 必须无 BOM UTF-8 + CRLF；磁盘先看余量；旧无头 Edge 占 9250+ 端口会连错实例（`render_segments.mjs` 自动挑空闲端口，崩后清残留）。
