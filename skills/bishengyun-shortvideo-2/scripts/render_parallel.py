#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""bishengyun-shortvideo-2 / render_parallel.py

Fixed-format final render: split N frames into K segments, render segments in parallel
(Headless Edge + CDP via render_segments.mjs), concat with stream copy, mux master audio
by packet copy, verify frame/audio counts, write render_report.json.

Example:
  python render_parallel.py \
    --url "http://127.0.0.1:8110/index.html?hi=1" \
    --master edit/rough_cut_v3.mp4 \
    --out final/微信视频_成片_720x1272_v5.mp4 \
    --workers 4

Only Python stdlib is required.
"""
from core import sha,save,read,inputs,require
import argparse
import concurrent.futures as cf
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
VOID = re.compile(r"^\s*$")


def find_exe(name, extra=()):
    for cand in (shutil.which(name), *extra):
        if cand and Path(cand).exists():
            return str(cand)
    return name


def default_node():
    cands = []
    w = shutil.which("node")
    if w:
        cands.append(w)
    base = Path.home() / ".workbuddy" / "binaries" / "node" / "versions"
    if base.is_dir():
        for d in sorted(base.iterdir(), reverse=True):
            p = d / "node.exe"
            if p.exists():
                cands.append(str(p))
    return cands[0] if cands else "node"


def run(cmd, timeout=None):
    return subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                          encoding="utf-8", errors="replace", timeout=timeout)


def probe_json(ffprobe, path, streams="v:0", count=True):
    cmd = [ffprobe, "-v", "error", "-select_streams", streams, "-show_entries",
           "stream=codec_name,codec_type,width,height,r_frame_rate,nb_read_packets,duration,sample_rate,channels,bit_rate",
           "-of", "json"]
    if count:
        cmd.insert(1, "-count_packets")
    cmd.append(str(path))
    r = run(cmd)
    if r.returncode != 0:
        raise RuntimeError(f"ffprobe failed on {path}: {r.stderr.strip()[:400]}")
    data = json.loads(r.stdout or "{}")
    return (data.get("streams") or [{}])[0]


def frame_count(ffprobe, path):
    s = probe_json(ffprobe, path, "v:0")
    n = s.get("nb_read_packets")
    return int(n) if n not in (None, "N/A") else 0


def audio_count(ffprobe, path):
    s = probe_json(ffprobe, path, "a:0")
    n = s.get("nb_read_packets")
    return int(n) if n not in (None, "N/A") else 0


def human_gb(n):
    return round(n / (1024 ** 3), 2)


def _in_ranges(i, ranges):
    for a, b in ranges:
        if a <= i < b:
            return True
    return False


def footage_match(ffmpeg, final, master, seg_dir, fps=30.0, w=24, h=16, mad_thresh=6.0, exclude_ranges=()):
    """Compare final vs master on the face region (crop 600x450+60+300 -> w x h gray) for every frame.

    Detects the classic failure mode: overlay animations run, but the source video layer is frozen
    (e.g. <video> seek silently fails on a static server without HTTP Range support).
    Takeover segments legitimately cover the face region, so a small mismatch share is allowed.
    exclude_ranges: [(start_frame, end_frame), ...] full-screen B-roll windows (photo insert replaces
    the presenter on purpose) -> excluded from match_rate and still_runs.
    """
    n = w * h
    crops = {}
    for tag, path in (("final", final), ("master", master)):
        # Decode through RGB, then luma in Python. Comparing raw Y planes breaks when final (JPEG ->
        # yuvj420p full range) and master (yuv420p limited range, bt709) carry different range/colour tags.
        raw = seg_dir / f"_face_{tag}.rgb"
        r = run([ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-i", str(path), "-an",
                 "-vf", f"crop=600:450:60:300,scale={w}:{h},format=rgb24", "-f", "rawvideo", str(raw)])
        if r.returncode != 0:
            raise RuntimeError(f"footage_match crop failed: {r.stderr[:400]}")
        b = raw.read_bytes()
        frames = [b[i * n * 3:(i + 1) * n * 3] for i in range(len(b) // (n * 3))]
        crops[tag] = [[0.299 * f[k * 3] + 0.587 * f[k * 3 + 1] + 0.114 * f[k * 3 + 2] for k in range(n)] for f in frames]
        try:
            raw.unlink()
        except OSError:
            pass
    f, m = crops["final"], crops["master"]
    total = min(len(f), len(m))
    if total == 0:
        raise RuntimeError("footage_match: empty decode")
    mads = []
    for i in range(total):
        a, b = f[i], m[i]
        mads.append(sum(abs(x - y) for x, y in zip(a, b)) / n)
    # still runs inside final (consecutive face frames nearly identical)
    still_runs, run_start = [], None
    for i in range(1, total):
        a, b = f[i], f[i - 1]
        d = sum(abs(x - y) for x, y in zip(a, b)) / n
        if d < 0.35 and not _in_ranges(i,exclude_ranges):
            if run_start is None:
                run_start = i
        elif run_start is not None:
            if i - run_start >= int(fps * 1.5):
                still_runs.append([round(run_start / fps, 2), round(i / fps, 2)])
            run_start = None
    if run_start is not None and total - run_start >= int(fps * 1.5):
        still_runs.append([round(run_start / fps, 2), round(total / fps, 2)])
    kept = [v for i, v in enumerate(mads) if not _in_ranges(i, exclude_ranges)]
    matched = sum(1 for v in kept if v <= mad_thresh)
    n_kept = len(kept) or 1
    bad=[]
    run_start=None
    for i in range(total+1):
        if i<total and not _in_ranges(i,exclude_ranges) and mads[i]>mad_thresh:
            if run_start is None: run_start=i
        elif run_start is not None:
            bad.append([run_start,i])
            run_start=None
    return {
        "frames": total, "wrong_runs":bad,"checked":len(kept),"wrong_count":len(kept)-matched,
        "excluded_frames": total - len(kept),
        "match_rate": round(matched / n_kept, 4),
        "median_mad": round(sorted(kept)[len(kept) // 2], 3) if kept else 0.0,
        "worst_mad": round(max(kept), 3) if kept else 0.0,
        "still_runs": still_runs,
        "mad_thresh": mad_thresh,
    }


def _load_plan_windows(takeover_path, fps):
    """Takeover windows = node ids present in preview/takeover.json, timed by MOTION_PLAN.json (preview/..)."""
    p = Path(takeover_path).resolve()
    tc = json.loads(p.read_text(encoding="utf-8"))
    nodes_cfg = tc.get("nodes", {})
    plan_path = p.parent.parent / "MOTION_PLAN.json"
    if not plan_path.exists():
        raise RuntimeError(f"takeover windows need MOTION_PLAN.json at {plan_path}")
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    plan_nodes = plan["nodes"] if isinstance(plan,dict) else plan
    out = []
    for n in plan_nodes:
        nid = n.get("node_id") or n.get("id")
        if nid in nodes_cfg:
            s, e = float(n["start"]), float(n["end"])
            out.append({"node_id": nid, "layout": nodes_cfg[nid].get("layout", "rows"),
                        "start": round(s, 3), "end": round(e, 3),
                        "start_frame": int(round(s * fps)), "end_frame": int(round(e * fps))})
    require({w['node_id'] for w in out}==set(nodes_cfg),'接管节点未匹配')
    out.sort(key=lambda x: x["start_frame"])
    return out


def pip_alive_check(ffmpeg, final, seg_dir, windows, fps=30.0, crop=(527, 30, 166, 166), w=14, h=14,
                    diff_thresh=0.12, min_alive=0.55, min_std=5.0):
    """PIP survival inside takeover windows: the presenter must stay visible (not black/frozen) in the
    PIP region.  crop=(x,y,w,h): circle mode default 166x166 at (527,30) inside #pipRing (left 515 top 18 size 190);
    cream rounded mode passes the dest rect from build.json pip.dest."""
    n = w * h
    x0, y0, cw, ch = crop
    raw = seg_dir / "_pip_final.gray"
    r = run([ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-i", str(final), "-an",
             "-vf", f"crop={cw}:{ch}:{x0}:{y0},scale={w}:{h},format=gray", "-f", "rawvideo", str(raw)])
    if r.returncode != 0:
        raise RuntimeError(f"pip_alive crop failed: {r.stderr[:400]}")
    b = raw.read_bytes()
    frames = [b[i * n:(i + 1) * n] for i in range(len(b) // n)]
    try:
        raw.unlink()
    except OSError:
        pass
    out = []
    for wd in windows:
        a, e = wd["start_frame"], min(wd["end_frame"], len(frames))
        seg = frames[a:e]
        if len(seg) < 3:
            out.append({"node_id": wd["node_id"], "layout": wd["layout"], "frames": len(seg),
                        "ok": False, "note": "window too short"})
            continue
        stds, diffs = [], []
        for k, fr in enumerate(seg):
            m = sum(fr) / n
            stds.append((sum((v - m) ** 2 for v in fr) / n) ** 0.5)
            if k:
                diffs.append(sum(abs(x - y) for x, y in zip(fr, seg[k - 1])) / n)
        alive = sum(1 for d in diffs if d >= diff_thresh) / len(diffs)
        sd = sum(stds) / len(stds)
        diffs_sorted = sorted(diffs)
        out.append({"node_id": wd["node_id"], "layout": wd["layout"], "start": wd["start"], "end": wd["end"],
                    "frames": len(seg), "std_mean": round(sd, 2), "alive_ratio": round(alive, 3),
                    "diff_median": round(diffs_sorted[len(diffs_sorted) // 2], 3),
                    "ok": bool(alive >= min_alive and sd >= min_std)})
    return out


def pip_match(master, out, pip, total, seg_dir, fps=30.0, step=15, mad_thresh=18.0, w=36, h=52,
              skip_ranges=None, settle_s=1.15):
    """cream_editorial rounded-PIP mode: the presenter is a bottom-right rounded PIP for the whole video,
    so the face-region footage_match does not apply.  Compare final PIP rect vs master source region every
    `step` frames (master cx±hw/cy±hh vs final dest rect, inset 10px to skip the white ring, both -> w×h grey).
    Frames before the shrink settles (settle_s) and inside B-roll inserts are skipped: the PIP is legitimately
    not on screen there (0.30–1.02s shrink; B-roll covers the whole frame)."""
    import cv2 as cv, numpy as np
    cx, cy, r = round(pip["cx"]), round(pip["cy"]), round(pip["r"])
    hw, hh = int(round(0.80 * r)), int(round(1.15 * r))
    dx0, dy0, dw, dh = [int(round(v)) for v in pip["dest"][:4]]
    ins = 10
    sx0, sy0, sx1, sy1 = cx - hw, cy - hh, cx + hw, cy + hh
    # 3.8.3: 内缩按同一比例换算到两边（母版裁窗约 572×822、成片裁窗 216×310，像素尺度不同；
    # 旧版两边都减 10px → 两窗长宽比差 ~1.8%，PIP 明明对齐也判成不符，match_rate 被压到 0.86）
    rx, ry = (sx1 - sx0) / float(dw), (sy1 - sy0) / float(dh)
    sx0, sy0 = int(round(sx0 + ins * rx)), int(round(sy0 + ins * ry))
    sx1, sy1 = int(round(sx1 - ins * rx)), int(round(sy1 - ins * ry))
    tx0, ty0, tx1, ty1 = dx0 + ins, dy0 + ins, dx0 + dw - ins, dy0 + dh - ins
    v1, v2 = cv.VideoCapture(str(master)), cv.VideoCapture(str(out))
    mads, skipped = [], []
    try:
        for fi in range(step, max(step + 1, total - 1), step):
            t = fi / float(fps)
            if t < settle_s or any(float(a0) <= t <= float(b1) for a0, b1 in (skip_ranges or [])):
                skipped.append(fi)
                continue
            v1.set(cv.CAP_PROP_POS_FRAMES, fi)
            v2.set(cv.CAP_PROP_POS_FRAMES, fi)
            ok1, a = v1.read()
            ok2, b = v2.read()
            if not (ok1 and ok2):
                continue
            ga = cv.resize(cv.cvtColor(a[sy0:sy1, sx0:sx1], cv.COLOR_BGR2GRAY), (w, h), interpolation=cv.INTER_AREA)
            gb = cv.resize(cv.cvtColor(b[ty0:ty1, tx0:tx1], cv.COLOR_BGR2GRAY), (w, h), interpolation=cv.INTER_AREA)
            mads.append(float(np.mean(cv.absdiff(ga, gb))))
    finally:
        v1.release()
        v2.release()
    ms = sorted(mads) or [999.0]
    return {"mode": "rounded-pip", "frames": int(total), "sampled": len(mads), "mad_thresh": mad_thresh,
            "median_mad": round(ms[len(ms) // 2], 2), "worst_mad": round(ms[-1], 2),
            "match_rate": round(sum(1 for m in mads if m <= mad_thresh) / max(1, len(mads)), 4),
            "skipped_windows": [[round(float(a0), 2), round(float(b1), 2)] for a0, b1 in (skip_ranges or [])],
            "skipped_frames": len(skipped), "settle_s": settle_s}


def main():
    ap = argparse.ArgumentParser(description="Parallel segment render + concat + audio mux (fixed format V5)")
    ap.add_argument("--build-id",default="")
    ap.add_argument("--url", default="http://127.0.0.1:8110/index.html?hi=1", help="frozen render page URL")
    ap.add_argument("--master", required=True, help="audio/video master (rough cut) for audio packet copy")
    ap.add_argument("--out", required=True, help="final mp4 path")
    ap.add_argument("--frames-total", type=int, default=0, help="total frames; default = master frame count")
    ap.add_argument("--fps", type=float, default=30.0)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--seg-dir", default="", help="segment dir; default = <out dir>/<stem>_seg")
    ap.add_argument("--node", default="", help="node.exe path")
    ap.add_argument("--script", default=str(HERE / "render_segments.mjs"))
    ap.add_argument("--ffmpeg", default="")
    ap.add_argument("--ffprobe", default="")
    ap.add_argument("--crf", default="18")
    ap.add_argument("--preset", default="veryfast")
    ap.add_argument("--min-free-gb", type=float, default=1.0,
                    help="hard floor before render; 3 GB recommended (pass --skip-disk-check to bypass)")
    ap.add_argument("--skip-disk-check", action="store_true")
    ap.add_argument("--audio", default="",
                    help="V8: external mixed audio (e.g. final/audio/audio_mix.m4a); muxed by stream copy instead of master audio")
    ap.add_argument("--no-audio", action="store_true", help="smoke tests only: output video-only, no master mux")
    ap.add_argument("--seg-timeout", type=int, default=3600)
    ap.add_argument("--skip-footage-check", action="store_true",
                    help="skip the frozen-footage guard (final vs master face-region MAD)")
    ap.add_argument("--min-match-rate", type=float, default=0.85,
                    help="min share of frames whose face region matches master; takeover segments are excluded")
    ap.add_argument("--match-mad", type=float, default=6.0, help="mean abs diff (0-255) on 24x16 gray face crop")
    ap.add_argument("--broll-config", default="",
                    help="preview/broll.json; its start/end windows are excluded from footage_match (full-screen photo insert)")
    ap.add_argument("--takeover-config", default="",
                    help="preview/takeover.json; takeover windows (timed by MOTION_PLAN.json) are excluded from footage_match and the PIP circle is checked for live motion")
    ap.add_argument("--pip-min-alive", type=float, default=0.55,
                    help="min share of frame pairs with visible motion inside the takeover PIP circle")
    ap.add_argument("--pip-diff-thresh", type=float, default=0.12,
                    help="mean abs diff (0-255) on 14x14 gray PIP crop counted as motion")
    a = ap.parse_args()

    ffmpeg = a.ffmpeg or find_exe("ffmpeg", ("D:/tools/ffmpeg/bin/ffmpeg.exe", "C:/ffmpeg/bin/ffmpeg.exe"))
    ffprobe = a.ffprobe or find_exe("ffprobe", ("D:/tools/ffmpeg/bin/ffprobe.exe", "C:/ffmpeg/bin/ffprobe.exe"))
    node = a.node or default_node()
    from make_cover import find_edge
    if find_edge():os.environ.setdefault("BSY_BROWSER",find_edge())
    out = Path(a.out).resolve()
    master = Path(a.master).resolve()
    seg_dir = Path(a.seg_dir).resolve() if a.seg_dir else out.parent / (out.stem+"_seg")
    require(not out.exists() and not seg_dir.exists(),"输出已存在，请更换版本名称")
    out.parent.mkdir(parents=True, exist_ok=True)
    seg_dir.mkdir(parents=True, exist_ok=True)

    if not Path(a.script).exists():
        sys.exit(f"[FATAL] render script missing: {a.script}")
    if not a.no_audio and not master.exists():
        sys.exit(f"[FATAL] master not found: {master}")

    # ---- preflight: disk ----
    free = shutil.disk_usage(str(out.parent)).free
    print(f"[preflight] out dir free: {human_gb(free)} GB (min {a.min_free_gb} GB)")
    if free < a.min_free_gb * (1024 ** 3) and not a.skip_disk_check:
        sys.exit(f"[FATAL] free disk {human_gb(free)} GB < {a.min_free_gb} GB; clean disk or pass --skip-disk-check")

    master_frames = frame_count(ffprobe, master) if master.exists() else 0
    total = a.frames_total or master_frames
    if total <= 0:
        sys.exit("[FATAL] cannot determine frames: pass --frames-total")
    if not a.no_audio and master_frames and total != master_frames:
        sys.exit(f"[FATAL] frames-total {total} != master frames {master_frames}; audio packet copy needs full length")
    print(f"[plan] total={total} frames @ {a.fps:g}fps = {total / a.fps:.3f}s, workers={a.workers}, seg_dir={seg_dir}")

    # ---- split by frame boundary ----
    base, rem = divmod(total, a.workers)
    segs, f = [], 0
    for i in range(a.workers):
        cnt = base + (1 if i < rem else 0)
        if cnt <= 0:
            continue
        segs.append({"i": i, "start_frame": f, "frames": cnt})
        f += cnt
    assert sum(s["frames"] for s in segs) == total, "frame split mismatch"

    def render_seg(s):
        i, start_f, cnt = s["i"], s["start_frame"], s["frames"]
        seg_out = seg_dir / f"seg_{i}.mp4"
        log_path = seg_dir / f"seg_{i}.log"
        cmd = [node, a.script, "--build-id",a.build_id,
               "--master", str(master), "--url", a.url, "--out", str(seg_out),
               "--start-frame", str(start_f), "--frames", str(cnt),
               "--fps", f"{a.fps:g}", "--worker", str(i), "--crf", a.crf,
               "--preset", a.preset, "--ffmpeg", ffmpeg]
        t0 = time.time()
        with open(log_path, "w", encoding="utf-8", errors="replace") as lf:
            p = subprocess.run(cmd, stdout=lf, stderr=lf, timeout=a.seg_timeout)
        tail = ""
        try:
            lines = log_path.read_text(encoding="utf-8", errors="replace").strip().splitlines()
            tail = " | ".join(lines[-3:])[:300]
        except Exception:
            pass
        return {"i": i, "rc": p.returncode, "elapsed": round(time.time() - t0, 1),
                "out": str(seg_out), "frames": cnt, "start_frame": start_f, "tail": tail}

    # ---- render in parallel ----
    print(f"[render] launching {len(segs)} workers ...")
    results = []
    with cf.ThreadPoolExecutor(max_workers=len(segs)) as ex:
        futs = {ex.submit(render_seg, s): s for s in segs}
        for fut in cf.as_completed(futs):
            r = fut.result()
            results.append(r)
            status = "OK" if r["rc"] == 0 else f"FAIL rc={r['rc']}"
            print(f"  seg_{r['i']}: {status} {r['elapsed']}s  {r['tail']}")
    results.sort(key=lambda x: x["i"])
    failed = [r for r in results if r["rc"] != 0]
    if failed:
        sys.exit(f"[FATAL] {len(failed)} segment(s) failed: {[r['i'] for r in failed]}")

    # ---- verify segments ----
    for r in results:
        n = frame_count(ffprobe, r["out"])
        r["probed_frames"] = n
        if n != r["frames"]:
            sys.exit(f"[FATAL] seg_{r['i']} frame mismatch: expected {r['frames']}, got {n}")
    print("[verify] all segments frame-exact")

    # ---- concat (stream copy) ----
    list_txt = seg_dir / "list.txt"
    list_txt.write_text("".join(f"file 'seg_{r['i']}.mp4'\n" for r in results), encoding="utf-8")
    video_only = seg_dir / "_video.mp4"
    r = run([ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-f", "concat", "-safe", "0",
             "-i", str(list_txt), "-c", "copy", "-an", str(video_only)])
    if r.returncode != 0:
        sys.exit(f"[FATAL] concat failed: {r.stderr[:800]}")
    print(f"[concat] {video_only.name}: {video_only.stat().st_size} bytes")

    # ---- mux audio ----
    audio_src = Path(a.audio).resolve() if a.audio else master
    if a.no_audio:
        shutil.copyfile(video_only, out)
        print("[mux] skipped (--no-audio)")
    else:
        if a.audio and not audio_src.exists():
            sys.exit(f"[FATAL] audio not found: {audio_src}")
        r = run([ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
                 "-i", str(video_only), "-i", str(audio_src), "-map", "0:v:0", "-map", "1:a:0",
                 "-c", "copy", "-movflags", "+faststart", str(out)])
        if r.returncode != 0:
            sys.exit(f"[FATAL] audio mux failed: {r.stderr[:800]}")
        print(f"[mux] {out.name}: {out.stat().st_size} bytes (audio packet copy <- {audio_src.name})")

    # ---- verify final ----
    v = probe_json(ffprobe, out, "v:0")
    final_frames = int(v.get("nb_read_packets") or 0)
    report = {
        "status":"PENDING", "build_id":a.build_id,"master_sha256":sha(master),"final_sha256":sha(out),"audio_sha256":None if a.no_audio else sha(audio_src),
        "out": str(out), "bytes": out.stat().st_size, "fps": a.fps,
        "total_frames": total, "final_frames": final_frames,
        "duration_s": total / a.fps,
        "video": {k: v.get(k) for k in ("codec_name", "width", "height", "r_frame_rate")},
        "segments": results,
    }
    if not a.no_audio:
        au = probe_json(ffprobe, out, "a:0")
        report["audio"] = {k: au.get(k) for k in ("codec_name", "sample_rate", "channels", "duration", "nb_read_packets", "bit_rate")}
        report["audio_source"] = str(audio_src)
        report["master_audio_packets"] = audio_count(ffprobe, master)
        report["audio_source_packets"] = audio_count(ffprobe, audio_src)
    (seg_dir / "render_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    ok = final_frames == total
    print("\n===== RENDER SUMMARY =====")
    print(f"out          : {out}")
    print(f"size         : {out.stat().st_size} bytes")
    print(f"video        : {v.get('codec_name')} {v.get('width')}x{v.get('height')} {v.get('r_frame_rate')} fps")
    print(f"frames       : {final_frames}/{total} {'OK' if ok else 'MISMATCH'}")
    if not ok:
        sys.exit("[FATAL] final frame count mismatch")
    if not a.no_audio:
        print(f"audio        : {report['audio'].get('codec_name')} {report['audio'].get('sample_rate')}Hz ch={report['audio'].get('channels')} dur={report['audio'].get('duration')} packets={report['audio'].get('nb_read_packets')} (src {audio_src.name}: {report['audio_source_packets']} pkts, master {report['master_audio_packets']})")
        if int(au.get("nb_read_packets") or 0)!=report["audio_source_packets"]: sys.exit("音轨包数不一致")
        if abs(float(report['audio'].get('duration') or 0) - total / a.fps) > 0.06:
            sys.exit(f"[FATAL] mixed audio duration {report['audio'].get('duration')} != video {total / a.fps:.3f}s")

    # ---- frozen-footage guard: final vs master ----
    if not a.skip_footage_check:
        bpi = {}
        if a.takeover_config:
            try:
                bpi = read(Path(a.takeover_config).parent / "build.json").get("pip", {}) or {}
            except Exception:
                bpi = {}
        ROUND = bpi.get("mode") == "rounded" and bool(bpi.get("dest"))
        tw = []
        if a.takeover_config:
            tw = _load_plan_windows(a.takeover_config, a.fps)
            report["takeover_windows"] = tw
            print("takeover     : " + ", ".join(f"{w['node_id']}({w['layout']}) {w['start']:.2f}-{w['end']:.2f}s" for w in tw))
        from quality import black_runs, compare_pip
        if ROUND:
            # cream_editorial / rounded-PIP: presenter stays bottom-right for the whole video → verify the PIP
            # content against the master (pip_match), its motion (pip_alive over full span) and every takeover window.
            br_skip = []
            if a.broll_config:
                try:
                    br_skip = [[float(it["start"]), float(it["end"])] for it in (read(Path(a.broll_config)).get("items") or [])]
                except Exception:
                    br_skip = []
            pm = pip_match(master, out, bpi, total, seg_dir, fps=a.fps, skip_ranges=br_skip)
            report["footage_match"] = {"mode": "rounded-pip", "skipped": True, "frames": int(total),
                                       "match_rate": pm["match_rate"], "median_mad": pm["median_mad"],
                                       "note": "presenter is a rounded PIP all the time; compared via pip_match"}
            report["pip_match"] = pm
            print(f"pip match    : {pm['match_rate']*100:.1f}% (mad<={pm['mad_thresh']}), median_mad={pm['median_mad']:.2f}, sampled={pm['sampled']}, skipped={pm['skipped_frames']} (settle<{pm['settle_s']}s + broll {pm['skipped_windows']})")
            dx0, dy0, dw0, dh0 = [int(round(v)) for v in bpi["dest"][:4]]
            fullwd = [{"node_id": "__full__", "layout": "rounded", "start": 0.0, "end": total / a.fps,
                       "start_frame": 0, "end_frame": total}]
            pfull = pip_alive_check(ffmpeg, out, seg_dir, fullwd, fps=a.fps, diff_thresh=a.pip_diff_thresh,
                                    min_alive=a.pip_min_alive, crop=(dx0, dy0, dw0, dh0))
            report["pip_alive_full"] = pfull
            print("pip alive    : " + ", ".join(f"{x['node_id']} std={x.get('std_mean')} alive={x.get('alive_ratio')} {'OK' if x['ok'] else 'FAIL'}" for x in pfull))
            issues = []
            if pm["match_rate"] < 0.90:
                issues.append(f"PIP 画面与母版不符 match={pm['match_rate']:.2f}")
            if pfull and not pfull[0]["ok"]:
                issues.append("PIP 画面疑似冻结/黑屏")
            if tw:
                pa = pip_alive_check(ffmpeg, out, seg_dir, tw, fps=a.fps, diff_thresh=a.pip_diff_thresh,
                                     min_alive=a.pip_min_alive, crop=(dx0, dy0, dw0, dh0))
                for x, wd in zip(pa, tw):
                    x.update(compare_pip(master, out, wd, bpi))
                    x["ok"] = x["ok"] and x["source_ok"]
                report["takeover_pip"] = pa
                print("takeover pip : " + ", ".join(f"{x['node_id']} std={x.get('std_mean')} alive={x.get('alive_ratio')} {'OK' if x['ok'] else 'FAIL'}" for x in pa))
                if any(not x["ok"] for x in pa):
                    issues.append("接管段 PIP 未通过人脸/同帧检查")
            report["black_runs"] = black_runs(ffmpeg, out)
            if report["black_runs"]:
                issues.append("检测到连续黑屏")
            report["issues"] = issues
            report["status"] = "FAIL" if issues else ("SAMPLE" if a.no_audio or not a.build_id else "PASS")
            save(seg_dir / "render_report.json", report)
            if issues:
                sys.exit("；".join(issues))
        else:
            excl = []
            if a.broll_config:
                bc = json.loads(Path(a.broll_config).read_text(encoding="utf-8"))
                for it in bc.get("items", []):
                    excl.append((int(round(it["start"] * a.fps)), int(round(it["end"] * a.fps))))
                report["broll_windows"] = [{"id": it.get("id"), "start": it["start"], "end": it["end"]} for it in bc.get("items", [])]
            for wd in tw:
                excl.append((wd["start_frame"], wd["end_frame"]))
            excl.sort()
            fa = footage_match(ffmpeg, out, master, seg_dir, fps=a.fps, mad_thresh=a.match_mad, exclude_ranges=excl)
            match_rate = fa["match_rate"]
            report["footage_match"] = fa
            print(f"footage      : match {match_rate*100:.1f}% (mad<={a.match_mad}), median_mad={fa['median_mad']:.2f}, frozen_runs={len(fa['still_runs'])}")
            if tw:
                pa = pip_alive_check(ffmpeg, out, seg_dir, tw, fps=a.fps, diff_thresh=a.pip_diff_thresh, min_alive=a.pip_min_alive)
                for x, wd in zip(pa, tw):
                    x.update(compare_pip(master, out, wd, bpi))
                    x["ok"] = x["ok"] and x["source_ok"]
                report["takeover_pip"] = pa
                print("takeover pip : " + ", ".join(f"{x['node_id']} std={x.get('std_mean')} alive={x.get('alive_ratio')} {'OK' if x['ok'] else 'FAIL'}" for x in pa))
                bad = [x for x in pa if not x["ok"]]
                (seg_dir / "render_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
                if bad:
                    report["status"] = "FAIL"
                    report["issues"] = ["画中画未通过人脸、取景或同帧检查"]
                    save(seg_dir / "render_report.json", report)
                    sys.exit(f"[FATAL] takeover PIP check failed: {bad} (人物缩到右上角后画面疑似冻结/黑屏)")
            (seg_dir / "render_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
            report["black_runs"] = black_runs(ffmpeg, out)
            issues = []
            if report["black_runs"]:
                issues.append("检测到连续黑屏")
            if fa['still_runs']:
                issues.append("发现长时间静止画面")
            if any(b - a0 >= round(.3 * a.fps) for a0, b in fa["wrong_runs"]):
                issues.append("连续画面错位")
            if match_rate < a.min_match_rate:
                issues.append("画面匹配不足")
            report["issues"] = issues
            report["status"] = "FAIL" if issues else ("SAMPLE" if a.no_audio or not a.build_id else "PASS")
            save(seg_dir / "render_report.json", report)
            if issues:
                sys.exit("；".join(issues))
            if match_rate < a.min_match_rate:
                sys.exit(f"[FATAL] footage check failed: only {match_rate*100:.1f}% frames match master "
                         f"(< {a.min_match_rate*100:.0f}%). 原视频画面被冻结/错位，检查渲染页是否在读视频层（禁用无 Range 的 http.server，渲染必须走帧注入 pipe=1）")

    print(f"report       : {seg_dir / 'render_report.json'}")
    print("RENDER_PARALLEL_OK" if report["status"]=="PASS" else "SAMPLE_ONLY")


if __name__ == "__main__":
    main()
