"""Non-destructive, reviewed talking-head cuts; all times use the source clock."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import subprocess
import sys
import tempfile
from fractions import Fraction
from pathlib import Path


def run(*args):
    proc = subprocess.run(args, capture_output=True, encoding="utf-8", errors="replace")
    if proc.returncode:
        raise ValueError(proc.stderr[-1200:] or f"{args[0]} failed")
    return proc


def probe(src):
    data = json.loads(run("ffprobe", "-v", "error", "-of", "json", "-show_entries",
                          "stream=codec_type,duration,start_time,avg_frame_rate,r_frame_rate:"
                          "stream_disposition=attached_pic:format=duration", str(src)).stdout)
    streams = data.get("streams", [])
    video = next((s for s in streams if s["codec_type"] == "video"
                  and not s.get("disposition", {}).get("attached_pic")), None)
    if not video:
        raise ValueError("未找到可用的视频轨")
    audio = [s for s in streams if s["codec_type"] == "audio"]
    if len(audio) > 1:
        raise ValueError("存在多条音轨，请先确认并选择主音轨制作工作副本")
    duration = float(video.get("duration") or data["format"]["duration"])
    fps = video.get("r_frame_rate", "0/0")
    average = video.get("avg_frame_rate", "0/0")
    if fps in ("0/0", "0/1") or (average not in ("0/0", "0/1") and
                                  Fraction(fps) > 1.25 * Fraction(average)):
        fps = average
    if not math.isfinite(duration) or duration <= 0 or not 1 <= Fraction(fps) <= 240:
        raise ValueError("时长或帧率异常，请先检查源片")
    if audio:
        audio = audio[0]
        offset = float(audio.get("start_time", 0)) - float(video.get("start_time", 0))
        if abs(offset) > 0.055 or abs(float(audio.get("duration", duration)) - duration) > 0.25:
            raise ValueError("音视频轴偏移明显，请先校准后再粗剪")
    return duration, fps, bool(audio)


def stamp(src):
    stat = src.stat()
    return [stat.st_size, stat.st_mtime_ns]


TIME = r"(\d{1,3}):([0-5]\d):([0-5]\d)[,.](\d{3})"
RANGE = re.compile(TIME + r"[ \t]*-->[ \t]*" + TIME + r"(?:[ \t].*)?")


def seconds(fields):
    h, m, s, ms = map(int, fields)
    return h * 3600 + m * 60 + s + ms / 1000


def read_cues(src, duration):
    if not src:
        return [], None
    raw = src.read_bytes()
    blocks = re.split(r"\n[ \t]*\n+", raw.decode("utf-8-sig").replace("\r\n", "\n").strip())
    cues = []
    for idx, block in enumerate(blocks, 1):
        lines = block.strip().splitlines()
        if lines and lines[0].strip().isdigit():
            lines = lines[1:]
        m = RANGE.fullmatch(lines[0].strip()) if lines else None
        text = "\n".join(lines[1:]).strip()
        if not m or not text or "-->" in text:
            raise ValueError(f"SRT 第 {idx} 条无法解析，请用 UTF-8 完整导出")
        start, end = seconds(m.groups()[:4]), seconds(m.groups()[4:])
        if end <= start or start >= duration or end > duration + .1 or (cues and start < cues[-1]["end"]):
            raise ValueError(f"SRT 第 {idx} 条重叠、超长或与原片时轴不符")
        cues.append(dict(cue=idx, start=start, end=min(duration, end), text=text))
    return cues, hashlib.sha256(raw).hexdigest()


def silence(src, duration):
    log = run("ffmpeg", "-nostdin", "-nostats", "-hide_banner", "-i", str(src),
              "-map", "0:a:0", "-af", "asetpts=PTS-STARTPTS,silencedetect=noise=-42dB:d=0.95",
              "-f", "null", "-").stderr
    result = []
    start = None
    for kind, val in re.findall(r"silence_(start|end):\s*([0-9.eE+-]+)", log):
        if kind == "start":
            start = max(0., float(val))
        elif start is not None:
            result.append((start, min(duration, float(val))))
            start = None
    return result


def norm(text):
    return re.sub(r"\W+", "", text).casefold()


def hooks(cues):
    # Editorial suggestions only. Never invent words or move the selected sentence automatically.
    suggestions = []
    for c in cues:
        text = c["text"].replace("\n", "")
        if not (4 <= len(norm(text)) and c["end"] - c["start"] <= 3):
            continue
        reasons = [label for label, pattern in (
            ("经营痛点", r"返工|催单|改稿|利润|毛利|亏|加班|压价|赔钱|不赚钱|离不开|太忙|客诉|没客|熬夜|回款|成本"),
            ("图文门店", r"图文|广告店|店长|喷绘|标识|名片|印刷|排版|覆膜|写真|门店|店老板"),
            ("提问", r"为什么|怎么|几次|多少|谁来|[？?]|吗$"),
            ("具体数字", r"\d+|[一二三四五六七八九十]+[家单个次天]"))
            if re.search(pattern, text)]
        if reasons:
            score = len(reasons) + 2 * ("经营痛点" in reasons)
            suggestions.append(dict(**c, score=score, reasons=reasons))
    seen, best = set(), []
    for c in sorted(suggestions, key=lambda item: -item["score"]):
        key = norm(c["text"])
        if key not in seen:
            seen.add(key)
            best.append(c)
    return best[:3]


def propose(cues, quiet):
    cuts = []
    for left, right in zip(cues, cues[1:]):
        gap = right["start"] - left["end"]
        if gap < .95:
            continue
        for a, b in quiet:
            x, y = max(a, left["end"]), min(b, right["start"])
            if y - x >= .95:
                cuts.append(dict(kind="silence", start=round(x + .20, 3), end=round(y - .20, 3),
                                 between=[left["cue"], right["cue"]], enabled=gap <= 4.0))
    for i, c in enumerate(cues):
        key = norm(c["text"])
        if key in {"嗯", "呃", "额", "嗯嗯", "啊", "呃呃"} and c["end"] - c["start"] <= 1.2:
            cuts.append(dict(**c, kind="filler", enabled=False))
        elif (len(key) >= 4 and i + 1 < len(cues) and norm(cues[i + 1]["text"]) == key
              and cues[i + 1]["start"] - c["end"] <= 2.5):
            cuts.append(dict(**c, kind="repeat", enabled=False))
    return sorted(cuts, key=lambda item: item["start"])


def as_json(value):
    return json.dumps(value, ensure_ascii=False, indent=2) + "\n"


def plan(args, dest):
    video = args.source.resolve(strict=True)
    srt = args.srt.resolve(strict=True) if args.srt else None
    duration, fps, audio = probe(video)
    cues, digest = read_cues(srt, duration)
    quiet = silence(video, duration) if audio else []
    warnings = []
    if not audio:
        warnings.append("无音轨，无法确认停顿")
    if not cues:
        warnings.append("没有字幕，仅列出静音区间。语义判断和自动删减已关闭")
    if cues and (duration - cues[-1]["end"] > max(6, duration * .20)
                 or cues[0]["start"] > max(6, duration * .20)):
        warnings.append("首尾存在较长无字幕区间，可能是转写截断，请核对字幕覆盖范围")
    cue_seconds = sum(c["end"] - c["start"] for c in cues)
    silent_cues = sum(max(0, min(b, c["end"]) - max(a, c["start"])) for a, b in quiet for c in cues)
    if cue_seconds and silent_cues > .45 * cue_seconds:
        warnings.append("字幕与静音大面积重合，请核实是否为同一录制版本")
    cuts = propose(cues, quiet)
    if warnings:
        for cut in cuts:
            cut["enabled"] = False
    data = dict(version=1, source=str(video), stamp=stamp(video), duration=duration,
                fps=fps, audio=audio, srt=str(srt) if srt else None, srt_sha256=digest,
                warnings=warnings, warnings_reviewed=False, hooks=hooks(cues), silence=quiet, cuts=cuts)
    with dest.open("x", encoding="utf-8") as out:
        out.write(as_json(data))
    print(dest)
    for note in warnings:
        print(note)
    print(f"开头候选 {len(data['hooks'])} 条，建议剪切 {len(cuts)} 处，默认启用 {sum(c['enabled'] for c in cuts)} 处")


def fmt(t):
    ms = round(t * 1000)
    return f"{ms // 3600000:02}:{ms // 60000 % 60:02}:{ms // 1000 % 60:02},{ms % 1000:03}"


def checked_cuts(records, cues, duration, fps, src, audio):
    frame = float(1 / Fraction(fps))
    removed, ranges = set(), []
    quiet = None
    for cut in records:
        if not isinstance(cut.get("enabled"), bool):
            raise ValueError("enabled 只能为 true 或 false")
        if not cut["enabled"]:
            continue
        a, b = float(cut["start"]), float(cut["end"])
        if not 0 <= a < b <= duration or b - a < frame:
            raise ValueError("剪切区间超出时轴或不足一帧")
        if cut["kind"] == "silence":
            if not audio or not cues or any(c["start"] < b and c["end"] > a for c in cues):
                raise ValueError("静音剪切与口播重合或缺少音频、字幕")
            if quiet is None:
                quiet = silence(src, duration)
            if not any(x + .08 <= a and b <= y - .08 for x, y in quiet):
                raise ValueError("静音剪切未通过音轨复查，需保留呼吸余量")
        elif cut["kind"] in ("repeat", "filler", "take"):
            index = int(cut["cue"])
            if not 1 <= index <= len(cues):
                raise ValueError("删句编号无效")
            cue = cues[index - 1]
            if (a, b) != (cue["start"], cue["end"]):
                raise ValueError("删句必须与原字幕完整边界一致")
            removed.add(index)
        else:
            raise ValueError("未知的剪切类型")
        # Snap inwards so retained adjacent words cannot be clipped.
        start = math.ceil(a / frame - 1e-7) * frame
        end = math.floor(b / frame + 1e-7) * frame
        if end <= start:
            raise ValueError("剪切区间过短")
        ranges.append((start, end))
    kept, cursor = [], 0.
    for a, b in sorted(ranges):
        if a < cursor - 1e-6:
            raise ValueError("剪切区间重叠")
        if a > cursor + 1e-6:
            kept.append((cursor, a))
        cursor = b
    if cursor < duration - 1e-6:
        kept.append((cursor, duration))
    if sum(y - x for x, y in kept) < .35 * duration or (cues and len(removed) >= len(cues)):
        raise ValueError("删减过多，请重新核对字幕与剪切计划")
    return kept, removed


def retime(cues, kept, removed):
    def shift(t):
        return sum(max(0, min(t, b) - a) for a, b in kept)
    lines = []
    for c in cues:
        if c["cue"] in removed:
            continue
        a, b = shift(c["start"]), shift(c["end"])
        if fmt(a) == fmt(b):
            raise ValueError("重排后出现空字幕")
        lines.append(f"{len(lines) + 1}\n{fmt(a)} --> {fmt(b)}\n{c['text']}\n")
    return "\n".join(lines)


def render(src, target, kept, audio, fps):
    graph, tracks = [], []
    n = len(kept)
    video_labels = "".join(f"[vin{i}]" for i in range(n))
    graph.append(f"[0:V:0]setpts=PTS-STARTPTS,fps={fps},pad=ceil(iw/2)*2:ceil(ih/2)*2,"
                 f"split={n}{video_labels}")
    if audio:
        audio_labels = "".join(f"[ain{i}]" for i in range(n))
        graph.append(f"[0:a:0]aresample=async=1:first_pts=0,asplit={n}{audio_labels}")
    for i, (a, b) in enumerate(kept):
        graph.append(f"[vin{i}]trim=start_frame={round(a*float(Fraction(fps)))}:end_frame={round(b*float(Fraction(fps)))},setpts=PTS-STARTPTS[v{i}]")
        tracks.append(f"[v{i}]")
        if audio:
            edge = min(.012, (b - a) / 4)
            fades = f",afade=t=in:st=0:d={edge:.6f}" if a else ""
            if i < len(kept) - 1:
                fades += f",afade=t=out:st={b-a-edge:.8f}:d={edge:.6f}"
            graph.append(f"[ain{i}]atrim=start={a:.9f}:end={b:.9f},"
                         f"asetpts=PTS-STARTPTS{fades}[a{i}]")
            tracks.append(f"[a{i}]")
    graph.append("".join(tracks) + f"concat=n={len(kept)}:v=1:a={int(audio)}[v]" + ("[a]" if audio else ""))
    filters = ";".join(graph)
    graph_args = ["-filter_complex", filters]
    if len(filters) > 20000:
        script = target.parent / "filters.txt"
        script.write_text(filters, encoding="ascii")
        help_text = run("ffmpeg", "-hide_banner", "-h", "full").stdout
        flag = "-filter_complex_script" if "-filter_complex_script " in help_text else "-/filter_complex"
        graph_args = [flag, str(script)]
    codec = ["-map", "[a]", "-c:a", "aac", "-b:a", "192k"] if audio else ["-an"]
    run("ffmpeg", "-nostdin", "-loglevel", "error", "-n", "-i", str(src),
        *graph_args, "-map", "[v]", *codec,
        "-c:v", "libx264", "-preset", "fast", "-crf", "16", "-pix_fmt", "yuv420p",
        "-r", fps, "-movflags", "+faststart", str(target))


def apply(args, dest):
    data = json.loads(dest.read_text(encoding="utf-8-sig"))
    src = Path(data["source"]).resolve(strict=True)
    if data["version"] != 1 or stamp(src) != data["stamp"]:
        raise ValueError("原片或计划版本已变化，请重新规划")
    duration, fps, audio = probe(src)
    cues, digest = read_cues(Path(data["srt"]) if data["srt"] else None, duration)
    if digest != data["srt_sha256"]:
        raise ValueError("字幕已修改，请重新规划，避免误删")
    if data.get("warnings") and any(c.get("enabled") for c in data["cuts"]) and not data.get("warnings_reviewed") is True:
        raise ValueError("请先核对 warnings，确认时轴和画面后再设置 warnings_reviewed 为 true")
    kept, removed = checked_cuts(data["cuts"], cues, duration, fps, src, audio)
    expected = sum(b - a for a, b in kept)
    names = ["rough-cut.mp4", "rough-cut-edl.json"]
    axis=dest.parent/"word-timeline.json"
    if axis.is_file(): names.append("rough-cut-words.json")
    if cues:
        names.insert(2,"rough-cut.srt")
    if any((dest.parent / n).exists() for n in names):
        raise ValueError("已有粗剪结果，请使用新项目目录，保留当前版本")
    with tempfile.TemporaryDirectory(prefix="rough-", dir=dest.parent) as tmp:
        tmp = Path(tmp)
        film = tmp / names[0]
        if cues:
            (tmp / names[2]).write_text(retime(cues, kept, removed), encoding="utf-8")
        if axis.is_file():
            words=json.loads(axis.read_text(encoding="utf-8-sig"))
            if isinstance(words,dict):words=words["words"]
            def shifted(ms):
                return round(1000*sum(max(0,min(ms/1000,b)-a) for a,b in kept))
            rows=[]
            for w in words:
                a,b=shifted(w["startMs"]),shifted(w["endMs"])
                if b>a:rows.append(dict(w,startMs=a,endMs=b))
            (tmp/"rough-cut-words.json").write_text(as_json(rows),encoding="utf8")
        render(src, film, kept, audio, fps)
        actual, out_rate, out_audio = probe(film)
        if abs(actual - expected) > max(.085, float(2 / Fraction(fps))) or out_audio != audio:
            raise ValueError("输出时长或音轨检查异常，未交付")
        if cues:
            read_cues(tmp / names[2], actual)
        edl = dict(source=str(src), original_duration=duration, output_duration=actual,
                   audio=out_audio, fps=out_rate, kept=kept, removed_cues=sorted(removed),
                   cuts=[c for c in data["cuts"] if c["enabled"]])
        (tmp / names[1]).write_text(as_json(edl), encoding="utf-8")
        for n in reversed(names):
            (tmp / n).rename(dest.parent / n)
    print(f"{dest.parent / names[0]}  {duration:.3f}s → {actual:.3f}s")


def main():
    parser = argparse.ArgumentParser(description="口播粗剪建议与审核执行，原视频保持不变")
    sub = parser.add_subparsers(dest="action", required=True)
    p = sub.add_parser("plan", help="分析停顿、疑似重复与原声开头")
    p.add_argument("project", type=Path)
    p.add_argument("source", type=Path)
    p.add_argument("--srt", type=Path)
    p = sub.add_parser("apply", help="执行审核后的计划")
    p.add_argument("project", type=Path)
    p.add_argument("--approve", required=True, action="store_true", help="已确认所有 enabled 区间")
    args = parser.parse_args()
    root = args.project.resolve()
    edit = root / "edit"
    if edit.resolve().parent != root or edit.is_symlink():
        raise ValueError("edit 必须是独立项目的真实目录")
    edit.mkdir(parents=True, exist_ok=True)
    dest = edit / "rough-plan.json"
    if args.action == "plan":
        plan(args, dest)
    else:
        apply(args, dest)


if __name__ == "__main__":
    if not sys.stdout.isatty():
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, ArithmeticError, AttributeError) as exc:
        sys.exit(f"粗剪未完成：{exc}")
