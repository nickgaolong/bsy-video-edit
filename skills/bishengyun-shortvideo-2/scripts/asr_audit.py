"""口播审计（3.8.0）：把「音轨里真的在说话的地方」和「写出来的字幕」对一遍。

起因（第 3 期实测）：粗剪 EDL 把一句口误（原片 2.58–4.42s「为什么同样是 AI 设计出来的」）当成开场静音留下了，
而听写没识别出这一句、字幕也没写它 —— 成片第一句重复，所有既有闸门都没拦住：
  - gaps 只把空档里的能量当成「杂声」报，不判是不是「没被识别的人话」；
  - render 只核画面（footage/黑屏/PIP）和音频响度，不核「声音有没有字幕」。

本脚本做 5 件事，结果写 qa/asr_audit.json，studio render 前强制 PASS：
  1. unrecognized_speech（error）：能量检测到连续人声（≥min 秒）却没有字幕覆盖 → 漏识别 / 重复口误留在片头片尾。
  2. duplicate_caption（error）：相邻字幕文字重复或包含（归一化后相似度 ≥ sim）。
  3. silent_caption（warn）：字幕时段里几乎没有能量（字幕比声音长/对错位）。
  4. caption_not_heard（warn，仅真词轴）：某行字幕与词轴里听到的字对不上（<0.55）。
  5. asr_loop（warn，仅真词轴）：词轴里出现连续重复的 n-gram（Whisper 循环复读）。
没有真词轴（synthetic 近似词轴 / 无词轴）时，只做 1–3（纯能量口径，不依赖听写）。

CLI:
  python scripts/asr_audit.py --project D:/工程 [--srt ...] [--words ...] [--lines ...] [--json ...] [--gate]
  python scripts/asr_audit.py --media 剪后.mp4 --srt 剪后.srt
退出码：--gate 时 FAIL 返回 2。
"""
from __future__ import annotations

import argparse
import difflib
import json
import re
import sys
from pathlib import Path

from gaps import HOP, SR, decode_mono, envelope

PUNCT = set("，。？！、；：,.?!;:\"'“”‘’（）()《》—… \t\r\n")


def norm(text: str) -> str:
    return "".join(ch for ch in str(text).lower() if ch not in PUNCT and not ch.isspace())


def read_srt(path: Path) -> list[dict]:
    raw = Path(path).read_text(encoding="utf-8-sig").replace("\r\n", "\n")
    out = []
    for block in [b for b in re.split(r"\n\s*\n", raw.strip()) if b.strip()]:
        lines = [l.rstrip() for l in block.splitlines()]
        timing = next((l for l in lines if "-->" in l), None)
        if not timing:
            continue

        def sec(t: str) -> float:
            t = t.strip().replace(",", ".")
            h, m, s = t.split(":")
            return int(h) * 3600 + int(m) * 60 + float(s)

        a, b = (p.strip().split()[0] for p in timing.split("-->", 1))
        out.append({"start": sec(a), "end": sec(b),
                    "text": "\n".join(lines[lines.index(timing) + 1:]).strip()})
    out.sort(key=lambda c: c["start"])
    return out


def read_words(path: Path | None):
    """返回 (words, synthetic)。words=[(a,b,text)]。"""
    if not path or not Path(path).is_file():
        return None, True
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    synthetic = bool(isinstance(data, dict) and data.get("synthetic"))
    rows = data.get("words") if isinstance(data, dict) else data
    out = []
    for r in rows or []:
        if "startMs" in r:
            a, b = float(r["startMs"]) / 1000.0, float(r.get("endMs", r["startMs"])) / 1000.0
        else:
            a, b = float(r.get("t0", r.get("start", 0.0))), float(r.get("t1", r.get("end", r.get("t0", 0.0))))
        out.append((a, max(a, b), str(r.get("text", r.get("word", "")) or "")))
    out.sort(key=lambda x: x[0])
    return out, synthetic


def energy_threshold(env: list[float]) -> float:
    db = sorted(env)
    floor = db[int(len(db) * 0.2)] if db else -90.0
    return max(-46.0, floor + 12.0)


def energy_speech(env: list[float], thr: float, merge_gap: float = 0.28, min_dur: float = 0.10) -> list[list[float]]:
    spans: list[list[float]] = []
    run = None
    for i, db in enumerate(env):
        if db > thr:
            if run is None:
                run = [i * HOP, (i + 1) * HOP]
            else:
                run[1] = (i + 1) * HOP
        elif run is not None and (i + 1) * HOP - run[1] > merge_gap:
            spans.append(run)
            run = None
    if run is not None:
        spans.append(run)
    merged: list[list[float]] = []
    for a, b in spans:
        if merged and a - merged[-1][1] <= merge_gap:
            merged[-1][1] = max(merged[-1][1], b)
        else:
            merged.append([a, b])
    return [s for s in merged if s[1] - s[0] >= min_dur]


def uncovered(spans, cues, pad_before: float = 0.30, pad_after: float = 0.22, min_dur: float = 0.40) -> list[dict]:
    """能量人声里，没有任何字幕覆盖（含前后呼吸余量）的片段。"""
    cover = [(c["start"] - pad_before, c["end"] + pad_after) for c in cues]
    out = []
    for a, b in spans:
        pieces = [(a, b)]
        for x, y in cover:
            nxt = []
            for p, q in pieces:
                if y <= p or x >= q:
                    nxt.append((p, q))
                    continue
                if x > p:
                    nxt.append((p, x))
                if y < q:
                    nxt.append((y, q))
            pieces = nxt
        for p, q in pieces:
            if q - p >= min_dur:
                out.append({"start": round(p, 2), "end": round(q, 2), "dur": round(q - p, 2)})
    out.sort(key=lambda x: x["start"])
    return out


def duplicate_captions(cues, window: float = 10.0, sim: float = 0.82) -> list[dict]:
    out = []
    normed = [norm(c["text"]) for c in cues]
    for i in range(len(cues)):
        for j in range(i + 1, min(len(cues), i + 4)):
            a, b = normed[i], normed[j]
            if len(a) < 4 or len(b) < 4:
                continue
            if cues[j]["start"] - cues[i]["end"] > window:
                break
            ratio = difflib.SequenceMatcher(None, a, b).ratio()
            contains = (a in b or b in a) and min(len(a), len(b)) >= 5
            if ratio >= sim or contains:
                out.append({"i": i + 1, "j": j + 1, "start": cues[i]["start"], "end": cues[j]["end"],
                            "text": cues[i]["text"], "text2": cues[j]["text"], "similarity": round(ratio, 2)})
                break
    return out


def silent_captions(cues, env: list[float], thr: float) -> list[dict]:
    out = []
    for i, c in enumerate(cues, 1):
        i0, i1 = max(0, int(c["start"] / HOP)), min(len(env), int(c["end"] / HOP))
        if i1 - i0 < 25:
            continue
        active = sum(1 for k in range(i0, i1) if env[k] > thr) / float(i1 - i0)
        if active < 0.20 and c["end"] - c["start"] >= 0.5:
            out.append({"i": i, "start": c["start"], "end": c["end"], "text": c["text"], "active": round(active, 2)})
    return out


def caption_not_heard(cues, words, min_ratio: float = 0.55) -> list[dict]:
    out = []
    for i, c in enumerate(cues, 1):
        heard = "".join(w[2] for w in words if w[1] > c["start"] - 0.15 and w[0] < c["end"] + 0.15)
        h, w = norm(heard), norm(c["text"])
        if len(w) < 4:
            continue
        r = difflib.SequenceMatcher(None, h, w).ratio() if h else 0.0
        if r < min_ratio:
            out.append({"i": i, "start": c["start"], "end": c["end"], "text": c["text"],
                        "heard": heard[:40], "ratio": round(r, 2)})
    return out


def asr_loops(words, max_n: int = 8) -> list[dict]:
    toks = [norm(w[2]) for w in words if norm(w[2])]
    out = []
    i = 0
    while i < len(toks):
        hit = 0
        for n in range(2, max_n + 1):
            if i + 2 * n <= len(toks) and toks[i:i + n] == toks[i + n:i + 2 * n]:
                hit = n
                break
        if hit:
            j = i + hit
            while j + hit <= len(toks) and toks[j:j + hit] == toks[i:i + hit]:
                j += hit
            out.append({"at_word": i, "text": "".join(toks[i:i + hit]), "repeats": (j - i) // hit})
            i = j
        else:
            i += 1
    return out


def audit(media: Path, srt: Path, words_path: Path | None = None, lines_path: Path | None = None,
          min_uncovered: float = 0.40, json_out: Path | None = None) -> dict:
    media, srt = Path(media), Path(srt)
    cues = read_srt(srt)
    samples = decode_mono(media)
    env = envelope(samples)
    if not env:
        raise ValueError("解码不到音频（文件没有音轨？）")
    dur = len(samples) / float(SR)
    thr = energy_threshold(env)
    spans = energy_speech(env, thr)
    issues: list[dict] = []

    unc = uncovered(spans, cues, min_dur=min_uncovered)
    for u in unc:
        issues.append({"type": "unrecognized_speech", "severity": "error", **u,
                       "detail": "这 %.2f 秒有连续人声，但没有任何字幕覆盖（漏识别，或口误/重复句没剪掉）" % u["dur"]})

    for d in duplicate_captions(cues):
        issues.append({"type": "duplicate_caption", "severity": "error", **d,
                       "detail": "第 %d 条与第 %d 条字幕内容重复（相似度 %.2f）" % (d["i"], d["j"], d["similarity"])})

    for s in silent_captions(cues, env, thr):
        issues.append({"type": "silent_caption", "severity": "warn", **s,
                       "detail": "字幕时段里只有 %.0f%% 的时间有声音（字幕比声音长/错位？）" % (s["active"] * 100)})

    words, synthetic = read_words(words_path)
    if words and not synthetic:
        for x in caption_not_heard(cues, words):
            issues.append({"type": "caption_not_heard", "severity": "warn", **x,
                           "detail": "字幕与听写对不上（相似度 %.2f）" % x["ratio"]})
        for lp in asr_loops(words):
            issues.append({"type": "asr_loop", "severity": "warn", **lp,
                           "detail": "词轴出现连续复读（Whisper 循环）"})

    lines_note = None
    if lines_path and Path(lines_path).is_file():
        lines = [s.strip() for s in Path(lines_path).read_text(encoding="utf-8-sig").splitlines() if s.strip()]
        cap_text = norm("".join(c["text"] for c in cues))
        missing = [ln for ln in lines if norm(ln) and norm(ln) not in cap_text]
        if missing:
            issues.append({"type": "lines_missing", "severity": "warn", "detail": "lines.txt 有 %d 行不在字幕里" % len(missing),
                           "lines": missing[:5]})
        lines_note = len(lines)

    errors = [x for x in issues if x["severity"] == "error"]
    rec = {"version": "bishengyun-asr-audit-v1", "media": media.name, "srt": srt.name,
           "duration_s": round(dur, 2), "threshold_dbfs": round(thr, 1),
           "words": (words_path.name if words_path else None), "words_synthetic": (True if not words else synthetic),
           "lines": lines_note, "status": "FAIL" if errors else "PASS",
           "errors": len(errors), "warnings": len(issues) - len(errors),
           "unrecognized_speech": unc, "issues": issues}
    if json_out:
        Path(json_out).parent.mkdir(parents=True, exist_ok=True)
        Path(json_out).write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
    return rec


def summary(rec: dict) -> str:
    s = "口播审计 %s：漏识别语音 %d 处，问题 %d 条（error %d / warn %d）" % (
        rec["status"], len(rec["unrecognized_speech"]), len(rec["issues"]), rec["errors"], rec["warnings"])
    return s


def main():
    ap = argparse.ArgumentParser(description="口播审计：能量人声 vs 字幕（漏识别/重复/错位）")
    ap.add_argument("--project", type=Path)
    ap.add_argument("--media", type=Path)
    ap.add_argument("--srt", type=Path)
    ap.add_argument("--words", type=Path)
    ap.add_argument("--lines", type=Path)
    ap.add_argument("--json", type=Path)
    ap.add_argument("--min", type=float, default=0.40, help="最短漏识别片段（秒，默认 0.40）")
    ap.add_argument("--gate", action="store_true", help="FAIL 时退出码 2")
    a = ap.parse_args()
    if a.project:
        p = a.project.resolve()
        media = p / "edit/rough_cut_v3.mp4"
        srt = a.srt or p / "edit/script-aligned.srt"
        words = a.words or p / "edit/word-timeline.json"
        lines = a.lines or p / "edit/lines.txt"
        out = a.json or p / "qa/asr_audit.json"
    else:
        media, srt, words, lines, out = a.media, a.srt, a.words, a.lines, a.json
    if not media or not media.is_file() or not srt or not srt.is_file():
        sys.exit("需要 --project 或 --media + --srt")
    rec = audit(media, srt, words, lines, min_uncovered=a.min, json_out=out)
    print(summary(rec))
    for x in rec["issues"]:
        print("  [%s] %-19s %6.2f–%6.2fs  %s" % (x["severity"], x["type"], x.get("start", 0.0), x.get("end", 0.0), x.get("detail", "")))
    print("ASR_AUDIT_%s -> %s" % (rec["status"], out) if out else "ASR_AUDIT_%s" % rec["status"])
    if a.gate and rec["status"] != "PASS":
        sys.exit(2)


if __name__ == "__main__":
    if not sys.stdout.isatty():
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main()
