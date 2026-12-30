# NOTICE — SFX Kit by Wyzowl（CC0 1.0）

本技能 3.7.0 起使用下面这套开源音效库（打包了其中 48 个）：

- 项目：**SFX Kit** — Wyzowl
- 地址：https://github.com/wyzowl/sfx-kit （亦见 https://huggingface.co/datasets/wyzowl/sfx-kit ）
- 版本：v1.0.0（2026-10）
- 许可：**CC0 1.0 Universal（公有领域奉献，无版权，无需署名，可商用、可改）** — 全文见 `assets/sfxkit/LICENSE`
- 上游自述 320 个原创音效（48 kHz / 24-bit WAV，全部由代码合成，无采样/无第三方音库），每个音带 `use_for / avoid_for / sync / level / under_voiceover_db / adapt / tuning` 等选型与混音数据。

## 我们用了什么

- `assets/sfxkit/sounds/<category>/<id>.wav`：48 个 WAV（6.0 MB），sha256 与上游 `sounds.json` 逐个核对一致。
- `assets/sfxkit/index.json`：48 条元数据的子集（来自上游 `sounds.json`）。
- `scripts/sfxkit.py`：把上游 GUIDE.md 的规矩（落点 = 瞬间 − sync.at、强度档、under_voiceover_db 让位、按动作长度变速）落成 kind → 音效的映射表与校准增益；`build_sfx_plan.py` / `sfx_synth.py` 的 kit 引擎。

## 没打包的

另外 272 个音效（money / time / digital / celebration 全部 / logo-stings / keyboard / phone 等）未打包；需要时按 `references/12-sfx-kit.md` 第六节从上游补齐。

## 许可

CC0 不要求署名；如想给上游署名，可写 “SFX Kit by Wyzowl”。本技能自有的选择/映射/校准/引擎代码仍按本仓库根 `LICENSE`（MIT）。
