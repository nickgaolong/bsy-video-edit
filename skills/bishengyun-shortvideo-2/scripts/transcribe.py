"""Offline Chinese word timestamps and subtitles for a local speaking clip."""
from __future__ import annotations

import argparse
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys
import unicodedata

# Use a vocabulary prompt, never rewrite the returned speech as brand claims.
TERMS = ("毕昇云", "图文快印", "图文广告", "喷绘", "写真机", "UV平板打印机",
         "覆膜", "胶装", "装订", "刀模", "排版", "出血位", "打样", "色差",
         "返工", "交付", "客单价", "复购率", "毛利率", "门店", "店长", "获客")
PROTECT = re.compile("|".join(map(re.escape, TERMS)) +
                     r"|[0-9]+(?:[.,][0-9]+)*(?:%|％|万|元|天|家|张|份|台|年)?|[A-Za-z]+", re.I)


def local(value):
    if value.startswith(("//", "\\\\")) or "://" in value:
        raise ValueError("仅接受本地路径")
    path = Path(value).resolve()
    if str(path).startswith(("\\\\", "//")):
        raise ValueError("仅接受本地路径")
    return path


def audio(path):
    """Decode only the local source, without network protocols or nested playlists."""
    cmd = ["ffmpeg", "-v", "error", "-nostdin", "-protocol_whitelist", "file,pipe",
           "-i", str(path), "-map", "0:a:0", "-vn", "-ac", "1", "-ar", "16000",
           "-f", "s16le", "pipe:1"]
    data = subprocess.run(cmd, capture_output=True)
    if data.returncode or not data.stdout:
        raise ValueError("未能读取第一条音轨，请检查音视频文件及 FFmpeg")
    import numpy as np
    return np.frombuffer(data.stdout, dtype="<i2").astype("float32") / 32768.0


def recognize(path, model_dir):
    # Require tokenizer.json because faster-whisper otherwise has a Hub fallback.
    needed = ("model.bin", "config.json", "tokenizer.json")
    if not model_dir or not model_dir.is_dir():
        raise ValueError("需用 --model 指向本机已有的多语种 faster-whisper 模型目录")
    for name in needed:
        if not (model_dir / name).is_file():
            raise ValueError(f"模型中缺少 {name}，请换用完整的本地 CTranslate2 模型目录")
    os.environ.update(HF_HUB_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1", TRANSFORMERS_OFFLINE="1")
    try:
        from faster_whisper import WhisperModel
    except ImportError as exc:
        raise ValueError("缺少可用的 faster-whisper，请在已配置此模块的 Python 环境中运行") from exc
    samples = audio(path)
    model = WhisperModel(str(model_dir), local_files_only=True, device="cpu", compute_type="int8")
    segments, _ = model.transcribe(samples, language="zh", task="transcribe",
                                   initial_prompt="、".join(TERMS) + "。",
                                   word_timestamps=True, vad_filter=True, beam_size=5)
    return word_rows(segments, round(len(samples) / 16))


def word_rows(segments, length_ms):
    """Use only model word boundaries. Join ambiguous zero-width tokens, never interpolate."""
    rows, pending = [], ""
    for seg in segments:
        if seg.text.strip() and not seg.words:
            raise ValueError("模型缺少词级时间，请检查模型与原声")
        for w in seg.words or []:
            text = w.word.replace("\n", " ").replace("\r", " ")
            if not text.strip():
                continue
            if not math.isfinite(w.start) or not math.isfinite(w.end) or w.end < w.start:
                raise ValueError("词级时间无效")
            a, b = max(0, round(w.start * 1000)), min(round(w.end * 1000), length_ms)
            if a > length_ms + 100 or b < 0:
                raise ValueError("词级时间超出音轨")
            if b <= a:
                if rows and rows[-1]["endMs"] >= a - 100:
                    rows[-1]["text"] += text
                else:
                    pending += text
                continue
            if rows and a < rows[-1]["endMs"]:
                if a < rows[-1]["startMs"]:
                    raise ValueError("模型产生倒序词级时间，请校对字幕")
                rows[-1]["endMs"] = max(rows[-1]["endMs"], b)
                rows[-1]["text"] += pending + text
            else:
                rows.append(dict(text=pending + text, startMs=a, endMs=b))
            pending = ""
    if not rows or pending:
        raise ValueError("没有获得完整的有效语音时间戳，请检查源片")
    return rows


def width(text):
    return sum(1 if unicodedata.east_asian_width(c) in "WF" else .55 for c in text)


def split_cues(words, limit=14):
    """Split on pauses, punctuation or word edges, avoiding broken terms and numbers."""
    units = [w["text"].strip() for w in words]
    blocked = set()
    for match in PROTECT.finditer("".join(units)):
        blocked.update(range(match.start() + 1, match.end()))
    ends, pos = [], 0
    for i, unit in enumerate(units):
        pos += len(unit)
        if i + 1 == len(words) or words[i+1]["startMs"] - words[i]["endMs"] > 450:
            ends.append((i + 1, 3))
        elif pos not in blocked and not re.match(r"^[，。！：？、…,.?!]", units[i+1]):
            ends.append((i + 1, 2 if unit[-1] in "。！？!?" else
                         1 if unit[-1] in "，,、：；" else 0))

    cues, start, left = [], 0, 0
    while start < len(words):
        best = soft = None
        for idx in range(left, len(ends)):
            end, priority = ends[idx]
            text = "".join(w["text"] for w in words[start:end]).strip()
            elapsed = words[end-1]["endMs"] - words[start]["startMs"]
            end_of_phrase = priority > 0 and width(text) <= limit + 2
            if best and ((width(text) > limit and not end_of_phrase) or elapsed > 4100):
                best = soft or best
                break
            best = (end, text, idx + 1)
            if priority == 3 or (priority == 2 and elapsed >= 700):
                break
            if priority and width(text) >= limit * .5 and elapsed >= 700:
                soft = best
            if priority and width(text) >= limit * .8 and elapsed >= 700:
                break
        end, text, left = best
        cues.append((words[start]["startMs"], words[end-1]["endMs"], text))
        start = end
    return cues


def stamp(ms):
    secs, ms = divmod(ms, 1000)
    mins, secs = divmod(secs, 60)
    hours, mins = divmod(mins, 60)
    return f"{hours:02}:{mins:02}:{secs:02},{ms:03}"


def run(args):
    source, project = local(args.source), local(args.project)
    if not source.is_file():
        raise ValueError(f"找不到本地源片 {source}")
    edit = project / "edit"
    if edit.resolve() != edit:
        raise ValueError("edit 必须是项目内的本地目录")
    srt, timeline = edit / "local.srt", edit / "word-timeline.json"
    if srt.exists() or timeline.exists():
        raise FileExistsError("已存在 local.srt 或 word-timeline.json，请沿用已有字幕或另建项目")
    rows = recognize(source, local(args.model) if args.model else None)
    cues = split_cues(rows)
    data = "\n".join(f"{idx}\n{stamp(a)} --> {stamp(b)}\n{text}\n"
                     for idx, (a, b, text) in enumerate(cues, 1))
    edit.mkdir(parents=True, exist_ok=True)
    created = []
    try:
        for dest, content in [(timeline, json.dumps(rows, ensure_ascii=False, indent=2)), (srt, data)]:
            with dest.open("x", encoding="utf-8") as f:
                created.append(dest)
                f.write(content)
    except OSError:
        for dest in created:
            dest.unlink(missing_ok=True)
        raise
    print(f"已生成 {len(cues)} 条字幕和 {len(rows)} 个词级时间记录，请复核品牌、金额、数字和切点。")
    print(srt, timeline, sep="\n")


def main():
    parser = argparse.ArgumentParser(description="中文口播离线转写，仅从本地读取现有模型")
    parser.add_argument("project", help="项目路径")
    parser.add_argument("source", help="单条主音轨的本地音视频文件")
    parser.add_argument("--model", help="已有的多语种 CTranslate2 模型目录")
    args = parser.parse_args()
    try:
        run(args)
    except Exception as exc:
        print("本地转写未完成。", exc, file=sys.stderr)
        print("可以跳过转写，将与源片匹配的 UTF-8 字幕路径传给剪辑步骤，例如 --srt \"D:\\素材\\口播.srt\"。", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
