# 分项讲解与圆形画中画

自动规划只在字幕有明确总数、连续的“第一、第二……”及匹配的剪后词轴时生成。开场说“四大类，今天只说一种”保留真人。其他明确的成本拆解、并列清单和时间线可由助手结合原文补入。分项间距少于 0.8 秒时优先简化，避免把图板硬塞进片尾。

先在 MOTION_PLAN.json 建立节点。用 templates/takeover.template.json 的结构填写 preview/takeover.json，键为真实 node_id。每条 reveal 使用剪后词轴对应词的 startMs / 1000，时间递增，最后一项到结束至少留 0.65 秒，整段至少 3 秒。标题不得重复标签。模板中 0 是占位值。

| 布局 | 适用内容 |
|---|---|
| grid | 2–4 项并列，四类客户、四种成本 |
| rows | 2–5 行，长短不一或要顺序阅读 |
| deck | 3 张叠牌，依次讲解，非同时对照 |
| orbit | 3–5 个短标签，围绕一个中心概念 |
| terminal | 2–3 行操作或执行步骤 |
| poster | 2–3 个短词，时间对照或结果 |

720×1272 竖屏右上圆心 (610,113)，半径 95。默认从每个接管段的 20%、50%、80% 检测正脸并估算全片共用的固定取景。可在 takeover.json 顶层加入 "pip": {"cx":360,"cy":530,"r":340} 手动覆盖。多人、远景、转身、遮挡与快速位移应优先放弃画中画。渲染后核对每段 5 个稳定期样本与同秒母版，辅以运动和亮度检查。自动检测可能漏掉侧脸，发顶、手势及字幕需目检。

## 3.1.0 追加

- 接管版式不再固定一套映射：由 `templates/styles.json` 每套风格的 `takeover.layouts` 决定（2/3/4/5 条 → poster/deck/orbit/terminal/grid/rows 的不同组合），`takeover.min_gap_s` 决定同片最多几段；`planner.detect_board(caps,i,words,layouts=...)` 已接入。
- `core.validate()` 会校验：layout 条数/窗口 ≥3s/reveal 对齐词轴 ±0.08s 且不递进过密（相邻 ≥0.4s、末项距结束 ≥0.65s）/title 不与 label 同字；`pip` 自动估算失败会报「正脸不足，需单独设定取景或保留真人」。

## 3.2.1 追加：无序号顺序列举也能做接管（detect_sequence）

- 旧规则 `detect_board` 只认「第几类/几大步骤」等**序号词**；口播若用「怎么…的」把步骤一条条说出来（例：你把你晚上怎么进场的 / 门头怎么拆的啊？/ 怎么还原现场的 / 第二天怎么保证人家可以营业的 / 这些过程，你把它给拍下来），旧版完全识别不到。
- 新增 `planner.detect_sequence(caps, i, words, layouts)`：连续 ≥3 句（≤5 句）每句含「怎么/如何…的」→ 抽取步骤短语为 label（单字动词自动接前面的名词：门头+拆→拆门头；去掉 人家/可以 等虚词）；reveal 取该动词首字在词轴上的时间；相邻 reveal 间隔 ≥0.45s（快语速也够）；后面紧跟的收尾句（如「这些过程你把它给拍下来」）并入窗口，title 取收尾句去口头语后的 ≤8 字（例：过程拍下来；可手改）。layout 按条数查风格包（4 条→grid）。`studio plan` 已自动接入，与 detect_board 二选一先命中先得。
- **依赖词轴**：没有 faster-whisper 词轴时用 `scripts/approx_words.py`（按字幕字符宽度比例分配，`synthetic:true`，误差 ~±0.1s，仅供 reveal/句尾判断，不做卡拉OK）。`studio init` 在无 `--words` 时自动生成 `edit/word-timeline.json`（`--no-approx-words` 可关）。
- 第 1 期实测：`detect_sequence` 命中 caps[15] → items 进场(22.10) / 拆门头(23.11) / 还原现场(23.72) / 保证营业(25.08)，窗口 20.77–28.38（7.61s），`grid` 4 条，PIP 右上角 std 51.98 alive 1.0 OK。
