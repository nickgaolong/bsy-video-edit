# NOTICE — koubou-video-edit（MIT）借鉴声明

本技能 3.6.0 的一部分方法来自下面这个开源项目，按其 MIT 许可保留署名：

- 项目：**koubou-video-edit** — lishanglong90（李尚龙）·「一人公司剪辑秘密」
- 地址：https://github.com/lishanglong90/koubou-video-edit
- 许可：MIT License — Copyright (c) 2026 koubou-video-edit contributors
- 核对版本：`main` @ `b62cc1a659`（2026-12-26T22:08:25Z，仓库 29 个文件，106 star）
- 许可全文：https://github.com/lishanglong90/koubou-video-edit/blob/main/LICENSE

## 我们借了什么（思路/算法，用本技能自己的代码重写；没有直接复制它的源码文件）

| 我们的文件 | 借鉴来源（koubou） | 借的什么 |
|---|---|---|
| `scripts/gaps.py` | `listen.py` `find_gaps` / `describe_gap` + `SKILL.md`「找空档，下刀」 | 「按有没有在说字找空档」而不是按能量；口气词（呃/嗯/啊/哎/哦/唉）不算开口；空档里夹的短促杂声（吸鼻子/清嗓子/咂嘴）前后并起来算总长，并报告夹了多少秒杂声 |
| `scripts/tighten.py` `--protect` | 同上（「1.5 秒以上的除煽情和包袱收到 0.3–0.5s，一秒上下的自然停顿不动」） | 保护时间段不压（包袱/煽情留气口）；新增 `studio init --gap-policy natural`（只压 ≥1.0s 到 0.42s） |
| `scripts/subs_align.py` | `subtitles.py` `_heard_characters` / `_character_times` / `align` / `_read_second` 的可读性检查 | 定稿台词 `lines.txt` 与听写词轴做**字符级 difflib 对齐**（未对上按前后插值 0.13s/0.16s；对不上 60% 的点名）；一行字数 / 每秒字数可读性提醒；相邻字幕连上不闪 |
| `scripts/build_official_preview.py` `hot_words` | `subtitles.py` `_highlight` + `plan.py` `HOT_WORDS` | 字幕热词点黄：`preview/punch.json` 加 `"hot_words": ["低成本","轻资产"]`，一行最多点一处、长词优先 |
| `scripts/make_audio.py` | `voice.py` `EQ` / `master`，`mix.py` `mix` / `room` | 人声母带链（高通 70Hz + 220/380/3000 均衡 + 两级压缩 + 去齿音，参数按本技能口播调过）；整条响度目标（默认 −16 LUFS，线性补增益 + 限幅，限幅留 AAC 过冲余量）；人声比配乐高多少 dB 的分窗报告（中位 <12 dB 硬门） |
| `scripts/avcheck.py` | `check.py` | 交片自检：解码报错、黑场/定格（只记录）、响度真峰值、**成片 vs 母版音轨互相关**算音画偏移（>1 帧即 FAIL） |
| `SKILL.md` 交付纪律 | `SKILL.md`「剪什么，留什么」「交片前」「交片时告诉用户」「用户要改一处」 | 空档要能说出为什么留；因内容删的句子列给用户；听音写的字请用户确认；配乐没听过要说明；改一处只改一处、同类问题全片再查 |
| `references/11-koubou-lessons.md` | 全仓库分析 | 对照分析、移植/不移植理由与边界 |

## 明确没有搬的（以及为什么）

- **Remotion/React/three.js 式网页卡片截图（PAGES/SHOWS/荧光笔划线/头像打码）**：思路已记进 `references/11-koubou-lessons.md` 作为下一版候选（「原件优先」证据卡），但本技能 720×1272 模板 + `footage_match` 人脸比对闸门（y 300–750）下，大卡片会撞闸门（3.5.1 实测），需另设圆角 PIP/奶油主题通道才安全，本轮未做。
- **VSCO 2 CE 采样拼配乐（music.py/score.py）**：需额外 ~187 MB CC0 乐器录音 + scipy，且本技能已有 4 首 CC BY 4.0 曲库；暂不引入。
- **ISNet 人像抠图做封面（cover.py + isnet-general-use.onnx）**：koubou 自己也在 THIRD_PARTY 注明 ISNet 权重许可未明、可能不能商用；本技能封面继续用「干净帧 + 文案」，不引入该模型。
- **DeepFilterNet 降噪 / sherpa-onnx（Paraformer、SenseVoice）/ Silero VAD**：本技能转写走 faster-whisper（本地已装），降噪/压缩在 ffmpeg 内做；不新增 Python 包。
- **横屏 1920×1080 版 + 横封面**：模板 CSS 为 720×1272 写死，横屏要另排一版，未做。
- **景别切换 / 缓慢推近（`Composer._framing`）**：本技能 `footage_match`/`pip_match` 逐帧比对母版人脸区，视频层推近会直接撞闸门；不移植。
- **「时间一律写源视频秒」的 plan 约定**：本技能 MOTION_PLAN 等均已成片秒并用 `timeline_hash` 绑定，体系不同，不改。

## 第三方（koubou 自己也列了的，供参考）

该仓库运行时可选依赖 DeepFilterNet（MIT/Apache-2.0 双许可）、Silero VAD（MIT）、Paraformer（Apache-2.0）、SenseVoiceSmall（FunASR 模型协议 1.1）、VSCO 2 CE（CC0）、ISNet（权重许可未明）、Noto Sans CJK SC（SIL OFL 1.1）、ffmpeg（GPL 部分）。本技能均未打包/未新增依赖。
