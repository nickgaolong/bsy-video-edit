"""Offline Chinese word timestamps and subtitles for a local speaking clip.

3.8.0 识别力升级（起因：第 3 期原片 2.58–4.42s 的一句口误「为什么同样是 AI 设计出来的」Whisper 完全没听出来，
粗剪把它当静音留下 → 成片第一句重复）：
  1. 模型自动选：--model 不填或 auto 时，从 BSY_ASR_MODELS / D:/BSY-Video/05_运行时/models 里挑最大的多语种
     faster-whisper（跳过 turbo 英文单语变体 —— 实测 vocabulary.txt 仅 15 字节，中文不可用）。
  2. 防复读：condition_on_previous_text=False + 温度回退 [0,.2,.4]，输出再做连续 n-gram 去重（dedupe_loops）。
  3. 术语/台词提示：--glossary（默认取工程 edit/lines.txt）同时喂 initial_prompt 与 hotwords，人名/产品词/行业词更准。
  4. 漏听补刀（rescue）：先用能量找出「有连续人声」的段，和词轴对比；没被词轴覆盖的 ≥0.4s 片段，
     单独切片再解码一次（带前文 prompt，不切 VAD），补回词轴 —— 解决「整句没识别」。
  5. 报告 edit/asr_report.json：模型、词数、补回片段、复读删除、仍未听出的片段；有漏听会逐条打印告警。
"""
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
         "返工", "交付", "客单价", "复购率", "毛利率", "门店", "店长", "获客",
         "AI设计", "矢量", "转曲", "位图", "分层", "OCR", "PSD", "乱码", "效果图")
PROTECT = re.compile("|".join(map(re.escape, TERMS)) +
                     r"|[0-9]+(?:[.,][0-9]+)*(?:%|％|万|元|天|家|张|份|台|年)?|[A-Za-z]+", re.I)
SR = 16000
HOP = 0.01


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


def _model_ok(d: Path) -> bool:
    if not d.is_dir() or not all((d / n).is_file() for n in ("model.bin", "config.json", "tokenizer.json")):
        return False
    if "turbo" in d.name.lower():
        return False  # faster-whisper-large-v3-turbo 实测是英文单语 80-mel 变体，中文出乱码
    vocab = d / "vocabulary.txt"
    if vocab.is_file() and vocab.stat().st_size < 10000:
        return False
    return True


def resolve_model(arg):
    """--model 给目录就用它；给 auto / 不填时挑本机最大的多语种 faster-whisper 模型。"""
    if arg and str(arg).lower() != "auto":
        p = local(str(arg))
        if not _model_ok(p):
            raise ValueError("模型目录不完整或不是多语种 faster-whisper：%s" % p)
        return p
    roots = []
    env = os.environ.get("BSY_ASR_MODELS", "")
    roots += [Path(x) for x in env.split(os.pathsep) if x]
    roots += [Path("D:/BSY-Video/05_运行时/models"), Path(__file__).resolve().parent.parent / "models",
              Path.cwd() / "models"]
    found, seen = [], set()
    for r in roots:
        try:
            if not r.is_dir():
                continue
            for d in r.iterdir():
                if _model_ok(d) and d.resolve() not in seen:
                    seen.add(d.resolve())
                    found.append(((d / "model.bin").stat().st_size, d))
        except OSError:
            continue
    if not found:
        raise ValueError("没找到可用的本地 faster-whisper 多语种模型；用 --model 指定目录，或设 BSY_ASR_MODELS")
    found.sort(key=lambda x: -x[0])
    return found[0][1]


def _decode(model, samples, prompt=None, hotwords=None, vad=True, beam=5):
    kw = dict(language="zh", task="transcribe", word_timestamps=True, beam_size=beam,
              condition_on_previous_text=False, no_speech_threshold=0.6,
              compression_ratio_threshold=2.4, temperature=[0.0, 0.2, 0.4],
              initial_prompt=prompt, hotwords=hotwords)
    if vad:
        kw["vad_filter"] = True
        kw["vad_parameters"] = dict(min_silence_duration_ms=300, speech_pad_ms=250)
    else:
        kw["vad_filter"] = False
    segments, _info = model.transcribe(samples, **kw)
    return list(segments)


def speech_spans(samples, sr=SR, hop=HOP, merge_gap=0.28, min_dur=0.10):
    """能量口径的「在说话」段（numpy，10ms 帧 RMS > 底噪+12dB）。"""
    import numpy as np
    step = int(hop * sr)
    n = len(samples) // step
    if n <= 0:
        return []
    fr = samples[:n * step].reshape(n, step).astype("float64")
    db = 20 * np.log10(np.sqrt((fr * fr).mean(axis=1)) + 1e-9)
    floor = float(np.percentile(db, 20))
    thr = max(-46.0, floor + 12.0)
    spans, run = [], None
    for i, v in enumerate(db):
        if v > thr:
            if run is None:
                run = [i * hop, (i + 1) * hop]
            else:
                run[1] = (i + 1) * hop
        elif run is not None and (i + 1) * hop - run[1] > merge_gap:
            spans.append(run)
            run = None
    if run is not None:
        spans.append(run)
    merged = []
    for a, b in spans:
        if merged and a - merged[-1][1] <= merge_gap:
            merged[-1][1] = max(merged[-1][1], b)
        else:
            merged.append([a, b])
    return [(a, b) for a, b in merged if b - a >= min_dur]


def uncovered(spans, rows, pad=0.25, min_dur=0.40):
    """能量人声里，词轴没覆盖（前后各留 pad 秒余量）的片段。"""
    cover = [(r["startMs"] / 1000.0 - pad, r["endMs"] / 1000.0 + pad) for r in rows]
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
                out.append((p, q))
    out.sort()
    return out


def merge_rows(rows, length_ms):
    rows = sorted(rows, key=lambda r: (r["startMs"], r["endMs"]))
    out = []
    for r in rows:
        a, b = max(0, int(r["startMs"])), min(length_ms, int(r["endMs"]))
        if b <= a:
            continue
        if out and a < out[-1]["endMs"]:
            if a < out[-1]["startMs"]:
                continue
            out[-1]["endMs"] = max(out[-1]["endMs"], b)
            if out[-1]["text"] != r["text"]:
                out[-1]["text"] += r["text"]
        else:
            out.append(dict(text=r["text"], startMs=a, endMs=b))
    return out


def _norm_token(t):
    return "".join(ch for ch in t.lower() if ch.isalnum())


def dedupe_loops(rows, max_n=8):
    """删掉 Whisper 循环复读：连续重复出现的 n 个词（n>=2）只留第一遍。"""
    toks = [_norm_token(r["text"]) for r in rows]
    keep = [True] * len(rows)
    removed, i = 0, 0
    while i < len(rows):
        hit = 0
        for n in range(1, max_n + 1):
            if n == 1:
                # 同一个词连读 ≥3 次才算复读（正常口播会说两遍「对 对」）
                if i + 3 <= len(rows) and toks[i] and toks[i] == toks[i + 1] == toks[i + 2]:
                    hit = 1
                    break
            elif i + 2 * n <= len(rows) and toks[i:i + n] == toks[i + n:i + 2 * n] and all(toks[i:i + n]):
                hit = n
                break
        if hit:
            j = i + hit
            while j + hit <= len(rows) and toks[j:j + hit] == toks[i:i + hit]:
                for k in range(j, j + hit):
                    keep[k] = False
                removed += hit
                j += hit
            i = j
        else:
            i += 1
    if not removed:
        return rows, 0
    return [r for r, k in zip(rows, keep) if k], removed


def recognize(path, model_dir, glossary=None):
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
    length_ms = round(len(samples) / 16)
    model = WhisperModel(str(model_dir), local_files_only=True, device="cpu", compute_type="int8")
    prompt = "、".join(TERMS) + "。"
    hot = None
    if glossary:
        # 只把术语/台词当 hotwords 关键词（≤160 字），不塞进 initial_prompt：
        # 实测把整段台词写进 prompt 会让 small 模型把它当上文照抄 → 复读「还是一张…」并漏掉片头。
        words = [w for w in re.split(r"[\s，。、,;；:：|/]+", glossary) if 2 <= len(w) <= 12]
        if words:
            hot = " ".join(words[:24])[:160]
    segments = _decode(model, samples, prompt=prompt, hotwords=hot, vad=True)
    rows = word_rows(segments, length_ms)
    report = {"version": "bishengyun-asr-v2", "model": model_dir.name, "glossary": bool(glossary),
              "words_raw": len(rows), "rescued": [], "loops_removed": 0}
    # ---- 漏听补刀：能量有连续人声但词轴没覆盖 → 单独再听一遍 ----
    spans = speech_spans(samples)
    missing = uncovered(spans, rows, min_dur=0.40)
    if missing:
        extra = []
        for a, b in missing[:6]:
            ctx = "".join(r["text"] for r in rows if r["endMs"] / 1000.0 <= a + 0.05)[-40:]
            sl = samples[max(0, int(a * SR)):min(len(samples), int(b * SR))]
            if len(sl) < SR // 5:
                continue
            try:
                segs = _decode(model, sl, prompt=(ctx or prompt), hotwords=hot, vad=False)
            except Exception:
                continue
            got = []
            for seg in segs:
                if (getattr(seg, "no_speech_prob", 0) or 0) > 0.75 or (getattr(seg, "avg_logprob", 0) or 0) < -1.2:
                    continue
                for w in seg.words or []:
                    t = (w.word or "").replace("\n", " ").strip()
                    if not t or not math.isfinite(w.start) or not math.isfinite(w.end) or w.end <= w.start:
                        continue
                    x, y = int(round((a + w.start) * 1000)), int(round((a + w.end) * 1000))
                    if x < 0 or y > length_ms + 60 or y <= x:
                        continue
                    mid = (x + y) / 2000.0
                    if mid < a - 0.05 or mid > b + 0.05:
                        continue
                    if any(not (y <= r["startMs"] + 60 or x >= r["endMs"] - 60) for r in rows):
                        continue
                    got.append(dict(text=t, startMs=x, endMs=y))
            if got:
                got.sort(key=lambda r: r["startMs"])
                extra += got
                report["rescued"].append({"start": round(a, 2), "end": round(b, 2),
                                          "text": "".join(g["text"] for g in got)})
        if extra:
            rows = merge_rows(rows + extra, length_ms)
    rows, removed = dedupe_loops(rows)
    report["loops_removed"] = removed
    report["words"] = len(rows)
    left = uncovered(spans, rows, min_dur=0.40)
    report["still_unheard"] = [{"start": round(a, 2), "end": round(b, 2), "dur": round(b - a, 2)} for a, b in left]
    return rows, report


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


def _glossary_text(project, arg):
    if arg:
        p = local(arg)
        if p.is_file():
            return p.read_text(encoding="utf-8-sig")
    lines = project / "edit/lines.txt"
    if lines.is_file():
        return lines.read_text(encoding="utf-8-sig")
    return None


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
    model_dir = resolve_model(getattr(args, "model", None))
    glossary = _glossary_text(project, getattr(args, "glossary", None))
    rows, report = recognize(source, model_dir, glossary=glossary)
    cues = split_cues(rows)
    data = "\n".join(f"{idx}\n{stamp(a)} --> {stamp(b)}\n{text}\n"
                     for idx, (a, b, text) in enumerate(cues, 1))
    edit.mkdir(parents=True, exist_ok=True)
    created = []
    try:
        for dest, content in [(timeline, json.dumps(rows, ensure_ascii=False, indent=2)), (srt, data),
                              (edit / "asr_report.json", json.dumps(report, ensure_ascii=False, indent=1))]:
            with dest.open("x", encoding="utf-8") as f:
                created.append(dest)
                f.write(content)
    except OSError:
        for dest in created:
            dest.unlink(missing_ok=True)
        raise
    print(f"模型 {report['model']}：{len(rows)} 个词级时间 → {len(cues)} 条字幕；补回漏听 {len(report['rescued'])} 段，"
          f"删复读 {report['loops_removed']} 词")
    for r in report["rescued"]:
        print(f"  [补听] {r['start']:.2f}–{r['end']:.2f}s  {r['text']}")
    for r in report["still_unheard"]:
        print(f"  [!] {r['start']:.2f}–{r['end']:.2f}s 有 {r['dur']:.2f} 秒人声但没听出字，去听一遍（可能是口误/杂声）")
    print("请复核品牌、金额、数字和切点。")
    print(srt, timeline, sep="\n")


def main():
    parser = argparse.ArgumentParser(description="中文口播离线转写，仅从本地读取现有模型")
    parser.add_argument("project", help="项目路径")
    parser.add_argument("source", help="单条主音轨的本地音视频文件")
    parser.add_argument("--model", default="auto", help="faster-whisper 模型目录；不填 auto 自动挑本机最大的多语种模型")
    parser.add_argument("--glossary", help="术语/台词文件（默认自动读工程 edit/lines.txt）")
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
