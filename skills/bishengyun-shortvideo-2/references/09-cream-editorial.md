# 09 · 奶油编辑风 `cream_editorial`（3.4.0）

> 3.5.0 追加三个纸感配方 `doc-mark` / `key-card` / `paper-strip` 与 B-roll 光扫、并修正圆角 PIP 底距 → 见 `10-opus-motions.md`。
>
> 来源：2026-12-25 参考片拆解（`D:/BSY-Video/06_参考拆解/2026-12-25_cream-editorial/拆解与移植建议.md`）。只借"动效语法"，不搬素材/文案。原有 5 套深色风格不受影响；本风格只在 `preview/style.json` 的 pack 带 `theme:"cream"` 时生效（预览 body 加 `t-cream`）。

## 一、它是什么

| 项 | 值 |
|---|---|
| 主题 | 纸底 `#F4EEE4`（径向渐变 + 24px 点阵）、墨 `#1E1F22`、戳红 `#E5533A`、荧光黄 `#FFC974`、勾绿 `#57B54A`、卡白 `#FFF`、副标 `#6B6459` |
| 画面结构 | 0–0.30s 全屏白边圆角视频（纸底露 14px 边）→ 0.30–1.02s 缩成**右下圆角 PIP** 并**全程保持**（w 216 × h 310，底距 **208**，圆角 26，白边 4px 投影；3.4.0 原为 146，3.5.0 上移让出双行字幕带——146 时字幕条压住 PIP 底部约 13%）→ 所有卡片/章节头/红章都落在纸面上 |
| 字幕 | 仍是底部深色字幕条（红下划线），与参考片一致 |
| 隐藏 | 科技层 `#fxLayer` `#hudWrap` `#flash` 全部隐藏；`fx_stride` 设 99（不生成网格节点） |
| 无 | 无开场大字（`opening.mode:"card"`）、无问句大字（`question_mode:"card"`）、无收尾大字（`closing.mode:"none"`） |
| 音效 | `chip_kind:"pop"`、`stamp:["stomp","chime"]`、`takeover_enter:["whoosh"]`、`section:["whoosh","pop"]`、`chips:"pop"`、收尾 `chime`；3.5.0 起 `doc:["whoosh","marker","stomp"]`、`keys:["marker","pop","chime"]`、`strip:["whoosh","pop","stomp"]` |
| 配乐 | `bgm_braindance_kevinmacleod.mp3` −20 dB |

## 二、三个新配方怎么写（`MOTION_PLAN.json` node）

### 1) `section-head` —— 章节头（可跨节点长驻）

```json
{"node_id":"motion-001","start":0.0,"end":7.3,"recipe_id":"section-head","semantic_tag":"section",
 "preview_title":"把*过程*拍下来","preview_body":"01|客户真正想看的，是你干活的过程"}
```

- `preview_title`：标题；`*关键词*` 之间会被黄色高亮条扫过（没有 `*` 就不画高亮）。支持 `<br>`？**不支持**，标题用 `\n` 也不行——一行放不下就缩短文案（一行最多约 9 个汉字，字号 52）。
- `preview_body`：`"01|副标文字"` → 红色大号序号 `01` + 灰色副标；只写 `"01"` 或只写副标也可以；都不写时按 `node_id` 数字取 `0N`。
- 外观：纸色圆角卡（`rgba(248,243,234,.96)` + 软阴影），左边 `Arial Black 118px` 红字，右边标题 + 副标。
- **可以跨节点**：`core.validate()` 允许 `section-head` 与后面的卡片/接管时间重叠（其余节点仍须顺序不重叠）；它作为背景层先排在 `nodes` 前部，后面的卡片会画在它上面。
- 时序：序号 0.02s 弹入（back.out 2.2）→ 标题 0.10s 上移淡入 → 高亮 0.36–0.64s scaleX 扫过（skewX -10°）→ 副标 0.40s 淡入；退出上移 18px 淡出。

### 2) `check-chips` —— 绿勾白 chip 阶梯

```json
{"node_id":"motion-002","start":1.05,"end":4.45,"recipe_id":"check-chips","semantic_tag":"list",
 "preview_title":"","preview_body":"进场|拆门头|还原现场|保证营业"}
```

- `preview_body` 用 `|`（或 `｜`）分条；`preview_title` 可留空或写一行小标（灰字居中，位于 chip 上方）。
- 位置：x = 56 + 82·i，y = 330 + 108·i（最多 5 条：第 5 条底 330+4×108+78=840，仍在 PIP 上方）；>4 条时字号自动降到 36。
- 时序：第 i 条在 `s + 0.10 + 0.24·i` 弹入（scale .74→1，back.out 2.4，交替旋转 ±1.4°），对勾晚 0.10s 弹出；音效 `pop` 同一时刻。
- 注意与 PIP 的关系：第 4 条（i=3）y≈654–732；PIP 顶 y≈816，不冲突。

### 3) `stamp-slam` —— 红章砸下

```json
{"node_id":"motion-003","start":4.75,"end":6.95,"recipe_id":"stamp-slam","semantic_tag":"warning",
 "preview_title":"西站第一家","preview_body":"任意备注（不显示）"}
```

- `preview_title`：章上文字，**≤6 个汉字**（字号 = min(100, 400/字数)），例：白折腾 / 西站第一家 / 早了 1.2 秒 / 别再乱花钱。
- 外观：红色圆角块 r18、`-8°` 斜放、重阴影，底边压黑色波浪线（SVG dash 画出），位置 `left 130 / top 610 / 460×180`。
- 时序：`s+0.04` 从 1.42× / −19° / y−58 砸到 0.90 / −8.4° → `s+0.18` 过冲 1.05 → `s+0.28` 落定 1.0 / −8°；波浪线 `s+0.26–0.60` 画出；停留 >1.5s 时轻微呼吸摆动；音效 `stomp`（s+0.10）+ `chime`（s+0.46）。
- 时间点应落在口播关键词上（参考片：口播"割韭菜" 4.4–4.95s，章 4.62 砸下）。

## 三、`callout` 标注（`preview/punch.json` → `emphasis`）

```json
{"cap":1,"idx":11,"phrase":"店名","style":"callout","label":"先把店名删掉","dir":"tr","start":1.30,"dur":0.95,"end":2.85}
```

- `cap` 字幕序号（0 起）、`idx` 标注唯一号、`phrase` 必须**逐字**在字幕里（`core.validate` 校验）、`label` 手写标注（楷体，≤6 字最好）、`dir` 方向：`tr/tl`（标注在字幕上方，**字幕在底部时用这个**）/`br/bl`（下方，适合标注屏幕中上部的词）。
- 默认色 `#E5533A`（奶油），其他主题 `#FFB347`；可用 `color` 覆盖。右/左越界自动翻转左右。
- 时序（dur 内按 0.9s 子时间轴缩放）：椭圆 0–0.46s 画出 → 引线 0.40–0.64 → 箭头 0.56–0.70 → 标注 0.62–0.88 弹入（-4°，白描边保证在视频上也读得清）。
- 其他 emphasis 样式（highlight/circle/underline/scribble）在奶油主题同样可用；参考片里的"红圈 + 手写箭头 + 批注"就是 callout。

## 四、奶油主题下其它配方的配色（自动生效，不需要改配置）

`impact-pop` → 白卡（红色小标）；`counter-roll` → 红数字 + 白描述条；`focus-frame` → 白面板 + 红取景角 + 米黄小标签；`stagger-list` → 白行 + 红左边；`approval-stamp` → 红印章；`takeover` 的 `rows/grid` → 纸底 + 白卡 + 红色两位序号 + 白底脚注条（左侧红条）；`punch` → 墨色字（奶油风格默认不产生 punch）。

## 五、闸门（圆角 PIP 模式）

- 奶油风格全程右下角 PIP ⇒ 人脸区 `footage_match` 不再适用。`render_parallel.py` 检测 `build.json` 的 `pip.mode=="rounded"` 后：
  - `pip_match`：每 15 帧把成片 PIP 矩形（dest 内缩 10px）与母版取景区（`cx±0.80r`、`cy±1.15r` 内缩 10px）缩到 36×52 灰度比 MAD，≤18 记匹配，要求 ≥90%（实测 18s 测试片 94.4%，median MAD 10.85；同内容缩放+编码噪声约 10，错帧会 >25）；
  - `pip_alive`（全程 `__full__` 窗口）：PIP 区不能冻结/黑屏（std≥5、alive≥0.55）；
  - 接管窗口照旧 `pip_alive` + `compare_pip`（新增圆角分支：源区 `cx±0.80r / cy±1.15r`，目标 = `dest` 矩形；MAD<18、正脸命中≥2、无裁切）；
  - 黑屏检测照旧；报告 `footage_match` 记 `{mode:"rounded-pip", skipped:true, match_rate, frames}` 以兼容导出校验，另写 `pip_match` / `pip_alive_full` / `takeover_pip`。
- 深色 5 套风格仍走原来的 `footage_match`（人脸区 24×16 灰度 MAD≤6，窗口排除），逻辑未变。

## 六、完整最小示例（18 秒测试工程已验证）

`D:/BSY-Video/07_临时/cream_test/proj`：init `--style cream_editorial --beauty 0 --max-pause 0` → 手工写：`section-head`(0–7.3) + `check-chips`(1.05–4.45，进场|拆门头|还原现场|保证营业) + `stamp-slam`(4.75–6.95，「西站第一家」) + `grid` 接管(7.9–13.45，4 条 reveal 8.28/9.98/10.88/12.02) + `focus-frame`(13.62–15.36) + `counter-roll`(15.52–17.35，2015 年) + 3 处 emphasis（`callout` 店名@1.30 dir tr、`circle` 怎么问 AI@12.15、`highlight` 济南西站@15.62）→ `build`（warnings []）→ `audio --no-bgm`（16 条 16/16）→ `render --reviewed`（546 帧）。

## 七、限制与坑

- **全程 PIP 会牺牲人脸画面尺寸**：PIP 只有 216×310，讲者表情细节弱；适合"观点/证据"型内容，不适合"看人讲"的情感片或需要展示表情的选题。
- **没有 `broll` 叠层验证**：参考片的"证据卡"（搜索页/买家秀）目前用 `section-head`+`check-chips`+`stamp-slam`+B-roll 近似；`shots.json` 证据卡层尚未实现（见拆解文档 §三）。
- 标题/副标/章文字数有上限（超长会溢出卡片）；section-head 不支持换行。
- 不能把 `preview/style.json` 的 `theme` 改回 `night` 后再期待奶油配方好看——反过来说，深色包里也可以手动用 `section-head`/`check-chips`/`stamp-slam`（有深色兜底配色），但 `callout` 与圆角 PIP 只在奶油主题下发红。
- 参考片里的"波形时间轴双游标"没有移植（内容专用，不是通用动效）。
- 涂鸦/印章类动效自带音效拍点（`stomp`/`chime`/`pop`），预算裁剪可能丢掉同一 0.5s 内的第二条，看 `preview/sfx.json` 的 `dropped[]`。
