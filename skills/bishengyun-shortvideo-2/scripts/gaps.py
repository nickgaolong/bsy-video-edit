"""语义空档报告（3.6.0，借鉴 koubou-video-edit 的「按有没有在说字找空档」）。

传统 silencedetect 按能量找停顿：吸鼻子、清嗓子、咂嘴这类短促杂声会把一段长空档切成几小段，
于是「其实空了 2.5 秒」被漏报。这里改按「有没有在说字」判断：
  - 有词轴：词的区间（去掉口气词 呃/嗯/啊/哎/哦/唉）并成「在说话」的段，段与段之间才算空档；
    空档里出现的非语音短响（能量高于底噪）统计成「中间夹着 X 秒杂声」。
  - 没词轴：退回能量口径（10ms 帧 RMS > 底噪+12dB 视为在说话，间隔 <0.25s 合并）。
纯标准库实现（ffmpeg 解码 s16le），Windows 无 numpy 也能跑。

CLI:
  python scripts/gaps.py --project D:/工程 [--min 1.0] [--json qa/gaps.json]
  python scripts/gaps.py --media 剪后.mp4 [--words edit/word-timeline.json] [--min 1.0]
输出：qa/gaps.json  结构 {"version","min_gap_s","count","gaps":[{"start","end","dur","noise_s","max_burst_s"}...]}
"""
from __future__ import annotations

import argparse
import array
import json
import math
import subprocess
import sys
from pathlib import Path

SR = 16000
HOP = 0.01  # 10ms 一格
FILLERS = set("呃嗯啊哎哦唉")
PUNCT = set("，。？！、；：,.?!;:\"'“”‘’（）()《》 \t\r\n")


def read_json(path: Path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def load_words(path: Path) -> list[tuple[float, float, str]]:
    """读词轴，兼容 {"words":[{text,startMs,endMs}]} 与 [{t0,t1,text}] 两种写法。"""
    data = read_json(path)
    rows = data.get("words") if isinstance(data, dict) else data
    out = []
    for r in rows or []:
        if "startMs" in r:
            a, b = float(r["startMs"]) / 1000.0, float(r.get("endMs", r["startMs"])) / 1000.0
        elif "start" in r and "end" in r and not isinstance(r.get("start"), str):
            a, b = float(r["start"]), float(r["end"])
        else:
            a, b = float(r.get("t0", 0.0)), float(r.get("t1", r.get("t0", 0.0)))
        txt = str(r.get("text", r.get("word", "")) or "")
        if b < a:
            a, b = b, a
        out.append((a, b, txt))
    out.sort(key=lambda x: x[0])
    return out


def decode_mono(media: Path, sr: int = SR) -> array.array:
    raw = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(media), "-map", "0:a:0", "-ac", "1", "-ar", str(sr),
         "-f", "s16le", "-"], capture_output=True, check=True).stdout
    a = array.array("h")
    a.frombytes(raw[: len(raw) // 2 * 2])
    return a


def envelope(samples: array.array, sr: int = SR, hop: float = HOP) -> list[float]:
    """每 hop 秒一格的 RMS，dBFS（-90 视作静音）。"""
    step = max(1, int(round(hop * sr)))
    n = len(samples) // step
    out = []
    for i in range(n):
        seg = samples[i * step:(i + 1) * step]
        s = 0.0
        for v in seg:
            s += float(v) * float(v)
        rms = math.sqrt(s / step) / 32768.0
        out.append(20 * math.log10(rms + 1e-9))
    return out


def _speech_spans_from_words(words: list[tuple[float, float, str]], merge_gap: float = 0.35) -> list[list[float]]:
    spans: list[list[float]] = []
    for a, b, txt in words:
        core = "".join(ch for ch in txt if ch not in PUNCT and not ch.isspace())
        if not core or all(ch in FILLERS for ch in core):
            continue  # 纯口气词 / 标点不算「说了字」
        if spans and a - spans[-1][1] <= merge_gap:
            spans[-1][1] = max(spans[-1][1], b)
        else:
            spans.append([a, max(a, b)])
    return spans


def _speech_spans_from_energy(env: list[float], thr: float, merge_gap: float = 0.25) -> list[list[float]]:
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
    return [s for s in spans if s[1] - s[0] >= 0.08]


def _noise_inside(env: list[float], thr: float, a: float, b: float) -> tuple[float, float]:
    """空档 [a,b] 内高于阈值的总时长与最长连续段（杂声）。"""
    i0, i1 = max(0, int(round(a / HOP))), min(len(env), int(round(b / HOP)))
    total, burst, cur = 0.0, 0.0, 0.0
    for i in range(i0, i1):
        if env[i] > thr:
            total += HOP
            cur += HOP
            burst = max(burst, cur)
        else:
            cur = 0.0
    return round(total, 2), round(burst, 2)


def find_gaps(media: Path, words: list[tuple[float, float, str]] | None = None, min_gap: float = 1.0) -> dict:
    samples = decode_mono(media)
    dur = len(samples) / float(SR)
    env = envelope(samples)
    if not env:
        raise ValueError("解码不到音频（文件没有音轨？）")
    db_sorted = sorted(env)
    floor = db_sorted[int(len(db_sorted) * 0.2)]
    thr = max(-46.0, floor + 12.0)
    spans = None
    if words:
        spans = _speech_spans_from_words(words)
    if not spans:
        spans = _speech_spans_from_energy(env, thr)
    gaps = []
    edges = [0.0] + [x for s in spans for x in s] + [dur]
    # 段内空格 + 首尾
    cand: list[tuple[float, float]] = []
    if spans:
        if spans[0][0] >= min_gap:
            cand.append((0.0, spans[0][0]))
        for s0, s1 in zip(spans, spans[1:]):
            if s1[0] - s0[1] >= min_gap:
                cand.append((s0[1], s1[0]))
        if dur - spans[-1][1] >= min_gap:
            cand.append((spans[-1][1], dur))
    else:
        if dur >= min_gap:
            cand.append((0.0, dur))
    for a, b in cand:
        noise, burst = _noise_inside(env, thr, a, b)
        # 3.8.0: 空档里能量占比高且够长 → 不是杂声，是「没被识别的人话」（第 3 期片头口误重复就是这么漏掉的）
        speech_like = bool(noise >= 0.40 and noise >= 0.30 * (b - a))
        gaps.append({"start": round(a, 2), "end": round(b, 2), "dur": round(b - a, 2),
                     "noise_s": noise, "max_burst_s": burst,
                     "speech_like": speech_like,
                     "verdict": "unrecognized_speech" if speech_like else ("noise" if noise >= 0.05 else "silent")})
    return {"version": "bishengyun-gaps-v2", "min_gap_s": min_gap, "duration_s": round(dur, 2),
            "method": "words+energy" if words else "energy-only",
            "threshold_dbfs": round(thr, 1), "count": len(gaps), "gaps": gaps,
            "speech_like_count": sum(1 for g in gaps if g["speech_like"]),
            "total_gap_s": round(sum(g["dur"] for g in gaps), 2),
            "total_noise_s": round(sum(g["noise_s"] for g in gaps), 2)}


def describe(gap: dict) -> str:
    text = f"{clock(gap['start'])} 到 {clock(gap['end'])}  没说话 {gap['dur']:.2f} 秒"
    if gap.get("speech_like"):
        text += f"，但里面有 {gap['noise_s']:.2f} 秒连续人声 —— 疑似没识别/没剪掉的人话，去听一遍"
    elif gap.get("noise_s", 0) >= 0.05:
        text += f"，中间夹着 {gap['noise_s']:.2f} 秒杂声（最长一段 {gap['max_burst_s']:.2f} 秒）"
    return text


def clock(t: float) -> str:
    return f"{int(t // 60)}:{t % 60:05.2f}"


def run(media: Path, words_path: Path | None, min_gap: float, json_out: Path | None, quiet: bool = False) -> dict:
    words = load_words(words_path) if words_path and Path(words_path).is_file() else None
    rec = find_gaps(Path(media), words, min_gap)
    rec["media"] = str(Path(media).name)
    rec["words"] = Path(words_path).name if words else None
    if json_out:
        Path(json_out).parent.mkdir(parents=True, exist_ok=True)
        Path(json_out).write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
    if not quiet:
        print(f"{min_gap:g} 秒以上的空档 {rec['count']} 处（口径：{rec['method']}，阈值 {rec['threshold_dbfs']} dBFS）：")
        for g in rec["gaps"]:
            print("  " + describe(g))
    return rec


def main():
    ap = argparse.ArgumentParser(description="语义空档报告：按有没有在说字找空档，统计空档里夹的杂声")
    ap.add_argument("--project", type=Path, help="工程目录（自动取 edit/rough_cut_v3.mp4 + edit/word-timeline.json）")
    ap.add_argument("--media", type=Path, help="音频/视频文件（不给 --project 时用）")
    ap.add_argument("--words", type=Path, help="词轴 json（可选）")
    ap.add_argument("--min", type=float, default=1.0, help="只列不短于该秒数的空档（默认 1.0）")
    ap.add_argument("--json", type=Path, help="把结果写到这个 json")
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args()
    if a.project:
        p = a.project.resolve()
        media = p / "edit/rough_cut_v3.mp4"
        words = a.words or (p / "edit/word-timeline.json")
        out = a.json or (p / "qa/gaps.json")
    else:
        media, words, out = a.media, a.words, a.json
    if not media or not media.is_file():
        sys.exit("找不到音频/视频文件")
    rec = run(media, words, a.min, out, quiet=a.quiet)
    if not a.quiet:
        print(f"GAPS_OK count={rec['count']} speech_like={rec.get('speech_like_count', 0)} total_gap={rec['total_gap_s']}s total_noise={rec['total_noise_s']}s"
              + (f" -> {out}" if out else ""))


if __name__ == "__main__":
    if not sys.stdout.isatty():
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main()
