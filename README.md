# bsy-video-edit · 毕昇云竖版口播剪辑技能

> 毕昇云（bishengyun.com）图文广告连锁自用的短视频剪辑 skill：把一条口播原片做成可发布的竖版成片（720×1272 / 30fps），自带原片把关、停顿压缩、人脸美颜、风格化动效与接管版式、素材、音效配乐、字幕、封面、渲染闸门与工程包交付。

技能本体在 [`skills/bishengyun-shortvideo-2/`](skills/bishengyun-shortvideo-2/)。版本 **3.7.1**（2026-12-31）。

## 它做什么

- **统一入口** `scripts/studio.py`（Windows 上 `运行.bat <动作>`）：`init / plan / build / preview / audio / render / export / gaps / avcheck`。每期一个独立工程目录，所有产物不覆盖同名文件。
- **原片把关** `ip_guard.py`：按基频中位数（男声 85–195 Hz / 女编导领读 195–330 Hz）+ 提示语正则逐段判定，只留 IP 本人出镜口播。
- **停顿与节奏** `tighten.py`：`--gap-policy tight|natural|off`（natural 只压 ≥1.0s 的停顿到 0.42s，保留自然停顿与包袱气口）、`--protect` 保护指定时间段；`gaps.py` 按「有没有在说字」列出 ≥1s 空档及夹层杂声。
- **人脸美颜** `beauty.py`：Haar 正脸 → 椭圆羽化遮罩 → 双边磨皮 + 提亮 + 暖肤。
- **字幕**：`subs_align.py`（定稿 `lines.txt` 与词轴字符级 difflib 对齐 + 可读性提醒）、`punch.json` 的 `hot_words` 字幕热词点黄、4 种手绘标注（highlight / circle / underline / scribble）+ callout 引线。
- **6 套风格包**（`templates/styles.json`）：`tech_pulse` / `warm_story` / `sharp_contrast` / `clean_minimal` / `bold_poster` / `cream_editorial`；`style.py` 按口播内容打分自动推荐，相邻两期不得同风格。
- **动效与接管**（`build_official_preview.py`，单页 HTML + GSAP，逐帧确定性）：punch / warning-shake / impact-pop / counter-roll / connector-flow / stagger-list / focus-frame / approval-stamp / takeover（poster·deck·orbit·terminal·grid·rows）/ doc-mark / key-card / paper-strip / section-head / check-chips / stamp-slam / B-roll 素材位等；右上角圆形 PIP 或奶油风右下圆角 PIP 全程取景。
- **声音**：`sfx_synth.py` + `sfxkit.py` —— sfx-kit（CC0）48 个真采样音效按「什么时候用什么声」语义映射（kind×soft/medium/hard 档位、`sync.at` 落点、人声上让位、按动作变速），缺库回落 17 种纯 stdlib 合成音色；`make_audio.py`（人声母带链 EQ/两级压缩/去齿音 → 侧链闪避配乐 → −16 LUFS 目标 → 人声-配乐差值门禁）。
- **渲染闸门** `render_parallel.py`：4 段并行逐帧截图渲染，校验黑屏 / 冻结 / 画面错位 / PIP 同秒 / `--build-id` 防旧页。
- **交付**：`make_cover.py` 封面、`build_jianying_draft.py` 剪映参考草稿、`check_episode_diff.py` 10 维差异化指纹硬门、`avcheck.py` 成片自检（解码错 / 真峰值 / 音画互相关同步）、`export_project.py` 可重渲工程包。

## 目录

```text
skills/bishengyun-shortvideo-2/
  SKILL.md                 # 给 agent 读的总纲：流程、规则、边界、版本记录
  scripts/                 # studio 入口 + 30 余个独立脚本
  templates/               # styles.json（6 套风格）/ format.v5.json（契约 5.13）/ brand.json / 模板
  references/              # 01–11 详细规则与踩坑
  assets/audio/            # 4 首配乐（Kevin MacLeod，CC BY 4.0）
  assets/sfxkit/           # sfx-kit CC0 音效 48 个（index.json + sounds/ + LICENSE）
  runtime/gsap.min.js      # 动画运行时
  models/                  # MobileNetV2 ONNX + synset（素材本地识别）
  NOTICE-*.md              # 第三方归属声明
```

## 环境

- Python 3.11–3.13（`pip install -r skills/bishengyun-shortvideo-2/requirements.txt`）
- FFmpeg（`ffmpeg` / `ffprobe` 在 PATH）
- Node 22+（渲染 worker `render_segments.mjs`）
- 系统 Edge 或 Chrome（`BSY_BROWSER` 可指定浏览器可执行文件）

在 Windows 11 + Python 3.13 + FFmpeg 上实测；macOS / Linux 未验证（`运行.bat` 仅 Windows，其他系统直接 `python scripts/studio.py ...`）。

## 快速开始

```bash
SK=skills/bishengyun-shortvideo-2
python $SK/scripts/studio.py init    --project D:/本期 --source 剪后.mp4 --srt 剪后.srt --history D:/工程根
python $SK/scripts/studio.py build   --project D:/本期
python $SK/scripts/studio.py audio   --project D:/本期
python $SK/scripts/studio.py preview --project D:/本期
python $SK/scripts/studio.py render  --project D:/本期 --name 第一期 --reviewed
python $SK/scripts/studio.py avcheck --project D:/本期 --name 第一期
python $SK/scripts/studio.py export  --project D:/本期 --name 第一期 --zip 工程包.zip
```

完整规则、每期必须不一样的约束、渲染前检查项，以 [`skills/bishengyun-shortvideo-2/SKILL.md`](skills/bishengyun-shortvideo-2/SKILL.md) 为准。

## 文档索引

| 文件 | 内容 |
|---|---|
| `references/01-motion-atlas.md` | 动效图谱与配方 |
| `references/02-takeover-pip.md` | 接管版式与圆形/圆角 PIP 取景 |
| `references/03-github-port-notes.md` | 开源移植笔记 |
| `references/04-asset-sourcing.md` | 素材搜索 / 本地识别 / 授权门 |
| `references/05-fixed-format.md` | 转写与粗剪固定格式 |
| `references/06-v8-motion-sfx-music.md` | 动效 / 音效 / 配乐 |
| `references/07-style-variation.md` | 差异化、五问、指纹、内容选风格 |
| `references/08-source-guard-beauty.md` | IP 把关 / 压停顿 / 美颜 |
| `references/09-cream-editorial.md` | 奶油编辑风格（配方 / 写法 / 限制） |
| `references/10-opus-motions.md` | opus-motion-library（MIT）手法移植 |
| `references/11-koubou-lessons.md` | koubou-video-edit（MIT）对照分析与 3.6.0 移植清单 |
| `references/12-sfx-kit.md` | sfx-kit（CC0）声音选型 / 落点 / 让位 / 校准 / 加音（3.7.0） |

## 许可与第三方

- 本项目自有代码与文档：MIT，见 [`LICENSE`](LICENSE)。
- 借鉴/引用的第三方都单独写了归属声明：`NOTICE-hyperframes.md`（marker-highlight 笔触，Apache-2.0）、`NOTICE-opus-motion.md`（opus-motion-library，MIT）、`NOTICE-koubou.md`（koubou-video-edit，MIT）、`NOTICE-sfx-kit.md`（SFX Kit by Wyzowl，CC0）。
- 配乐：Kevin MacLeod（incompetech.com），Creative Commons Attribution 4.0；发布时请在简介保留署名。
- `runtime/gsap.min.js`（GreenSock）、`models/mobilenetv2-12.onnx`（ONNX Model Zoo，Apache-2.0）按各自许可使用。
