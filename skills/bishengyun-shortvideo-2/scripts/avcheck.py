"""成片自检（3.6.0，借鉴 koubou-video-edit 的 check.py）：解码错误 / 黑场定格（只记录）/ 响度 / 音画同步。

音画同步用互相关：把成片音轨和母版音轨都降到 2 kHz 单声道，取几个 1 秒窗口，在 ±200 ms 内找
互相关峰值的偏移。偏移超过 1 帧（30fps → 33.3ms）就算不同步——点发布前发现比发完才发现强。
适用边界：语音/噪声这类非周期音频可靠；纯音、单一持续音（合成测试片）互相关有周期歧义，会报假偏移。

CLI:
  python scripts/avcheck.py --out final/成片.mp4 --master edit/rough_cut_v3.mp4 [--fps 30] [--json qa/avcheck.json]
退出码 0 = 无问题，1 = 有问题（写进 report）。
"""
from __future__ import annotations

import argparse
import array
import json
import re
import subprocess
import sys
from pathlib import Path

SR = 2000  # 相关性用 2 kHz 足够（语音包络为主），纯标准库跑得动


def _run(cmd):
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")


def decode(media: Path, sr: int = SR) -> array.array:
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(media), "-map", "0:a:0", "-ac", "1", "-ar", str(sr),
                          "-f", "s16le", "-"], capture_output=True, check=True).stdout
    a = array.array("h")
    a.frombytes(raw[: len(raw) // 2 * 2])
    return a


def _rms(a, i, n):
    s = 0.0
    for v in a[i:i + n]:
        s += float(v) * float(v)
    return (s / max(1, n)) ** 0.5


def sync_offset(master: array.array, out: array.array, sr: int = SR, win: float = 1.0,
                max_lag: float = 0.2) -> dict:
    n = int(win * sr)
    L = int(max_lag * sr)
    dur = min(len(master), len(out))
    rows = []
    for frac in (0.10, 0.35, 0.60, 0.82):
        c = int(dur * frac)
        a = c - n // 2
        if a - L < 0 or a + n + L > len(out) or a + n + L > len(master):
            continue
        seg_o = out[a:a + n]
        best, best_lag = None, 0
        for lag in range(-L, L + 1):
            base = a + lag
            m = master[base:base + n]
            s = 0
            for i in range(n):
                s += seg_o[i] * m[i]
            if best is None or s > best:
                best, best_lag = s, lag
        rows.append({"t": round(a / sr, 2), "lag_ms": round(best_lag * 1000.0 / sr, 1)})
    return {"windows": rows}


def loudness(path: Path) -> dict:
    log = _run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-af", "ebur128=peak=true", "-f", "null", "-"]).stderr
    tail = log[log.rfind("Summary"):] if "Summary" in log else log
    def grab(key):
        m = re.search(re.escape(key) + r"\s+(-?[\d.]+)", tail)
        return float(m.group(1)) if m else None
    return {"integrated_lufs": grab("I:"), "lra": grab("LRA:"), "true_peak_dbfs": grab("Peak:")}


def check(out: Path, master: Path | None, fps: float = 30.0) -> dict:
    out = Path(out)
    if not out.is_file():
        raise SystemExit(f"没有这个文件：{out}")
    rep: dict = {"version": "bishengyun-avcheck-v1", "out": out.name, "fps": fps}
    issues: list[str] = []

    r = _run(["ffmpeg", "-v", "error", "-i", str(out), "-f", "null", "-"])
    err = (r.stderr or "").strip()
    rep["decode_errors"] = err[:400]
    if err:
        issues.append("解码报错：" + err[:200])

    log = _run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(out), "-vf",
                "blackdetect=d=0.10:pix_th=0.06,freezedetect=n=0.0006:d=0.6", "-an", "-f", "null", "-"]).stderr or ""
    rep["black"] = re.findall(r"black_start:([0-9.]+) black_end:([0-9.]+)", log)
    rep["freeze"] = re.findall(r"freeze_(?:start|duration): ([0-9.]+)", log)
    rep["black_freeze_note"] = "info only（奶油纸底/深色接管会被 detect 误伤，不作为门禁）"

    rep["loudness"] = loudness(out)
    if rep["loudness"]["true_peak_dbfs"] is not None and rep["loudness"]["true_peak_dbfs"] > 0:
        issues.append("真峰值过 0 dBFS，会破音")

    if master and Path(master).is_file():
        mo, ma = decode(Path(master)), decode(out)
        so = sync_offset(ma, mo)
        rep["sync"] = so
        tol = 1000.0 / fps
        bad = [w for w in so["windows"] if abs(w["lag_ms"]) > tol]
        rep["sync_tolerance_ms"] = round(tol, 1)
        if bad:
            issues.append("音画偏移超过 1 帧：" + "，".join(f"{w['t']}s 偏 {w['lag_ms']:+.1f}ms" for w in bad))
        elif not so["windows"]:
            issues.append("母版/成片音频太短，音画同步没测成")
    rep["issues"] = issues
    rep["ok"] = not issues
    return rep


def main():
    ap = argparse.ArgumentParser(description="成片自检：解码错误 / 响度 / 音画同步（互相关）")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--master", type=Path, help="母版（用于音画同步比对；不给就跳过）")
    ap.add_argument("--fps", type=float, default=30.0)
    ap.add_argument("--json", type=Path)
    a = ap.parse_args()
    rep = check(a.out, a.master, a.fps)
    if a.json:
        a.json.parent.mkdir(parents=True, exist_ok=True)
        a.json.write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
    print("解码报错：", rep["decode_errors"][:120] or "无")
    ld = rep["loudness"]
    print(f"响度 {ld['integrated_lufs']} LUFS，起伏 {ld['lra']} LU，真峰值 {ld['true_peak_dbfs']} dBFS")
    if "sync" in rep:
        for w in rep["sync"]["windows"]:
            print(f"  {w['t']:.2f}s：声音偏 {w['lag_ms']:+.1f} ms")
        print(f"  容差 ±{rep['sync_tolerance_ms']} ms（1 帧 @ {rep['fps']:g}fps）")
    print("黑场：", len(rep["black"]), "处  定格：", len(rep["freeze"]), "处（仅记录）")
    for it in rep["issues"]:
        print("  [!] " + it)
    print("AVCHECK_OK" if rep["ok"] else "AVCHECK_FAIL")
    sys.exit(0 if rep["ok"] else 1)


if __name__ == "__main__":
    if not sys.stdout.isatty():
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main()
