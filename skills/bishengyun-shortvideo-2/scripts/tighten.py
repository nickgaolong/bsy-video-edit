"""Remove dead air: shorten pauses longer than --max-pause in a talking-head master and retime SRT.

Long empty gaps make a short video feel stalled.  Silence is detected with ffmpeg silencedetect,
every silence longer than --max-pause is cut down to --keep seconds (half kept before, half after),
video is re-encoded frame-accurately and the subtitle timings are shifted to the new timeline.

Usage:
  python scripts/tighten.py --src 剪后.mp4 --out 剪后_紧致.mp4 --srt 剪后.srt --srt-out 剪后_紧致.srt
"""
from __future__ import annotations

import argparse
import json
import math
import re
import subprocess
import sys
from fractions import Fraction
from pathlib import Path


def run(*args):
    p = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if p.returncode:
        raise ValueError((p.stderr or "")[-1200:] or f"{args[0]} failed")
    return p


def probe(path: Path) -> dict:
    out = run("ffprobe", "-v", "error", "-of", "json", "-show_entries",
              "stream=codec_type,width,height,r_frame_rate,avg_frame_rate,duration:format=duration", str(path)).stdout
    data = json.loads(out)
    v = next(s for s in data["streams"] if s["codec_type"] == "video")
    a = next((s for s in data["streams"] if s["codec_type"] == "audio"), None)
    fps_s = v.get("r_frame_rate", "30/1")
    if fps_s in ("0/0", "0/1"):
        fps_s = v.get("avg_frame_rate", "30/1")
    fps = float(Fraction(fps_s))
    dur = float(data["format"].get("duration") or v.get("duration"))
    return {"duration": dur, "fps": fps, "width": int(v["width"]), "height": int(v["height"]),
            "audio": a is not None}


def detect_silence(src: Path, noise_db: float = -32.0, min_d: float = 0.35) -> list[tuple[float, float]]:
    log = run("ffmpeg", "-nostdin", "-nostats", "-hide_banner", "-i", str(src), "-map", "0:a:0",
              "-af", f"asetpts=PTS-STARTPTS,silencedetect=noise={noise_db}dB:d={min_d}", "-f", "null", "-").stderr
    res, start = [], None
    for kind, val in re.findall(r"silence_(start|end):\s*([0-9.eE+-]+)", log):
        if kind == "start":
            start = max(0.0, float(val))
        elif start is not None:
            res.append((start, max(start, float(val))))
            start = None
    return res


def parse_protect(text: str | None) -> list[tuple[float, float]]:
    """Parse --protect "12.3,45.6-47.0,80" -> [(12.3,12.3),(45.6,47.0),(80.0,80.0)]."""
    out = []
    for part in (text or "").replace("，", ",").split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            a, b = part.split("-", 1)
            out.append((float(a), float(b)))
        else:
            out.append((float(part), float(part)))
    return out


def _is_protected(a: float, b: float, protect: list[tuple[float, float]] | None) -> bool:
    for pa, pb in protect or []:
        if a - 0.10 <= pb + 0.05 and b + 0.10 >= pa - 0.05:  # pause overlaps the protected span (small slack)
            return True
    return False


def plan_cuts(duration: float, silences: list[tuple[float, float]], max_pause: float = 0.38,
              keep: float = 0.28, edge: float = 0.0,
              protect: list[tuple[float, float]] | None = None,
              drop: list[tuple[float, float]] | None = None) -> tuple[list[tuple[float, float]], list[tuple[float, float]]]:
    """Return (kept_ranges, removed_ranges).  A pause > max_pause is shortened to `keep` seconds.
    Pauses overlapping `protect` (source seconds; a blessing/punchline you want to keep breathing) are left alone."""
    cuts = []
    for a, b in silences:
        if max_pause <= 0 or b - a <= max_pause:  # 3.8.1: max_pause<=0 = 不压停顿，只剪 drop 区间
            continue
        if _is_protected(a, b, protect):
            continue
        if a <= 0.02:  # leading silence
            c0, c1 = 0.0, max(0.0, b - max(keep, 0.22))
        elif b >= duration - 0.02:  # trailing silence
            c0, c1 = min(duration, a + max(keep, 0.22)), duration
        else:
            c0 = a + keep / 2.0 + edge
            c1 = b - keep / 2.0 - edge
        if c1 - c0 > 0.05:
            cuts.append((round(c0, 3), round(c1, 3)))
    # 3.8.1: 额外剪除区间（咳嗽/清嗓/口误等，复核确认后传入），原样并入切点
    for a, b in drop or []:
        a, b = max(0.0, float(a)), min(duration, float(b))
        if b - a > 0.03:
            cuts.append((round(a, 3), round(b, 3)))
    cuts.sort()
    merged = []
    for a, b in cuts:
        if merged and a <= merged[-1][1] + 0.01:
            merged[-1] = (merged[-1][0], max(merged[-1][1], b))
        else:
            merged.append((a, b))
    kept, cur = [], 0.0
    for a, b in merged:
        if a - cur > 0.02:
            kept.append((round(cur, 3), round(a, 3)))
        cur = b
    if duration - cur > 0.02:
        kept.append((round(cur, 3), round(duration, 3)))
    return kept, merged


def remap_time(t: float, kept: list[tuple[float, float]]) -> float:
    return sum(max(0.0, min(t, b) - a) for a, b in kept)


TIME = re.compile(r"(\d+):(\d+):(\d+)[,.](\d+)")


def _sec(m) -> float:
    return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + int(m.group(3)) + int(m.group(4).ljust(3, "0")[:3]) / 1000


def fmt(sec: float) -> str:
    ms = int(round(max(0.0, sec) * 1000))
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def parse_srt(text: str) -> list[dict]:
    cues = []
    for block in re.split(r"\n\s*\n", text.replace("\r\n", "\n").strip()):
        ls = [l for l in block.splitlines() if l.strip()]
        if not ls:
            continue
        i = 1 if ls[0].strip().isdigit() else 0
        m = re.match(r"(\d+:\d+:\d+[,.]\d+)\s*-->\s*(\d+:\d+:\d+[,.]\d+)", ls[i].strip())
        if not m:
            continue
        a = _sec(TIME.match(m.group(1)))
        b = _sec(TIME.match(m.group(2)))
        body = "\n".join(ls[i + 1:]).strip()
        cues.append({"start": a, "end": b, "text": body})
    return cues


def retime_srt(cues: list[dict], kept: list[tuple[float, float]], duration: float) -> str:
    lines = []
    for c in cues:
        a, b = remap_time(c["start"], kept), remap_time(c["end"], kept)
        if b - a < 0.02:
            continue
        a = min(a, max(0.0, duration - 0.02))
        b = min(max(b, a + 0.05), duration)
        lines.append(f"{len(lines) + 1}\n{fmt(a)} --> {fmt(b)}\n{c['text']}\n")
    return "\n".join(lines)


def render_kept(src: Path, out: Path, kept: list[tuple[float, float]], info: dict, crf: int = 16) -> None:
    fps = info["fps"]
    n = len(kept)
    parts, labels = [], []
    parts.append(f"[0:v]fps={fps},split={n}" + "".join(f"[vin{i}]" for i in range(n)) + ";")
    if info["audio"]:
        parts.append(f"[0:a:0]aresample=async=1:first_pts=0,asplit={n}" + "".join(f"[ain{i}]" for i in range(n)) + ";")
    for i, (a, b) in enumerate(kept):
        f0 = int(round(a * fps))
        f1 = int(round(b * fps))
        parts.append(f"[vin{i}]trim=start_frame={f0}:end_frame={f1},setpts=PTS-STARTPTS[v{i}];")
        labels.append(f"[v{i}]")
        if info["audio"]:
            # 3.8.2: 每段首尾 8ms 淡入淡出 —— 硬剪口（tighten 压停顿 / cut-noise 剪咳嗽）不再有咔哒爆音
            dur = max(0.0, b - a)
            fd = min(0.008, dur / 4.0)
            fo = max(0.0, dur - fd)
            parts.append(f"[ain{i}]atrim=start={a:.6f}:end={b:.6f},asetpts=PTS-STARTPTS,"
                         f"afade=t=in:st=0:d={fd:.4f},afade=t=out:st={fo:.4f}:d={fd:.4f}[a{i}];")
            labels.append(f"[a{i}]")
    parts.append("".join(labels) + f"concat=n={n}:v=1:a={int(info['audio'])}[v]" + ("[a]" if info["audio"] else ""))
    graph = "".join(parts)
    cmd = ["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-i", str(src), "-filter_complex", graph, "-map", "[v]"]
    if info["audio"]:
        cmd += ["-map", "[a]", "-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-ac", "2"]
    else:
        cmd += ["-an"]
    cmd += ["-c:v", "libx264", "-preset", "veryfast", "-crf", str(crf), "-pix_fmt", "yuv420p",
            "-r", str(fps), "-movflags", "+faststart", str(out)]
    run(*cmd)


def tighten(src: Path, out: Path, *, srt: Path | None = None, srt_out: Path | None = None,
            max_pause: float = 0.38, keep: float = 0.28, noise_db: float = -32.0,
            report: Path | None = None, crf: int = 16,
            protect: list[tuple[float, float]] | None = None,
            drop: list[tuple[float, float]] | None = None) -> dict:
    src, out = Path(src), Path(out)
    info = probe(src)
    if not info["audio"]:
        raise ValueError("母版没有音轨，无法检测停顿")
    sil = detect_silence(src, noise_db, min_d=max(0.22, max_pause * 0.55))
    n_protect = sum(1 for a, b in sil if b - a > max_pause and _is_protected(a, b, protect))
    kept, removed = plan_cuts(info["duration"], sil, max_pause=max_pause, keep=keep, protect=protect, drop=drop)
    if not removed:
        # nothing to cut: copy through
        if src.resolve() != out.resolve():
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-c", "copy", str(out)], check=True)
        new_dur = info["duration"]
    else:
        render_kept(src, out, kept, info, crf=crf)
        new_dur = probe(out)["duration"]
    rec = {"version": "bishengyun-tighten-v1", "src": str(src), "out": str(out),
           "max_pause_s": max_pause, "keep_s": keep, "noise_db": noise_db,
           "before_s": round(info["duration"], 3), "after_s": round(new_dur, 3),
           "saved_s": round(info["duration"] - new_dur, 3),
           "removed": [[a, b] for a, b in removed], "kept": [[a, b] for a, b in kept],
           "protect": [[a, b] for a, b in (protect or [])], "protected_skipped": n_protect,
           "drop": [[round(float(a), 3), round(float(b), 3)] for a, b in (drop or [])]}
    if srt and srt_out:
        cues = parse_srt(Path(srt).read_text(encoding="utf-8-sig"))
        Path(srt_out).write_text(retime_srt(cues, kept, new_dur), encoding="utf-8")
        rec["srt_in"] = str(srt)
        rec["srt_out"] = str(srt_out)
        rec["cues"] = len(cues)
    if report:
        Path(report).parent.mkdir(parents=True, exist_ok=True)
        Path(report).write_text(json.dumps(rec, ensure_ascii=False, indent=2), encoding="utf-8")
    return rec


def main():
    ap = argparse.ArgumentParser(description="压缩口播母版里的长停顿并重排字幕")
    ap.add_argument("--src", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--srt", type=Path)
    ap.add_argument("--srt-out", type=Path)
    ap.add_argument("--max-pause", type=float, default=0.38, help="超过该秒数的停顿才处理")
    ap.add_argument("--keep", type=float, default=0.28, help="处理后保留的停顿秒数")
    ap.add_argument("--noise-db", type=float, default=-32.0)
    ap.add_argument("--report", type=Path)
    ap.add_argument("--crf", type=int, default=16)
    ap.add_argument("--protect", default=None, help="不压这些时间处的停顿（包袱/煽情留气口）：\"12.3,45.6-47.0\"（源视频秒）")
    ap.add_argument("--drop", default=None, help="额外整段剪除（咳嗽/清嗓/口误，复核后给）：\"15.42-15.59\"（源视频秒）")
    a = ap.parse_args()
    if bool(a.srt) != bool(a.srt_out):
        sys.exit("--srt 与 --srt-out 需同时给出")
    rec = tighten(a.src, a.out, srt=a.srt, srt_out=a.srt_out, max_pause=a.max_pause,
                  keep=a.keep, noise_db=a.noise_db, report=a.report, crf=a.crf,
                  protect=parse_protect(a.protect), drop=parse_protect(a.drop))
    print(f"TIGHTEN_OK {rec['before_s']:.2f}s -> {rec['after_s']:.2f}s (saved {rec['saved_s']:.2f}s, cuts {len(rec['removed'])})"
          + (f" protected={rec['protected_skipped']}" if rec.get("protected_skipped") else ""))


if __name__ == "__main__":
    if not sys.stdout.isatty():
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    try:
        main()
    except (OSError, ValueError, KeyError, IndexError) as exc:
        sys.exit(f"tighten 未完成：{exc}")
