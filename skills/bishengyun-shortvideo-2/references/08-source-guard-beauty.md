# 08 · 原片把关：只留 IP 本人 + 压停顿 + 人脸美颜（3.2.0）

> 这一篇管「剪之前」和「母版生成」：确保成片里只有高龙（毕昇云图文广告品牌创始人）本人说的话，没有把现场领读 / 拍摄提示剪进去；没有长到出戏的空白停顿；人物有自然的美颜。

## 一、为什么必须把关：原片常是「两条」

实拍口播常见流程：**女编导/拍摄者先领读一句（或给提示），高龙跟着说一遍**；有时同一句拍两三遍（第一遍卡顿、第二遍顺）。两条同时在原片里，文本几乎一样，**只看字幕文本会选错**——第 1 期旧 EDL 25 段里，11 段实际是女声领读（如「你输上店名一搜就有，可一个新客户，哪知道你店叫啥？」「光拍个亮灯的画面，再配一句感谢客户信任，我觉得可惜了」「为你 27 年的店谋个方向」），被当成高龙说的剪进了成片。

判断依据（按可靠性排序）：

1. **基频 f0（最客观）**：高龙男声中位数约 **85–195 Hz**；女编导领读 **195–330 Hz**。用 YIN 式累积均值归一化差分在 16 kHz 单声道上逐帧估计，取每段有声帧的**中位数**。
2. **提示语正则**：`再说一遍 / 再来一遍 / 重说 / 下一句 / 结个尾 / 就上次那个 / 我都没搞懂 / 看镜头 / 开始录 / 停一下 …` → 直接判 `prompt`（不管音高）。
3. **ASR 的 speaker 标签**（若转写给了）：作参考，不作唯一依据（短句聚类不稳，第 1 期有 2 段标签与实测音高冲突）。
4. **文本流利度**：领读版通常更书面/顺；高龙复述版更口语、带「呢/啊？/这个」。仅作人工复核参考。

## 二、`scripts/ip_guard.py`

```bash
PY="C:/Users/Administrator/.workbuddy/binaries/python/versions/3.13.12/python.exe"
SK="C:/Users/Administrator/.workbuddy/skills/bishengyun-shortvideo-2"

# A. 剪前逐条检查 EDL（最常用）：每条 ss–ee 取源片音频算 f0；有 other/prompt 就 exit 1
"$PY" "$SK/scripts/ip_guard.py" --edl <原片夹>/rough-cut-edl.json --base <原片夹> --json <工程>/qa/ip_guard.json

# B. 对整份 ASR 分段做一次体检（找出原片里哪些是领读/提示；--strict 有非 ip 即 exit 1）
"$PY" "$SK/scripts/ip_guard.py" --source 原片1.mp4 --segments asr_segments.json --json ip_report.json
```

- 判定：`ip`（85–195 Hz）/ `other`（195–330 Hz）/ `prompt`（提示语）/ `unknown`（无有效基频或落在 190–200 灰区）。
- 阈值可调：`--ip-f0 LOW HIGH`、`--other-f0 LOW HIGH`（换女 IP 或不同声线时改）。
- **处理规则**：`other`/`prompt` 一律不进成片；先找同句的男声版替换，没有男声版就**删掉**（宁缺毋滥，别为了凑信息量用领读）。第 1 期修正：删掉「你输上店名…」「光拍亮灯画面…」「我跟大家深入聊一聊 2027 AI 获客」「但是来之前你需要思考一个问题」「为你 27 年的店谋个方向」等，全部换成高龙同句版或删除；新增的 21 段经 `ip_guard` 全 `ip`。
- 输出报告 `qa/ip_guard.json` 随工程交付（`summary` + 每条 `f0/verdict/reason`）。

## 三、`scripts/tighten.py`（压长停顿）

```bash
"$PY" "$SK/scripts/tighten.py" --src 剪后.mp4 --out 剪后_紧.mp4 --srt 剪后.srt --srt-out 剪后_紧.srt --report report.json
# 默认 --max-pause 0.38 --keep 0.28 --noise-db -32
```

- `silencedetect noise=-32dB` 找静音；**超过 `--max-pause`（0.38s）的压到 `--keep`（0.28s）**（前后各留一半），帧精确切（`trim=start_frame:end_frame` + `atrim`）后 concat，AAC 192k 重新编码。
- SRT 按 kept 区间重排（`remap_time`）；`--words` 词轴同样重排（`studio init` 里做）。
- 只处理长停顿，短于 0.38s 的自然语气停顿不动；头尾静音也压到 ~0.22–0.28s。
- 实测：第 1 期 v2 剪后 67.18s → 64.22s（8 处，省 2.96s），残留最长 ≤0.38s。

## 四、`scripts/beauty.py`（人脸美颜）

```bash
"$PY" "$SK/scripts/beauty.py" --in 剪后.mp4 --out 剪后_美.mp4 --strength 0.55 --preview before_after.jpg --report beauty.json
```

做法（OpenCV，`D:/BSY-Video-Runtime-3.0/cv` 兜底）：

1. Haar 正脸检测（`haarcascade_frontalface_default.xml`，每 3 帧检测一次、缓存 8–10 帧避免闪）；**只取最大一张脸**（防手/背景误检）。
2. 椭圆遮罩（长轴含下巴/上颈：`fy≈1.02·fh`），`GaussianBlur sigma≈0.05·w` 羽化——**无矩形接缝**。
3. 脸部 ROI：`bilateralFilter(d=9, sigmaColor=55+45s, sigmaSpace=55+45s)` 磨皮，`k=0.62·s` 混合；YCrCb 提亮 `(255−Y)·0.075·s`、暖肤 `Cr +(Cr−128)·0.10s`、`Cb +(Cb−128)·0.04s`。
4. 背景不处理；音频 `-c:a copy`；`--strength 0.55` 默认（0 关，1 最强）；`--preview` 输出 `原图｜美颜` 对比。
5. 速度参考：720×1272 约 0.09 s/帧（1926 帧约 3 分钟，四核 CPU）。

边界：侧脸/低头过多时 `face_ratio` 会低（<0.6 说明没检到脸，等于没美颜）；不做瘦脸/大眼（易失真）；强光过曝时提亮可调低 `--strength 0.4`。

## 五、与 `studio init` 的集成（3.2.0 默认开启）

```bash
运行.bat init --project "D:\本期" --source 剪后.mp4 --srt 剪后.srt --history "D:\期数根目录" --style tech_pulse
# 默认 --max-pause 0.38 --beauty 0.55；要关：--max-pause 0 --beauty 0
```

顺序：`tighten`（重排 SRT/词轴）→ `beauty` → 存 `edit/rough_cut_v3.mp4` + `edit/script-aligned.srt`；`edit/prep.json` 记录 `tighten{before_s,after_s,saved_s,...}`、`beauty{strength,frames,face_frames,face_ratio}`。之后 `MOTION_PLAN`、字幕、时间轴、渲染 `footage_match` 都基于这份已处理的母版（所以美颜/停顿在预览与成片里一致，不需要渲染层再做）。

## 六、第 1 期修正实录（2026-12-25）

| 项 | 修正前 | 修正后 |
|---|---|---|
| EDL 段数 / IP 判定 | 25 段，`ip_guard` 判 11 段 `other`（女声领读） | 21 段全 `ip`（f0 122–189 Hz） |
| 剪后时长 / 帧数 | 84.4s / 2533 帧 | 67.18s / 2015 帧 → tighten 后 64.22s / 1926 帧 |
| 停顿 | 多处 0.6–1.3s | 最长 ≤0.38s（默认 0.28 保留） |
| 美颜 | 无 | `beauty 0.55`，face_ratio 1.0（1926/1926） |
| 成片 | 旧版（含女声 11 段） | `_v2` 工程重出：1926 帧 / 音频门禁 PASS |

## 七、3.2.1 追加：素材链路与导出门禁

- `asset_fetch.py` 的 `_get` 改走 **curl**（本机 Python urllib 直连挂起、走环境代理 TLS 握手超时；curl 直连/代理均 200）。搜索示例：`search --type photo --query "storefront sign installation" --orientation portrait --per-page 4`，下载 `get --type photo --id <id> --out <proj>/assets/web/pexels-<id>.jpg`（同时写 `.meta.json` 与 `assets/CREDITS.md`）。
- **审核门**：`asset_scan.py` 只把 `.meta.json` 里同时满足 `review:"approved"`、`sha256` 等于文件摘要、`license` 非待核实、`credit` 非空 的图放进 `approved`，并带 `approved_tags`；planner 只在 `review=approved && kind=image && credit` 且 `approved_tags` 命中 TOPICS（返工/报价/打印/设计/交付/门店/装订/收款）时才选图。**工程 `assets/` 为空 → 0 张**（不是内容不合适）。
- 人工核准后给 `.meta.json` 补：`review:"approved"`, `sha256`, `approved_tags`（如 `["门店"]`）, `credit:"Pexels · 作者"`；再 `asset_scan.py --dir assets --out assets/index.json`。B-roll 图放 `preview/assets/selected/<sha>.jpg`，`preview/broll.json` 的 `credit` 只写 `Pexels · 作者`（渲染时自动加「素材 ©」前缀），角标显示 `B-ROLL 0x / 0N`。
- `export_project.py` 额外纳入 `edit/prep.json`、`qa/ip_guard.json`；第 1 期 v2 重导包（3.2.1）93 项 / 82.8 MB：含 takeover、3 张 selected 素材、word-timeline、CREDITS、approx_words.py。
