# 11 · koubou-video-edit 对照分析与 3.6.0 移植清单

> 对象：[lishanglong90/koubou-video-edit](https://github.com/lishanglong90/koubou-video-edit)（李尚龙，MIT，2026-12-26 发布，main@b62cc1a659，29 个文件：1 个 `SKILL.md` + 14 个 Python 脚本 + 2 份参考文档 + 模板）。
> 它的定位：**单人口播 Claude Skill** —— 听写 × 剪 KEEP × 降噪/人声母带 × 双语 ASS 字幕 × 网页截图卡（原件+荧光笔+打码）× 采样拼配乐 × 抠图封面 × 自检。
> 运行环境：Ubuntu 24.04 / Python 3.12–3.14 / ffmpeg(libass+libx264) / 需下载 ~630 MB 模型；**Windows 不支持**（作者原话）。
> 我们只取方法、用本技能自己的代码重写；归属见根目录 `NOTICE-koubou.md`。

## 一、它比我们强的地方（按价值排序）

| # | koubou 的做法 | 我们 3.5.1 的现状 | 差距的性质 |
|---|---|---|---|
| 1 | **按「有没有在说字」找空档**：Silero VAD 10ms + 词表；口气词（呃嗯啊哎哦唉）不算开口；吸鼻子/清嗓子/咂嘴这类无词短响并入前后空档，报「夹着 X 秒杂声」 | `tighten.py` 用 `silencedetect -32dB` 按能量找；杂声会把 2.5s 空档切成几段小停顿 → 漏压也看不见 | 口径缺失 |
| 2 | **空档有取舍**：1.5s+ 收到 0.3–0.5s（除煽情/包袱）；一秒上下自然停顿不动；每秒抽 3–4 帧看有没有小动作再下刀；剪完复量 | tighten 一律 >0.38s 压到 0.28s（机械）；没有保护清单，没有复量报告 | 策略缺失 |
| 3 | **人声母带链**：highpass 78 → EQ(220+1.2/420−2.2/3k+2.6/8.5k+2) → 压缩 −24dB 2.6:1 → deesser → 压缩 −15dB 3:1 → 限幅 0.80 → 人声 −15.2 LUFS，整条 −14 LUFS | make_audio 人声裸轨直接混，只有侧链闪避 + 「|人声−混音|≤1.5LU」相对门禁；成片实测 −20.7 ~ −21.3 LUFS（偏小 5–6 LU） | 响度/清晰度缺口 |
| 4 | **混音报告 room**：每段「人声比配乐高多少 dB」（平时 ~20，<15 就吵） | 无。bgm_gain_db 是手填的 −19/−20，无度量 | 可观测性 |
| 5 | **字幕工程**：改定稿 `lines.txt` → 字符级 difflib 对齐回词轴（对不上按前后插值）→ 提醒「对齐率<60% 去听」；可读性（中/英每秒字数上限 21/9）；大字出现时小字幕让开；`HOT_WORDS` 点黄 | 手改 SRT 时间；无对齐率/可读性检查；无热词；无让位规则 | 工作流缺口 |
| 6 | **成片自检 check**：解码报错、黑场/定格、响度峰值、**音轨互相关算音画偏移**（±1 帧）、抽帧与「该有的画面」比帧偏移 | render_report 有黑屏/冻结/错位/PIP 指纹，但**没有音画同步测量**、没有解码错检 | 自检缺口 |
| 7 | **交付纪律**：交片要告诉用户「最长停顿在哪为什么留 / 因内容删了哪几句 / 哪些字是听音写的 / 配乐没听过」；改一处只改一处、同类问题全片再查 | SKILL 有边界条款，但没有这三条 | 流程缺口 |
| 8 | **网页截图卡（原件优先）**：原帖/官网/报告原页放画面；非重点高斯虚化、`keep` 块保留清晰、头像像素打码、荧光笔从左往右划（划到才变清）、镜头按 `camera` 推近、出处+日期角标；深色页面自动换黄框 | 只有「自画的卡」（doc-mark/key-card/paper-strip 也是卡片）；没有放真实截图的能力 | 能力缺口（大活） |
| 9 | **配乐现拼**：VSCO 2 CE 真乐器采样（CC0）按和弦/风格（sus/sneak/inv/drive/calm/warm）用代码排，无版权问题；人声频段给配乐挖 eq、房间混响 | 4 首 CC BY 4.0 成品曲库（Brain Dance/Inspired/Realizer/Rising Tide）＋ 17 种合成音效 | 路线不同，不必追 |
| 10 | **封面**：ISNet 抠人像 → 纯色底粗黑字三行（末行最大）+ 黑带白字 + 可选截图条；1080×1440 竖 / 1920×1080 横 | make_cover：干净帧 + 渐变压暗 + 标题卡（1080×1920） | 风格不同；抠图有许可风险（见 NOTICE） |
| 11 | **工程纪律**：plan.py 一切时间写源视频秒（改 KEEP 不用挪别的时间）；`stamps.json` 记每步按哪个 KEEP 做的，改了 KEEP 没重跑 cut/align/sound 就拦住；`--second` 第二模型对照听写 | MOTION_PLAN 用成片秒 + `timeline_hash` 绑定音轨 + 快照哈希；已有等价物 | 等价，不搬 |

## 二、3.6.0 移植了什么（可用的新东西）

| 能力 | 怎么用 | 输出/门禁 |
|---|---|---|
| `scripts/gaps.py` 语义空档 | `python scripts/gaps.py --project D:/工程 --min 1.0`（或 `--media 剪后.mp4 [--words 词轴]`） | `qa/gaps.json`：每处空档 起止/时长/`noise_s`（夹层杂声）/`max_burst_s`；`studio init` 自动跑一次并打印「≥1s 空档 N 处」 |
| 停顿策略 `--gap-policy` | `studio init ... --gap-policy natural`（只压 ≥1.0s 到 0.42s，保留 0.38–1.0s 自然停顿与气口）；`tight`（旧默认 0.38→0.28）；`off` | `edit/prep.json` 的 `tighten.policy` |
| 保护时间点 `--protect` | `studio init ... --protect "12.3,45.6-47.0"`（源视频秒；包袱/煽情处不压） | `tighten.protected_skipped` 计数 |
| `scripts/subs_align.py` 定稿对齐 | 把改好的台词写 `edit/lines.txt`（一行一条）→ `python scripts/subs_align.py --lines edit/lines.txt --words edit/word-timeline.json --out edit/script-aligned.srt --total 86.93` | 对齐率；<60% 点名；>15 字/行、>9 字/秒 提醒 |
| 字幕热词点黄 | `preview/punch.json` 加 `"hot_words": ["低成本","轻资产"]` → `build` | 深色风格 `#FFD35C`；奶油 `#FFC974`；与 emphasis 重叠时 emphasis 优先；热词不在任何字幕里 → build warning |
| 人声母带链 | `studio audio` 默认 `--voice-master soft`（关：`--voice-master off`） | EQ+两级压缩+去齿音，混音前处理 |
| 混音响度目标 | `studio audio --target-lufs -16`（默认；`0`=旧行为） | 线性补增益 + 限幅 0.83（留 AAC 过冲），门禁 `|混音−目标|≤1.2 LU`、TP≤−1 dBFS |
| 人声-配乐差值 | 自动 | `audio_report.json.balance`：每 2s 窗口 speaking 时 `voice_rms − bed_rms`，中位/p10/最低；**中位 <12 dB 硬门** |
| `scripts/avcheck.py` 成片自检 | `studio avcheck --project D:/工程 --name 第2期_v2` 或 `python scripts/avcheck.py --out 成片.mp4 --master edit/rough_cut_v3.mp4` | `qa/avcheck.json`：解码报错 / 响度 / 音画偏移（2kHz 互相关，±1 帧）/ 黑场定格（只记录）；FAIL 退出码 1 |

### 实测数字（2026-12-27）

- **gaps**（第 2 期母版 86.93s，tight 后）：≥0.8s 空档仅 1 处（1:00.81 起 0.80s，夹 0.04s 杂声）—— 说明旧 tighten 已把长空档压净；新口径能把「夹杂声的长空档」如实列出来。
- **make_audio 新版**（第 2 期工程副本，warm_story，bgm −20dB）：voice soft → mix **−16.3 LUFS / TP −1.6 dBFS**（旧版 −20.7 / −5.6）；gain +7.70 dB；**人声-配乐差值中位 17.5 dB（p10 14.8，最低 12.0 @14.0s，43 窗）**；音效 36/36 signal 通过。
- **avcheck**（第 2 期成片）：解码报错无；4 个窗口音画偏移全 **+0.0 ms**；黑场 0、定格 0。
- **热词**（第 2 期工程副本 `hot_words=["低成本","轻资产","一分钱","规模"]`）：字幕「往低成本干」低成本点黄成立；与 emphasis 重叠的两句（轻资产被圈、一分钱还没多挣被荧光笔）按设计不重复点黄。
- **subs_align**（第 2 期 40 行回归）：40/40 行、对齐率 100%、起止与原 SRT 最大差 0.04s（起）/0.44s（尾，+0.42 尾巴所致）；19 字的长行被可读性提示点名。
- **protect / natural**（合成 8s 片：静音 1.0–3.2 & 4.6–7.0）：`natural` 8.00→4.27s（2 处）；`protect "2.0"` 跳过第一处只压第二处（protected_skipped=1）。

## 三、没搬的、以及为什么（别硬搬）

1. **网页截图卡**（最有价值但本轮没做）：我们模板 720×1272 + 深色风格 `footage_match` 人脸比对区 y300–750，一张 1000×545 的卡片必撞闸门（3.5.1 实测 key-card 只 81.2%）；真要做，应走 **cream_editorial（圆角 PIP + pip_match）** 或新增一个「证据卡」主题，且截图得用户/agent 自备（原帖截图涉版权与隐私，koubou 也要求让用户拿主意）。**列为 3.7 候选**：`mat/*.png` + 虚化/keep/头像打码/荧光笔/推镜 在 Python 侧预渲染（cv2），HTML 侧只做入场与闪光。
2. **推近/景别切换**：`footage_match`/`pip_match` 逐帧比母版 ≡ 禁止视频层变焦。闸门优先于观感。
3. **采样拼配乐**：187 MB 采样 + scipy + 手写 score.py 每期；我们曲库 4 首够用，且音乐好不好听要人耳判（koubou 自己也说「Claude 听不见」）。
4. **ISNet 抠图封面**：许可未明（可能仅非商用），不碰。
5. **降噪模型（DeepFilterNet）/ VAD（Silero）/ sherpa-onnx 听写**：新增 ~630 MB 模型与 7 个包；本机 pip 装包受限（见记忆）。我们的听写已用 faster-whisper，够用。
6. **横屏 1920×1080 全套**：CSS 写死竖屏，另起炉灶，不做。
7. **一条龙全自动**：koubou 自己也很清楚「剪哪句留哪句要人拿主意」；我们的 planner + 人工修订路线保持。

## 四、3.6.0 使用顺序（增量）

```text
init（新参数：--gap-policy natural --protect "12.3,45.6"）→ 看 qa/gaps.json 的「≥1s 空档 + 夹层杂声」
→ 需要改台词时：edit/lines.txt → subs_align.py → edit/script-aligned.srt
→ punch.json 加 hot_words（可选）→ build → preview
→ audio（默认 soft 母带 + −16 LUFS + 人声-配乐差值门禁）
→ render → avcheck（音画同步）→ check_episode_diff → export
```

## 五、边界与不确定项

- **人声母带链**参数是按 koubou 的值调轻过的（70Hz 高通、压缩 2.2:1 / 2.6:1），**没有用耳朵验收**；听到发闷/发脆就 `--voice-master off` 或改 `MAKE_AUDIO.MASTER_SOFT`。
- **音画同步容差**取 ±1 帧（33ms）；实测第 2 期 0.0ms。若成片里人声与 B-roll 切换处有明显感知错位而 avcheck 通过，以目检为准。
- **gaps 的杂声统计**把「词轴没覆盖到的有声段」都算杂声（ASR 漏听的长句也会被计成杂声）；它只做提示，不做门禁。
- **subs_align 尾加 +0.42s**；与旧 SRT 逐条时间可差 ≤0.44s（end），若下游依赖精确旧时间请先对比。
- **koubou 本人只测过一条真人素材**（README 自述「真人原片只在一个人的一条片子上用过」）；我们抽的是方法不是承诺。
