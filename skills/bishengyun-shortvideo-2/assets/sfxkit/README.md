# assets/sfxkit — SFX Kit（CC0）打包子集

- 上游：https://github.com/wyzowl/sfx-kit · SFX Kit v1.0.0 by Wyzowl · CC0 1.0（见 `LICENSE`，无版权限制，可商用）
- 本目录：**48 / 320** 个 WAV（48 kHz / 24-bit，6.0 MB）+ `index.json`（上游 `sounds.json` 的子集）+ `LICENSE`
- 每个 WAV 的 sha256 与上游 `sounds.json` 一致（2026-12-30 核对）。
- 用来干什么、kind → 音效映射、落点与让位规则：`references/12-sfx-kit.md`；脚本在 `scripts/sfxkit.py`。
- 缺库或 `sfx_synth.py --engine synth` 时，会自动回落到 `sfx_synth.py` 的纯 stdlib 合成音色。
