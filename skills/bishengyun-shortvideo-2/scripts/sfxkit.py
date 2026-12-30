"""sfx-kit 采样音效库（3.7.0）——把「什么时候用什么音效」变成一张可查的表。

来源：https://github.com/wyzowl/sfx-kit （CC0 1.0，Wyzowl，v1.0.0，320 个原创 WAV/48kHz/24bit）
本技能打包了其中 48 个（assets/sfxkit/sounds/<category>/<id>.wav + index.json，sha256 已核对），
只覆盖 build_sfx_plan 的 kind 表；完整库见上游。

数据怎么用（照 GUIDE.md）：
  * 落点：start = 该响的瞬间 − sync.at（每个音都有自己的 sync 点：whoosh=最快处、riser=到达处、pop=瞬时）。
  * 强度：同一个 kind 按风格档位（soft / medium / hard）取同族里更轻/更重的那一个 —— 软风格更轻、硬风格更猛。
  * 让位：声音主体压到人声上时，按 under_voiceover_db 往下让（-1 ~ -8 dB）；不在说话时不减。
  * 贴合动作长度：带 span_seconds 的声音（计数 countup、弹簧 spring）按 rate = span ÷ 动作时长 变速，
    在 adapt.rate 内；模板计数只有 0.9s，countup 需要 rate≈1.35，超出 kit 给的 1.2 上限一点（非调音 tick，可接受，已在报告里记 rate）。
  * 校准：KIT_GAIN[kind] 是「替换后与旧合成音同响度」的标定增益（按 loudest-150ms 对齐，2026-12-30 实测）。
    风格档位本身的 ±3.5 dB 强弱差保留（soft < medium < hard），再乘 event.gain × 风格 gain_scale。
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LIB = ROOT / "assets" / "sfxkit"
TIERS = ("soft", "medium", "hard")

_INDEX = None


def available() -> bool:
    return (LIB / "index.json").is_file() and (LIB / "sounds").is_dir()


def index() -> dict:
    """{sid: meta}；没有打包库时返回空 dict。"""
    global _INDEX
    if _INDEX is None:
        p = LIB / "index.json"
        if p.is_file():
            _INDEX = (json.loads(p.read_text(encoding="utf-8")).get("sounds") or {})
        else:
            _INDEX = {}
    return _INDEX


def wav_path(sid: str) -> Path:
    meta = index().get(sid) or {}
    return LIB / (meta.get("file") or f"sounds/{sid}.wav")


# ---------------------------------------------------------------------------
# 语义映射：kind（我们的拍点类型） -> soft / medium / hard 三档取哪个音
#   * 一个字符串 = 不分档；
#   * "{i}" = 阶梯音（tone-step-1..5，列表/接管条目按 idx 逐个升高：GUIDE「Items appear one by one」）。
#   * 依据见 references/12-sfx-kit.md 的「什么画面配什么声」表。
# ---------------------------------------------------------------------------
KINDS = {
    "tick":        {"soft": "tone-step-{i}", "medium": "tone-step-{i}", "hard": "tone-step-{i}"},
    "soft_tick":   {"soft": "tone-step-{i}", "medium": "tone-step-{i}", "hard": "tone-step-{i}"},
    "pop":         {"soft": "pop-small-in", "medium": "pop-medium-in", "hard": "pop-large-in"},
    "whoosh":      {"soft": "whoosh-medium-soft", "medium": "whoosh-medium-medium", "hard": "whoosh-medium-hard"},
    "whoosh_big":  {"soft": "whoosh-slow-soft", "medium": "whoosh-slow-medium", "hard": "whoosh-slow-hard"},
    "riser":       {"soft": "riser-1s-soft", "medium": "riser-1s-strong", "hard": "riser-1s-strong"},
    "impact":      {"soft": "impact-medium-soft", "medium": "impact-heavy-firm", "hard": "impact-heavy-hard"},
    "vs":          {"soft": "swish-soft", "medium": "swish-medium", "hard": "swish-hard"},
    "stomp":       {"soft": "impact-heavy-soft", "medium": "impact-heavy-firm", "hard": "impact-deep-hard"},
    "chime":       {"soft": "tone-ding-mid", "medium": "tone-ding-high", "hard": "tone-ding-low"},
    "ding":        {"soft": "shimmer-short-soft", "medium": "tone-ding-mid", "hard": "tone-ding-high"},
    "success":     {"soft": "notification-success-warm", "medium": "notification-success-chime", "hard": "notification-success-clear"},
    "qpop":        {"soft": "pop-medium-bubble", "medium": "pop-large-in", "hard": "pop-large-bubble"},
    "wobble":      "move-spring",
    "marker":      "writing-highlighter",
    "shutter":     {"soft": "mechanical-shutter-light", "medium": "mechanical-shutter-heavy", "hard": "mechanical-shutter-heavy"},
    "slam":        {"soft": "boom-hit-soft", "medium": "cinematic-drum-big", "hard": "cinematic-slam-big"},
    "countup":     "data-countup-medium",
    "number-land": "data-number-land",
}

# ---- 响度校准（2026-12-30 实测） ------------------------------------------------------
# OLD_L150：旧合成音（BASE_GAIN 之后）的 loudest-150ms 电平 dBFS —— 也就是我们要对齐的「同等听感」基准。
# SID_L150：48 个打包音效各自实测的 loudest-150ms 电平 dBFS。
# SLOPE：三个档位相对旧基准的偏移（soft 轻 1.5 dB / medium 不变 / hard 重 1.5 dB）——
#        不直接吃 kit 文件自带的 ±3.5 dB 强弱差（否则软风格的 slam 会掉到 -40 dB 听不见），
#        强弱差只保留 3 dB 区间 + 音色差异 + 风格 gain_scale。
# gain = 10 ** ((OLD_L150[kind] + SLOPE[tier] - SID_L150[sid]) / 20)
OLD_L150 = {
    "tick": -30.3, "soft_tick": -36.1, "pop": -28.2, "whoosh": -30.7, "whoosh_big": -24.3,
    "riser": -29.8, "impact": -21.9, "vs": -20.1, "stomp": -18.1, "chime": -26.5,
    "ding": -29.2, "success": -26.0, "qpop": -22.1, "wobble": -25.6, "marker": -36.4,
    "shutter": -32.7, "slam": -22.4, "countup": -33.5, "number-land": -29.5,
}
SID_L150 = {
    "tone-step-1": -28.4, "tone-step-2": -28.5, "tone-step-3": -28.6, "tone-step-4": -28.8, "tone-step-5": -29.1,
    "click-hover-soft": -26.2, "click-hover-medium": -25.2, "click-hover-firm": -23.9,
    "pop-small-in": -22.5, "pop-medium-in": -21.1, "pop-large-in": -21.1,
    "whoosh-medium-soft": -28.3, "whoosh-medium-medium": -25.5, "whoosh-medium-hard": -22.4,
    "whoosh-slow-soft": -27.9, "whoosh-slow-medium": -25.1, "whoosh-slow-hard": -22.3,
    "riser-1s-soft": -29.6, "riser-1s-strong": -25.8,
    "impact-medium-soft": -23.9, "impact-heavy-firm": -20.6, "impact-heavy-hard": -20.9,
    "swish-soft": -27.1, "swish-medium": -25.1, "swish-hard": -23.4,
    "impact-heavy-soft": -20.3, "impact-deep-hard": -20.0,
    "tone-ding-mid": -26.3, "tone-ding-high": -27.1, "tone-ding-low": -25.9,
    "shimmer-short-soft": -29.3,
    "notification-success-warm": -24.7, "notification-success-chime": -26.5, "notification-success-clear": -24.6,
    "pop-medium-bubble": -24.4, "pop-large-bubble": -22.3, "move-spring": -26.6,
    "writing-highlighter": -31.8, "mechanical-shutter-light": -28.5, "mechanical-shutter-heavy": -25.4,
    "boom-hit-soft": -27.4, "cinematic-drum-big": -21.6, "cinematic-slam-big": -21.4,
    "data-countup-medium": -30.1, "data-number-land": -24.8,
    "celebration-popper": -26.7, "foley-paper-slide": -31.1, "foley-card-touch": -22.6,
}
SLOPE = {"soft": -1.5, "medium": 0.0, "hard": 1.5}
# 让位封顶：kit 对 bass 重的音给到 -7/-8 dB（"On top of speech 会盖住人声"）。我们的口播几乎全程说话，
# 大标题砸下/盖章本来就是要在人声上"砸"的那一下，全量 -8 会听不见 —— 让位封顶 -4 dB（折中，已记录在报告里）。
DUCK_CAP_DB = -4.0


def gain_for(kind: str, sid: str, tier: str = "medium") -> float:
    """替换校准增益（线性）。库里没有这个音的实测电平时退回 0.6。"""
    old = OLD_L150.get(kind)
    l = SID_L150.get(sid)
    if old is None or l is None:
        return 0.6
    return round(10 ** ((old + SLOPE.get(tier, 0.0) - l) / 20.0), 3)

# 某些 kind 的事件 t 不是「它该落的 sync 点」，而是动作起点：riser 的到达点 = t + 0.5（接管 whoosh 那一下）
MOMENT_OFFSET = {"riser": 0.5}


def tier_of(pack: dict | None) -> str:
    t = (((pack or {}).get("sfx") or {}).get("tier") or "medium")
    return t if t in TIERS else "medium"


def overrides_of(pack: dict | None) -> dict:
    ov = (((pack or {}).get("sfx") or {}).get("kit_overrides") or {})
    return ov if isinstance(ov, dict) else {}


def _sid_for(kind: str, idx: int, tier: str, overrides: dict | None):
    spec = (overrides or {}).get(kind)
    if spec is None:
        spec = KINDS.get(kind)
    if spec is None:
        return None
    if isinstance(spec, str):
        sid = spec
    elif isinstance(spec, dict):
        sid = spec.get(tier) or spec.get("medium") or spec.get("soft")
    else:
        return None
    if not sid:
        return None
    if "{i}" in sid:
        sid = sid.format(i=1 + (int(idx or 0) % 5))
    return sid


def resolve(kind: str, idx: int = 0, tier: str = "medium", overrides: dict | None = None,
            dur: float | None = None) -> dict | None:
    """kind -> {sid, sync_at, meets, duck_db, duration, gain, rate}；库里没有这个音就返回 None。"""
    sid = _sid_for(kind, idx, tier, overrides)
    if not sid:
        return None
    meta = index().get(sid)
    if not meta:
        return None
    out = {"sid": sid, "sync_at": float(meta["sync"]["at"]), "meets": meta["sync"].get("meets", ""),
           "duck_db": float(meta.get("under_voiceover_db") or 0.0), "duration": float(meta["duration"]),
           "gain": gain_for(kind, sid, tier), "rate": 1.0, "kind": kind}
    if dur and float(dur) > 0:
        span = meta.get("span_seconds")
        rng = ((meta.get("adapt") or {}).get("rate") or [0.85, 1.2])
        if span and kind in ("countup", "wobble"):
            want = float(span) / float(dur)
            lo = min(float(rng[0]), want)
            hi = max(float(rng[1]), want, 1.35)   # 计数动作只有 0.9s：允许到 1.35（tick 类非调音）
            out["rate"] = round(min(max(want, lo), hi), 3)
    return out


def annotate(ev: dict, tier: str, overrides: dict | None, in_speech: bool = False) -> bool:
    """给 build_sfx_plan 的事件补上 kit 字段：sid / sync_at / rate / t_play / trim_s / duck_db / in_speech。"""
    kind = ev.get("kind", "")
    t = float(ev["t"])
    res = resolve(kind, ev.get("idx", 0), tier, overrides, dur=ev.get("dur"))
    if not res:
        return False
    moment = t + float(MOMENT_OFFSET.get(kind, 0.0))
    start = moment - res["sync_at"]
    ev["sid"] = res["sid"]
    ev["sync_at"] = res["sync_at"]
    ev["rate"] = res["rate"]
    ev["kit_gain"] = res["gain"]
    ev["t_play"] = round(max(0.0, start), 3)
    if start < 0:
        ev["trim_s"] = round(-start, 3)
    raw = res["duck_db"]
    if in_speech:
        ev["duck_db"] = max(raw, DUCK_CAP_DB) if raw < 0 else 0.0
        if raw < DUCK_CAP_DB:
            ev["kit_duck_db"] = raw
    ev["in_speech"] = bool(in_speech)
    return True


def speech_windows(proj: Path) -> list[tuple[float, float]]:
    """读 edit/script-aligned.srt 的说话区间（音效「让位」判定用）。读不到就空表。"""
    try:
        from tighten import parse_srt
        srt = Path(proj) / "edit" / "script-aligned.srt"
        if not srt.is_file():
            return []
        return [(float(c["start"]), float(c["end"])) for c in parse_srt(srt.read_text(encoding="utf-8-sig"))]
    except Exception:
        return []


def in_speech(t: float, cues: list[tuple[float, float]], pad: float = 0.06) -> bool:
    """事件主体（t 起 0.3s）是否压在人声上。"""
    for a, b in cues:
        if a - pad <= t + 0.30 and b + pad >= t:
            return True
    return False
