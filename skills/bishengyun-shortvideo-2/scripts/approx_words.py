"""Approximate word timeline from an aligned SRT (char-level, proportional) for projects without ASR word stamps.

This is NOT real speech alignment.  Each caption's duration is split across its characters by display
width (CJK = 1.0, ASCII letters/digits = 0.55, punctuation = 0.15).  It exists so takeover reveal times
and sentence-end checks have a per-character axis when faster-whisper is unavailable; error is roughly
±0.1 s inside a caption.  The output is marked ``synthetic: true`` and must not be used for karaoke.

Usage:
  python scripts/approx_words.py --srt edit/script-aligned.srt --out edit/word-timeline.json
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

RANGE = re.compile(r"(\d+):(\d+):(\d+)[,.](\d+)\s*-->\s*(\d+):(\d+):(\d+)[,.](\d+)")


def _sec(h, m, s, ms):
    return int(h) * 3600 + int(m) * 60 + int(s) + int(ms.ljust(3, "0")[:3]) / 1000.0


def parse_srt(text: str) -> list[dict]:
    cues = []
    for block in re.split(r"\n\s*\n", text.replace("\r\n", "\n").strip()):
        ls = [l for l in block.splitlines() if l.strip()]
        if not ls:
            continue
        i = 1 if ls[0].strip().isdigit() else 0
        m = RANGE.match(ls[i].strip())
        if not m:
            continue
        a, b = _sec(*m.groups()[:4]), _sec(*m.groups()[4:])
        cues.append({"start": a, "end": b, "text": " ".join(ls[i + 1:]).strip()})
    return cues


def _weight(ch: str) -> float:
    if ch.isspace():
        return 0.28
    if ch.isascii():
        return 0.55 if (ch.isalnum() or ch in "AI") else 0.15
    if "\u4e00" <= ch <= "\u9fff":
        return 1.0
    return 0.3


def make_approx_words(cues: list[dict]) -> list[dict]:
    words = []
    for c in cues:
        chars = list(c["text"])
        ws = [_weight(ch) for ch in chars]
        tot = sum(ws) or 1.0
        span = max(0.05, c["end"] - c["start"])
        acc = 0.0
        for ch, w in zip(chars, ws):
            a = c["start"] + span * acc / tot
            acc += w
            b = c["start"] + span * acc / tot
            words.append({"text": ch, "startMs": int(round(a * 1000)), "endMs": int(round(b * 1000)),
                          "cue": True})
    return words


def write_approx_words(srt: Path, out: Path) -> dict:
    cues = parse_srt(Path(srt).read_text(encoding="utf-8-sig"))
    if not cues:
        raise ValueError("SRT 为空或无法解析")
    words = make_approx_words(cues)
    rec = {"synthetic": True, "source": str(Path(srt).name), "cues": len(cues), "chars": len(words),
           "note": "近似词轴：按字幕字符宽度比例分配（非语音对齐，误差 ~±0.1s），仅供 takeover reveal / 句尾判断",
           "words": words}
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
    return {"chars": len(words), "cues": len(cues), "duration_s": round(cues[-1]["end"], 2)}


def main():
    ap = argparse.ArgumentParser(description="由 SRT 生成近似词轴（synthetic，非语音对齐）")
    ap.add_argument("--srt", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    info = write_approx_words(a.srt, a.out)
    print(f"APPROX_WORDS_OK chars={info['chars']} cues={info['cues']} -> {a.out}")


if __name__ == "__main__":
    if not sys.stdout.isatty():
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main()
