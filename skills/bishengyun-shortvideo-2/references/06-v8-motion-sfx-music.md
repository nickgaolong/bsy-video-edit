# 06 · 音效 / 配乐 / 封面 / 剪映（3.1.0）

## 一、音效三步（风格驱动，全部本地、可复现）

```bash
PY="…/python.exe"; SK="<技能目录>"; P="D:/本期"
"$PY" "$SK/scripts/build_sfx_plan.py" --project "$P"          # 1) 拍点 → preview/sfx.json（不合成）
"$PY" "$SK/scripts/sfx_synth.py"      --project "$P"          # 2) 合成 → final/audio/sfx_bus.wav + sfx_bus_report.json
"$PY" "$SK/scripts/make_audio.py"     --project "$P" --sfx-bus final/audio/sfx_bus.wav \
      [--bgm <配乐>] [--bgm-gain-db -19]                      # 3) 混音 → audio_mix.m4a + audio_report.json + sfx_verify.json
# 或一条命令：运行.bat audio --project "$P" [--bgm 文件名] [--no-bgm] [--replace]
```

- **音效计划** `preview/sfx.json`（schema `bishengyun-sfx-plan-v2`）：`style_id`、`sfx_style`、`events[{t,kind,gain,label,pan,idx}]`、`budget`、`dropped[{t,kind,label,reason}]`、`timeline`（输入哈希，过期即拒）。
  - 拍点与音色映射见 `references/07-style-variation.md` §三；预算：最小间隔按风格 0.08–0.20s、0.5s ≤3、1s ≤6；被大字/素材窗口覆盖的事件逐条丢弃（窗口自己的事件保留）。
  - 收尾和弦：仅 `closing:true` 的最后一条大字、`end ≥ 片长−2.5s`；音色 = 风格 `closing`（success/chime/ding）。
- **合成** `sfx_synth.py`：17 种纯 stdlib 音色（无采样、无版权）：`tick / soft_tick / pop / whoosh / whoosh_big / impact / vs / riser / stomp / chime / ding / success / qpop / wobble / marker / shutter / slam`。`tick` 按条目 `idx` 走五声音阶 `[0,3,5,7,10,12,15,17]` 升调，再乘风格 `tick_pitch`；`sfx_bus_report.json`（schema `bishengyun-sfx-bus-v1`）逐条核对前 0.35s 实测 RMS vs 期望 RMS（≥期望−2dB 且 >−55dB），`ok==events` 否则 exit 1；输出严格等于母版时长；同输入两次结果 SHA 一致（确定性）。`--force` 才允许覆盖已有 wav/报告。
- **混音** `make_audio.py`（v3 原逻辑 + 校验）：拒绝覆盖已有 `audio_mix.m4a / audio_report.json / sfx_verify.json`（`studio audio --replace` 会把旧文件移到 `final/audio/_bak_<ts>/`）；配乐 `atrim` 到片长 + 音量 + 淡入 1.5s/淡出 3s + `sidechaincompress threshold=0.03:ratio=5:attack=25:release=380` 压低；`amix normalize=0:duration=first` + `alimiter=limit=0.81:level=0`；门禁：音画时长差 ≤60ms、音效窗口全部有信号（`sfx_verify.json` signal-only）、混音与口播响度差 ≤1.5 LU、TP ≤−1 dBFS；`audio_report.json` 记 `status:PASS / sha256 / master_sha256 / timeline`。
- **配乐库**（`assets/audio/`，Kevin MacLeod，CC BY 4.0，必须署名）：`bgm_inspired`（286s，默认）、`bgm_realizer`（310s）、`bgm_braindance`（215s）、`bgm_risingtide_faster`（241s）。风格包各带建议曲与增益（tech=Inspired −19，warm=Brain Dance −20，sharp=Realizer −20，clean=Rising Tide −21，bold=Inspired −18）。选曲硬门槛：`ffmpeg -i x.mp3 -f null -` 真实解码 ≥ 成片 + 2s（曾遇到 ffprobe 237s 实际只解 103s 的坏文件）。署名格式：`Music: "<Title>" by Kevin MacLeod (incompetech.com), licensed under CC BY 4.0, https://creativecommons.org/licenses/by/4.0/`；换曲同时改 `assets/CREDITS.md`、工程说明与发布文案。
- ⚠️ 别手改 `preview/sfx.json`：改节点/接管/素材/风格/大字后重跑 `studio audio --replace`，否则 `make_audio` 的 timeline 校验会拒。

## 二、封面 `make_cover.py`

```bash
"$PY" "$SK/scripts/make_cover.py" --project "$P" --time 1.2 --kicker "毕昇云 · 经营笔记" \
  --year 2027 --line1 "别急着转行" --line2 "换个干法" --sub "轻门店 · 低成本 · 高效率 · 深客户" --layout bottom
```
- 文案 6 参必填（`--time/--kicker/--year/--line1/--line2/--sub`），缺或空白直接报错；`--layout top|bottom`；`--tag` 默认不渲染；`--out` 默认 `final/cover`，**目录已存在时拒绝**（试稿用 `--out final/cover_try`）。
- 品牌默认从 `templates/brand.json` 读：`badge_num 320+`、`badge_text 家门店`、`speaker 高龙`、`role 毕昇云图文广告品牌创始人`（IP 名称只用「高龙」，旧称不再使用）、`pip`（可被工程根 `brand.json` 覆盖）。`--time` 不得超出母版时长。
- 产出 `cover_1080x1920.png/.jpg`、`cover_1080x1440.jpg`、`cover.html`、`frame.jpg`、`cover.json`（顶层 `layout`、`copy`）。换期换 `--layout` / `--time` / 文案，不沿用上期。

## 三、剪映参考草稿 `build_jianying_draft.py`

- 需 `pyJianYingDraft 0.3.1`（独立 venv 安装：`uv pip install pyjianyingdraft --index-url https://pypi.org/simple`）。默认**不登记**；仅在用户明确要求时，关闭剪映并核实目录后用 `--register-only --jianying-drafts "D:/JianyingPro Drafts" --root-meta "<root_meta_info.json>"`。
- 已有同名草稿**拒绝覆盖**（换 `--name`）；主轨/图片/字幕/参考标题可编辑；网页动效（接管板/大字/标注/粒子）不能等价迁移，交付说明里写清。打不开时的兜底：重新导入剪后 MP4 + SRT + 素材，按 `preview/broll.json` 恢复片段。
- 本机 12.1 的 `draft_content.json` 是密文，明文草稿能否被接受**未实机验证**；`VideoMaterial.duration` 毫秒取整比 ffprobe 少 1ms（用 `min(dur, mat.duration/1e6)`）。

## 四、交付前检查单

1. `运行.bat check`（--integration）全过；`render_report.json` `status=PASS` 且 `issues` 为空。
2. `sfx_bus_report.json` `ok==events`；`audio_report.json` `status=PASS`、`timeline` 最新。
3. `preview/content_brief.json` 五问齐全（`studio render` 已硬拦）。
4. `check_episode_diff.py --prev <上期>` PASS：「≥5/10 维不同 且 风格不同」。
5. `studio export --name <名>` 成功（会再验 approved 快照、成片 sha、帧数、音轨包数、接管 PIP 全覆盖、素材窗口全检查），解压到新目录能 `运行.bat preview/build`。
6. 交付说明写明：是否混配乐（曲名/许可/增益）、是否用识图模型或降级到仅元数据、PIP 取景是自动估算还是手改、剪映草稿是否实机打开过、本期风格 id 与差异维度。
