"""Keep only the IP's own words: flag lead-read / director prompts and other speakers by pitch.

Scenes are often shot twice: a director/assistant reads a line (often a female voice) and the IP
(male voice, Gao Long ~85-195 Hz) repeats it.  Taking the wrong take puts someone else's voice in
the video.  This tool estimates the median pitch (f0) of each segment (or of each EDL entry) and
classifies it as ``ip`` / ``other`` / ``prompt`` / ``unknown`` so only the IP's lines reach the cut.

Usage:
  python scripts/ip_guard.py --source 原片1.mp4 --segments asr_segments.json [--json report.json]
  python scripts/ip_guard.py --edl rough-cut-edl.json --base <dir_of_sources> [--strict]
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

import numpy as np

SR = 16000

# Director / lead-in talk that is never part of the script.
PROMPT_RE = re.compile(
    r"再说一遍|再说一下|再来一遍|重说|重新说|下一句|结个尾|就上次那个|我都没搞懂|"
    r"看镜头|看这里|开始录|停一下|准备|这样就行|可以了|你说一遍|你跟着我说"
)

IP_F0_DEFAULT = (85.0, 195.0)
OTHER_F0_DEFAULT = (195.0, 330.0)


def decode(src: str | Path, sr: int = SR) -> np.ndarray:
    """Decode the first audio track to mono float32 at 16 kHz."""
    cmd = ["ffmpeg", "-v", "error", "-nostdin", "-i", str(src), "-map", "0:a:0", "-vn",
           "-ac", "1", "-ar", str(sr), "-f", "f32le", "pipe:1"]
    out = subprocess.run(cmd, capture_output=True)
    if out.returncode or not out.stdout:
        raise ValueError(f"无法读取音轨：{src}")
    return np.frombuffer(out.stdout, dtype="<f4").astype(np.float32)


def _f0_frame(fr: np.ndarray, sr: int = SR, fmin: float = 60.0, fmax: float = 340.0,
              thresh: float = 16.0, silence: float = 0.012) -> float | None:
    """YIN-style cumulative-mean-normalised difference pitch estimate for one frame."""
    fr = fr - fr.mean()
    n = len(fr)
    if n < 64 or float(np.sqrt(np.mean(fr * fr))) < silence:
        return None
    spec = np.fft.rfft(fr, 2 * n)
    acf = np.fft.irfft(spec * np.conj(spec))[:n]
    cs = np.concatenate([[0.0], np.cumsum(fr.astype(np.float64) ** 2)])
    taus = np.arange(n)
    d = (cs[n - taus] + (cs[n] - cs[taus]) - 2.0 * acf).astype(np.float64)
    d[0] = 0.0
    run = np.cumsum(d)
    cmnd = np.ones(n, dtype=np.float64)
    with np.errstate(divide="ignore", invalid="ignore"):
        cmnd[1:] = d[1:] * taus[1:] / np.maximum(run[1:], 1e-12)
    lo, hi = int(sr / fmax), min(n - 2, int(sr / fmin))
    if hi <= lo + 2:
        return None
    seg = cmnd[lo:hi]
    cand = None
    for k in range(1, len(seg) - 1):
        if seg[k] < thresh / 100.0 and seg[k] <= seg[k - 1] and seg[k] <= seg[k + 1]:
            cand = k
            break
    if cand is None:
        k = int(np.argmin(seg))
        if seg[k] > 0.38:
            return None
        cand = k
    return sr / (lo + cand)


def f0_stats(x: np.ndarray, sr: int = SR, hop: float = 0.02, win: float = 0.04) -> dict:
    """Median / IQR of voiced frames.  Short clips still give a usable estimate."""
    w = int(win * sr)
    h = int(hop * sr)
    vals = []
    if len(x) < w:
        return {"f0": None, "n": 0, "lo": None, "hi": None}
    for i in range(0, len(x) - w + 1, h):
        v = _f0_frame(x[i:i + w], sr)
        if v:
            vals.append(v)
    if not vals:
        return {"f0": None, "n": 0, "lo": None, "hi": None}
    a = np.array(vals)
    return {"f0": round(float(np.median(a)), 1), "n": int(len(a)),
            "lo": round(float(np.percentile(a, 25)), 1), "hi": round(float(np.percentile(a, 75)), 1)}


def classify(f0: float | None, text: str = "", ip_f0=IP_F0_DEFAULT, other_f0=OTHER_F0_DEFAULT) -> tuple[str, str]:
    """Return (verdict, reason).  Prompt text wins over pitch; pitch decides ip/other."""
    if text and PROMPT_RE.search(text):
        return "prompt", "提示语/导演话术：" + PROMPT_RE.search(text).group(0)
    if f0 is None:
        return "unknown", "无有效基频（静音或噪声）"
    if ip_f0[0] <= f0 <= ip_f0[1]:
        return "ip", f"基频 {f0} Hz 在 IP 范围 {ip_f0[0]:.0f}-{ip_f0[1]:.0f}"
    if other_f0[0] <= f0 <= other_f0[1]:
        return "other", f"基频 {f0} Hz 在非 IP 范围 {other_f0[0]:.0f}-{other_f0[1]:.0f}（领读/拍摄者）"
    return "unknown", f"基频 {f0} Hz 落在两段阈值之间，需人工确认"


def classify_window(x: np.ndarray, a: float, b: float, text: str = "", sr: int = SR,
                    ip_f0=IP_F0_DEFAULT, other_f0=OTHER_F0_DEFAULT) -> dict:
    seg = x[max(0, int(a * sr)):max(0, int(b * sr))]
    st = f0_stats(seg, sr)
    verdict, reason = classify(st["f0"], text, ip_f0, other_f0)
    return {"start": round(float(a), 3), "end": round(float(b), 3), "dur": round(float(b - a), 3),
            "f0": st["f0"], "f0_lo": st["lo"], "f0_hi": st["hi"], "voiced": st["n"],
            "verdict": verdict, "reason": reason, "text": text}


def read_segments(path: Path) -> list[dict]:
    raw = path.read_text(encoding="utf-8-sig")
    if path.suffix.lower() == ".srt":
        cues = []
        for block in re.split(r"\n\s*\n", raw.replace("\r\n", "\n").strip()):
            lines = [l for l in block.splitlines() if l.strip()]
            if not lines:
                continue
            idx = 1 if lines[0].strip().isdigit() else 0
            m = re.match(r"(\d+):(\d+):(\d+)[,.](\d+)\s*-->\s*(\d+):(\d+):(\d+)[,.](\d+)", lines[idx])
            if not m:
                continue
            g = list(map(int, m.groups()))
            a = g[0] * 3600 + g[1] * 60 + g[2] + g[3] / 1000
            b = g[4] * 3600 + g[5] * 60 + g[6] + g[7] / 1000
            cues.append({"start": a, "end": b, "text": " ".join(lines[idx + 1:]).strip()})
        return cues
    data = json.loads(raw)
    if isinstance(data, dict):
        data = data.get("segments") or data.get("items") or data.get("lines") or []
    out = []
    for s in data:
        if not isinstance(s, dict):
            continue
        a = s.get("start", s.get("s", s.get("ss")))
        b = s.get("end", s.get("e", s.get("ee")))
        if a is None or b is None:
            continue
        out.append({"start": float(a), "end": float(b), "text": str(s.get("text", "")).strip(),
                    "speaker": s.get("speaker")})
    return out


def run_segments(source: Path, segments: list[dict], ip_f0, other_f0) -> dict:
    audio = decode(source)
    items = []
    for i, s in enumerate(segments):
        it = classify_window(audio, s["start"], s["end"], s.get("text", ""), ip_f0=ip_f0, other_f0=other_f0)
        it["index"] = i
        if s.get("speaker") is not None:
            it["asr_speaker"] = s["speaker"]
        items.append(it)
    summary = {k: sum(1 for x in items if x["verdict"] == k) for k in ("ip", "other", "prompt", "unknown")}
    return {"version": "bishengyun-ip-guard-v1", "source": str(source), "ip_f0": list(ip_f0),
            "other_f0": list(other_f0), "summary": summary, "items": items}


def run_edl(base: Path, edl_path: Path, ip_f0, other_f0) -> dict:
    data = json.loads(edl_path.read_text(encoding="utf-8-sig"))
    entries = data.get("edl", [])
    cache: dict[str, np.ndarray] = {}
    items = []
    for i, e in enumerate(entries):
        fn = e.get("file") or e.get("source")
        src = Path(fn) if Path(fn).is_absolute() else base / fn
        if not src.is_file():
            items.append({"index": i, "file": fn, "start": e.get("ss"), "end": e.get("ee"),
                          "verdict": "unknown", "reason": f"找不到源文件 {src}", "text": e.get("text", "")})
            continue
        if str(src) not in cache:
            cache[str(src)] = decode(src)
        it = classify_window(cache[str(src)], float(e["ss"]), float(e["ee"]), str(e.get("text", "")),
                             ip_f0=ip_f0, other_f0=other_f0)
        it.update({"index": i, "file": Path(fn).name})
        items.append(it)
    summary = {k: sum(1 for x in items if x["verdict"] == k) for k in ("ip", "other", "prompt", "unknown")}
    bad = [x for x in items if x["verdict"] in ("other", "prompt")]
    return {"version": "bishengyun-ip-guard-v1", "mode": "edl", "ip_f0": list(ip_f0), "other_f0": list(other_f0),
            "summary": summary, "ok": not bad, "bad": [x["index"] for x in bad], "items": items}


def main():
    ap = argparse.ArgumentParser(description="只保留 IP 本人：按基频与提示语识别领读/拍摄提示 / 其他说话人")
    ap.add_argument("--source", type=Path, help="原始视频（单文件模式）")
    ap.add_argument("--segments", type=Path, help="ASR 分段 JSON（[{start,end,text}]）或 SRT")
    ap.add_argument("--edl", type=Path, help="剪后 EDL（rough-cut-edl.json），逐条检查 ss-ee 段是否 IP")
    ap.add_argument("--base", type=Path, help="EDL 源文件所在目录（默认 EDL 所在目录）")
    ap.add_argument("--ip-f0", nargs=2, type=float, default=list(IP_F0_DEFAULT), metavar=("LOW", "HIGH"),
                    help="IP 本人基频范围（默认 85 195，男声）")
    ap.add_argument("--other-f0", nargs=2, type=float, default=list(OTHER_F0_DEFAULT), metavar=("LOW", "HIGH"),
                    help="非 IP（领读/拍摄者）基频范围（默认 195 330）")
    ap.add_argument("--json", type=Path, help="写出报告 JSON")
    ap.add_argument("--strict", action="store_true", help="有 other/prompt/unknown 段即 exit 1")
    a = ap.parse_args()
    ip_f0, other_f0 = tuple(a.ip_f0), tuple(a.other_f0)

    if a.edl:
        base = a.base or a.edl.parent
        rec = run_edl(base, a.edl, ip_f0, other_f0)
    elif a.source and a.segments:
        segs = read_segments(a.segments)
        if not segs:
            sys.exit("分段为空或无法解析")
        rec = run_segments(a.source, segs, ip_f0, other_f0)
    else:
        sys.exit("需要 --source 与 --segments，或 --edl [--base]")

    for x in rec["items"]:
        tag = {"ip": "IP   ", "other": "领读 ", "prompt": "提示 ", "unknown": "未知 "}[x["verdict"]]
        f0 = f"{x['f0']:.0f}Hz" if x.get("f0") else "  -  "
        print(f"{tag} {x['start']:7.2f}-{x['end']:7.2f} f0={f0:>6} | {x.get('text','')[:30]}")
    s = rec["summary"]
    print(f"SUMMARY ip={s['ip']} other={s['other']} prompt={s['prompt']} unknown={s['unknown']}")
    if a.json:
        a.json.parent.mkdir(parents=True, exist_ok=True)
        a.json.write_text(json.dumps(rec, ensure_ascii=False, indent=2), encoding="utf-8")
    if a.edl:
        if rec["ok"]:
            print("IP_GUARD_OK")
        else:
            print(f"IP_GUARD_FAIL 非 IP 段: {rec['bad']}")
            sys.exit(1)
    elif a.strict and (s["other"] or s["prompt"] or s["unknown"]):
        sys.exit(1)


if __name__ == "__main__":
    if not sys.stdout.isatty():
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    try:
        main()
    except (OSError, ValueError, KeyError, IndexError) as exc:
        sys.exit(f"ip_guard 未完成：{exc}")
