"""定稿台词 → 时间轴（3.6.0，借鉴 koubou-video-edit 的 align：字符级 difflib 对齐）。

听写出来的 SRT 常要人工改错字、改人名、合并/拆句。手改时间容易错位；这里把「改好的台词 lines.txt」
和「机器听写的词轴 word-timeline.json」按字对齐（difflib.SequenceMatcher），每个字拿回它在原时间轴上的时刻，
再按行重排成新的 SRT。对不上的字按前后文插值；一行对齐率 <60% 会点名提醒去听一遍。

同时做可读性检查（koubou 规则）：一行超过 15 个汉字（本条模板单行上限）、语速超过 9 字/秒 → 提醒改短。

CLI:
  python scripts/subs_align.py --lines edit/lines.txt --words edit/word-timeline.json --out edit/script-aligned.srt [--total 86.93]
  python scripts/subs_align.py --lines ... --words ... --report qa/subs_align.json
lines.txt 一行一条，照说话的气口断；空行忽略。
"""
from __future__ import annotations

import argparse
import difflib
import json
import re
import sys
from pathlib import Path

PUNCT = set("，。？！、；：,.?!;: \"'“”‘’（）()《》—…\t")


def load_words(path: Path) -> list[tuple[float, float, str]]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    rows = data.get("words") if isinstance(data, dict) else data
    out = []
    for r in rows or []:
        if "startMs" in r:
            a, b = float(r["startMs"]) / 1000.0, float(r.get("endMs", r["startMs"])) / 1000.0
        else:
            a, b = float(r.get("t0", r.get("start", 0.0))), float(r.get("t1", r.get("end", r.get("t0", 0.0))))
        out.append((a, max(a, b), str(r.get("text", r.get("word", "")) or "")))
    out.sort(key=lambda x: x[0])
    return out


def heard_characters(words: list[tuple[float, float, str]]) -> list[tuple[str, float]]:
    """词轴 → 单字时间：一个词（token）里的多个字按长度均分在它的起止里。"""
    heard: list[tuple[str, float]] = []
    for i, (a, b, token) in enumerate(words):
        clean = token.replace("@@", "").strip().lower()
        if not clean:
            continue
        until = min(words[i + 1][0] if i + 1 < len(words) else a + 0.2, a + 0.25)
        until = max(until, a + 0.01)
        for k, ch in enumerate(clean):
            heard.append((ch, a + (until - a) * k / len(clean)))
    return heard


def character_times(written: list[tuple[str, int]], heard: list[tuple[str, float]]):
    """给写好的每个字找源视频时刻。返回 (times, matched[])。"""
    matched: list[float | None] = [None] * len(written)
    blocks = difflib.SequenceMatcher(None, [h[0] for h in heard], [w[0] for w in written], autojunk=False)
    for a, b, n in blocks.get_matching_blocks():
        for k in range(n):
            matched[b + k] = heard[a + k][1]
    known = [i for i, t in enumerate(matched) if t is not None]
    if not known:
        raise SystemExit("lines.txt 和词轴一个字都对不上，检查是不是放错了文件/语言。")
    times = list(matched)
    for i, t in enumerate(matched):
        if t is not None:
            continue
        p = max((k for k in known if k < i), default=None)
        q = min((k for k in known if k > i), default=None)
        if p is None:
            times[i] = matched[q] - 0.13 * (q - i)
        elif q is None:
            times[i] = matched[p] + 0.13 * (i - p)
        elif matched[q] - matched[p] < 1.2:
            times[i] = matched[p] + (matched[q] - matched[p]) * (i - p) / (q - p)
        elif written[p][1] == written[i][1]:
            times[i] = matched[p] + 0.16 * (i - p)
        else:
            times[i] = matched[q] - 0.16 * (q - i)
    return times, matched


def _plain_len(s: str) -> int:
    return sum(1 for ch in s if ch not in PUNCT and not ch.isspace())


def align(lines: list[str], words: list[tuple[float, float, str]], total: float | None = None,
          max_line_chars: int = 15, max_cps: float = 9.0) -> tuple[list[dict], dict]:
    lines = [s.strip() for s in lines if s.strip()]
    if not lines:
        raise SystemExit("lines.txt 是空的。")
    written = [(ch, i) for i, line in enumerate(lines) for ch in "".join(line.split()).lower()]
    heard = heard_characters(words)
    times, matched = character_times(written, heard)
    notes: list[str] = []
    rows = []
    for i, line in enumerate(lines):
        mine = [j for j, (_, owner) in enumerate(written) if owner == i]
        a = max(0.0, times[mine[0]] - 0.04)
        b = times[mine[-1]] + 0.42
        rows.append({"start": round(a, 3), "end": round(b, 3), "text": line})
        hit = sum(matched[j] is not None for j in mine) / max(1, len(mine))
        if hit < 0.6:
            notes.append(f"第 {i + 1} 行只对上 {hit:.0%}，去听一遍：{line}")
    for r0, r1 in zip(rows, rows[1:]):  # 隔得近就连上，不闪
        if r0["end"] > r1["start"] - 0.30:
            r0["end"] = max(r0["start"] + 0.05, r1["start"])
    if total:
        rows[-1]["end"] = min(rows[-1]["end"] + 0.0, max(rows[-1]["start"] + 0.05, total - 0.15))
    for i, r in enumerate(rows):
        n = _plain_len(r["text"])
        dur = max(0.05, r["end"] - r["start"])
        if n > max_line_chars:
            notes.append(f"第 {i + 1} 行 {n} 个字，超过 {max_line_chars} 字（模板单行 15 字，会折两行/挤）：{r['text']}")
        if n / dur > max_cps:
            notes.append(f"第 {i + 1} 行语速 {n / dur:.1f} 字/秒（>{max_cps:g} 看不完），改短：{r['text']}")
    hit_all = sum(m is not None for m in matched) / max(1, len(matched))
    report = {"version": "bishengyun-subs-align-v1", "lines": len(rows), "matched_ratio": round(hit_all, 3),
              "notes": notes, "rows": [[r["start"], r["end"], r["text"]] for r in rows]}
    return rows, report


def write_srt(rows: list[dict], out: Path) -> None:
    def stamp(t: float) -> str:
        ms = int(round(max(0.0, t) * 1000))
        return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"
    blocks = [f"{i}\n{stamp(r['start'])} --> {stamp(r['end'])}\n{r['text']}\n" for i, r in enumerate(rows, 1)]
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(blocks), encoding="utf-8")


def main():
    ap = argparse.ArgumentParser(description="定稿台词 lines.txt + 词轴 → 对齐后的 SRT")
    ap.add_argument("--lines", type=Path, required=True)
    ap.add_argument("--words", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--report", type=Path)
    ap.add_argument("--total", type=float, default=None, help="成片总时长（末句收在 total-0.15）")
    ap.add_argument("--max-line-chars", type=int, default=15, help="单行字数上限（本条模板单行 15 字）")
    ap.add_argument("--max-cps", type=float, default=9.0)
    a = ap.parse_args()
    lines = a.lines.read_text(encoding="utf-8-sig").splitlines()
    rows, rep = align(lines, load_words(a.words), total=a.total,
                      max_line_chars=a.max_line_chars, max_cps=a.max_cps)
    write_srt(rows, a.out)
    if a.report:
        a.report.parent.mkdir(parents=True, exist_ok=True)
        a.report.write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"对齐率 {rep['matched_ratio']:.1%}，{rep['lines']} 行 -> {a.out}")
    for n in rep["notes"]:
        print("  [!] " + n)
    print("SUBS_ALIGN_OK")


if __name__ == "__main__":
    if not sys.stdout.isatty():
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main()
