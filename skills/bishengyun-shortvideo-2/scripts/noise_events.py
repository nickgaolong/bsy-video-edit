"""3.8.1 口播杂声审计：找出夹在话里的咳嗽 / 清嗓 / 吸鼻子 / 咂嘴等「非语音爆发」。

背景：第 3 期成片 15.4s 处高总「但是(咳)你贪啊」手捂嘴咳了一声 —— 音量只有 -32dBFS、
时长 0.15s，比停顿检测阈值高、比正常字音低，`tighten` 的停顿检测和 `asr_audit` 的人声检测
都放过它。听感上却是「话里夹了一声咳」。

判定（20ms 帧 / 10ms 步长）：
  · 不是浊音（自相关周期性 voi < 0.50）—— 人声元音/浊辅音 voi 通常 0.6~0.9
  · 噪声型（200–6000Hz 谱平坦度 flat >= 0.38）—— 爆破/擦音也有，但通常 < 0.10s
  · 够响（rms >= floor + 16dB）
  · 持续 >= 0.12s（连续 ≥ 6 帧，允许 20ms 空洞）—— 普通声母/韵尾都在 0.10s 内
  · 频谱重心 800–5000Hz（排除低频哼声与超高频齿音）
→ 命中即候选；持续 >= 0.14s 且平均平坦度 >= 0.42 记为 cough（咳嗽/清嗓），否则 noise（杂声/吸气）。

用法：
  python noise_events.py --media 工程/edit/rough_cut_v3.mp4 --json 工程/qa/noise_events.json
  python noise_events.py --media ... --drop   # 打印建议剪除区间 "a-b,c-d"（喂 tighten --drop）
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

SR = 16000


def _feat(x, sr=SR, win_s=0.020, hop_s=0.010):
    import numpy as np
    win = int(win_s * sr)
    hop = int(hop_s * sr)
    n = max(0, (len(x) - win) // hop)
    db = np.empty(n, dtype="float32")
    voi = np.empty(n, dtype="float32")
    flat = np.empty(n, dtype="float32")
    cen = np.empty(n, dtype="float32")
    hann = np.hanning(win).astype("float32")
    fr = np.fft.rfftfreq(win, 1.0 / sr)
    band = (fr >= 200) & (fr <= 6000)
    lo, hi = int(sr / 400), int(sr / 60)
    for i in range(n):
        seg = x[i * hop:i * hop + win]
        db[i] = 20 * np.log10(np.sqrt(np.mean(seg * seg)) + 1e-9)
        s = seg - seg.mean()
        ac = np.correlate(s, s, "full")[win - 1:]
        ac = ac / (ac[0] + 1e-12)
        voi[i] = float(ac[lo:hi].max())
        F = np.abs(np.fft.rfft(s * hann)) + 1e-12
        flat[i] = float(np.exp(np.mean(np.log(F[band]))) / np.mean(F[band]))
        cen[i] = float((F * fr).sum() / F.sum())
    return db, voi, flat, cen, hop_s


def detect(x, sr=SR, floor_db=None, min_dur=0.12, max_dur=1.0):
    import numpy as np
    db, voi, flat, cen, hop = _feat(x, sr)
    if len(db) == 0:
        return {"floor_dbfs": -60.0, "events": []}
    floor = float(np.percentile(db, 10)) if floor_db is None else floor_db
    cand = (db >= floor + 16) & (voi < 0.50) & (flat >= 0.38) & (cen >= 800) & (cen <= 5000)
    events, s, last = [], None, None
    n = len(cand)
    for i in range(n + 1):
        v = bool(cand[i]) if i < n else False
        if v:
            if s is None:
                s = i
            last = i
        elif s is not None and (i - last) > 2:  # 允许 20ms 空洞
            a, b = s * hop, (last + 1) * hop
            s = last = None
            d = b - a
            if d < min_dur or d > max_dur:
                continue
            sl = slice(s, last + 1) if False else slice(int(round(a / hop)), int(round(b / hop)))
            mflat, mvoi, mcen = float(flat[sl].mean()), float(voi[sl].mean()), float(cen[sl].mean())
            pk = float(db[sl].max())
            kind = "cough" if (d >= 0.14 and mflat >= 0.42 and mvoi <= 0.45) else "noise"
            events.append(dict(kind=kind, start=round(a, 2), end=round(b, 2), dur=round(d, 2),
                               peak_dbfs=round(pk, 1), mean_voi=round(mvoi, 2),
                               mean_flat=round(mflat, 2), mean_cen=round(mcen)))
    events.sort(key=lambda e: -e["peak_dbfs"])
    return {"floor_dbfs": round(floor, 1), "events": events}


def cut_ranges(events, pad_in=0.02, pad_out=0.03):
    """把事件扩一点边，返回 [(a,b)]（升序、合并）。"""
    out = []
    for e in sorted(events, key=lambda e: e["start"]):
        a, b = max(0.0, e["start"] - pad_in), e["end"] + pad_out
        if out and a <= out[-1][1] + 0.02:
            out[-1] = (out[-1][0], max(out[-1][1], b))
        else:
            out.append((a, b))
    return [(round(a, 3), round(b, 3)) for a, b in out]


def make_sheet(media, events, out, cols=6, fps=30, thumb_w=150):
    """把每个候选事件的前/中/后 3 帧拼成一张联系表（纯 ffmpeg，无 cv2 依赖），人工/AI 一眼确认是不是咳嗽。"""
    import math, subprocess
    ev = sorted(events, key=lambda e: e["start"])
    if not ev:
        return None
    idx = []
    for e in ev:
        for tt in (e["start"] - 0.08, (e["start"] + e["end"]) / 2.0, e["end"] + 0.08):
            idx.append(max(0, int(round(tt * fps))))
    sel = "+".join("eq(n\\,%d)" % i for i in idx)
    rows = int(math.ceil(len(idx) / cols))
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    vf = "select='%s',scale=%d:-2,tile=%dx%d" % (sel, thumb_w, cols, rows)
    cmd = ["ffmpeg", "-v", "error", "-y", "-i", str(media), "-vf", vf, "-frames:v", "1", "-q:v", "3", str(out)]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return out if r.returncode == 0 and out.exists() else None


def describe(e):
    zh = {"cough": "咳嗽/清嗓", "noise": "杂声"}.get(e["kind"], e["kind"])
    return (f"{e['start']:.2f}–{e['end']:.2f}s  {zh}  时长 {e['dur']:.2f}s  峰值 {e['peak_dbfs']:.1f}dB"
            f"  平坦度 {e['mean_flat']:.2f}  周期 {e['mean_voi']:.2f}")


def main():
    ap = argparse.ArgumentParser(description="口播杂声（咳嗽/清嗓）检测")
    ap.add_argument("--media", required=True)
    ap.add_argument("--json", default=None)
    ap.add_argument("--min-dur", type=float, default=0.12)
    ap.add_argument("--drop", action="store_true", help="打印建议剪除区间 a-b,c-d")
    ap.add_argument("--sheet", default=None, help="候选复核联系表输出 jpg（每处前/中/后 3 帧）")
    a = ap.parse_args()
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import transcribe as t
    x = t.audio(a.media)
    rec = detect(x, SR, min_dur=a.min_dur)
    rec["media"] = str(a.media)
    rec["version"] = "bishengyun-noise-events-v1"
    if a.json:
        Path(a.json).parent.mkdir(parents=True, exist_ok=True)
        Path(a.json).write_text(json.dumps(rec, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"NOISE_EVENTS {len(rec['events'])} 处（floor {rec['floor_dbfs']}dB）")
    for e in sorted(rec["events"], key=lambda e: e["start"]):
        print("  " + describe(e))
    if a.sheet:
        sp = make_sheet(a.media, rec["events"], a.sheet)
        print("SHEET " + (str(sp) if sp else "生成失败"))
    if a.drop:
        print("DROP " + ",".join(f"{x:.2f}-{y:.2f}" for x, y in cut_ranges(rec["events"])))


if __name__ == "__main__":
    if not sys.stdout.isatty():
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main()
