"""Light skin retouch for talking-head masters (face-aware, OpenCV).

Detects the face (Haar frontal cascade), applies edge-preserving smoothing (bilateral) only on the
face region, gently lifts skin brightness and warms the tone, with a feathered mask so the
background stays sharp.  Audio stream is copied unchanged.

Usage:
  python scripts/beauty.py --in 剪后.mp4 --out 剪后_美颜.mp4 [--strength 0.55] [--preview before_after.jpg]
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

_local = Path("D:/BSY-Video-Runtime-3.0/cv")
if os.name == "nt" and _local.is_dir():
    try:
        import cv2  # noqa: F401
    except Exception:
        sys.path.append(str(_local))

import cv2  # noqa: E402


class Beautifier:
    def __init__(self, width: int, height: int, strength: float = 0.55):
        self.w, self.h = width, height
        self.s = max(0.0, min(1.0, float(strength)))
        self.cascade = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
        self.faces: list[tuple[int, int, int, int]] = []
        self.miss = 0
        self.frame = 0

    def _detect(self, gray) -> list[tuple[int, int, int, int]]:
        sf = 1.10 if self.w <= 800 else 1.15
        min_side = max(48, int(min(self.w, self.h) * 0.10))
        faces = self.cascade.detectMultiScale(gray, scaleFactor=sf, minNeighbors=5, minSize=(min_side, min_side))
        if len(faces) == 0:
            return []
        # keep the largest face only: avoids false positives on hands / shelf photos
        best = max(faces, key=lambda f: int(f[2]) * int(f[3]))
        if int(best[2]) * int(best[3]) < 0.008 * self.w * self.h:
            return []
        return [tuple(int(v) for v in best)]

    def apply(self, frame: np.ndarray) -> np.ndarray:
        if self.s <= 0:
            return frame
        self.frame += 1
        if self.frame % 3 == 1 or self.miss > 8:
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            gray = cv2.equalizeHist(gray)
            f = self._detect(gray)
            if f:
                self.faces, self.miss = f, 0
            else:
                self.miss += 1
        if not self.faces or self.miss > 10:
            return frame
        w, h, s = self.w, self.h, self.s
        mask = np.zeros((h, w), np.float32)
        boxes = []
        for (x, y, fw, fh) in self.faces:
            cx, cy = x + fw / 2.0, y + fh * 0.56
            ax, ay = fw * 0.72, fh * 1.02  # oval: face + chin / upper neck, feathered (no box seam)
            cv2.ellipse(mask, (int(cx), int(cy)), (max(4, int(ax)), max(4, int(ay))), 0, 0, 360, 1.0, -1)
            x0 = max(0, int(cx - ax))
            x1 = min(w, int(cx + ax) + 1)
            y0 = max(0, int(cy - ay))
            y1 = min(h, int(cy + ay) + 1)
            if x1 - x0 < 12 or y1 - y0 < 12:
                continue
            boxes.append((x0, y0, x1, y1))
        if not boxes:
            return frame
        proc = frame.copy()
        for (x0, y0, x1, y1) in boxes:
            roi = proc[y0:y1, x0:x1]
            d = 9 if min(roi.shape[:2]) > 90 else 7
            sm = cv2.bilateralFilter(roi, d=d, sigmaColor=55 + 45 * s, sigmaSpace=55 + 45 * s)
            k = 0.62 * s
            roi = cv2.addWeighted(sm, k, roi, 1.0 - k, 0)
            ycc = cv2.cvtColor(roi, cv2.COLOR_BGR2YCrCb)
            y = ycc[..., 0].astype(np.float32)
            y = y + (255.0 - y) * (0.075 * s)  # soft lift, no clipping
            ycc[..., 0] = np.clip(y, 0, 255).astype(np.uint8)
            cr = ycc[..., 1].astype(np.float32)
            ycc[..., 1] = np.clip(cr + (cr - 128.0) * (0.10 * s), 0, 255).astype(np.uint8)
            cb = ycc[..., 2].astype(np.float32)
            ycc[..., 2] = np.clip(cb + (cb - 128.0) * (0.04 * s), 0, 255).astype(np.uint8)
            proc[y0:y1, x0:x1] = cv2.cvtColor(ycc, cv2.COLOR_YCrCb2BGR)
        sigma = max(10.0, w * 0.05)
        mask = cv2.GaussianBlur(mask, (0, 0), sigmaX=sigma)
        m = mask[..., None]
        out = frame.astype(np.float32) * (1.0 - m) + proc.astype(np.float32) * m
        return np.clip(out + 0.5, 0, 255).astype(np.uint8)


def beauty(src: Path, out: Path, strength: float = 0.55, crf: int = 16,
           preview: Path | None = None, preview_at: float = 1.0) -> dict:
    src, out = Path(src), Path(out)
    cap = cv2.VideoCapture(str(src))
    if not cap.isOpened():
        raise ValueError(f"无法打开视频 {src}")
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    b = Beautifier(w, h, strength)
    # audio presence
    pr = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries",
                         "stream=index", "-of", "csv=p=0", str(src)], capture_output=True, text=True)
    has_audio = bool(pr.stdout.strip())
    out.parent.mkdir(parents=True, exist_ok=True)
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{w}x{h}",
           "-r", f"{fps}", "-i", "-", "-i", str(src), "-map", "0:v:0"]
    if has_audio:
        cmd += ["-map", "1:a:0", "-c:a", "copy"]
    cmd += ["-c:v", "libx264", "-preset", "fast", "-crf", str(crf), "-pix_fmt", "yuv420p",
            "-r", f"{fps}", "-movflags", "+faststart", str(out)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    n = 0
    face_hits = 0
    preview_frame = int(preview_at * fps) if preview else -1
    preview_orig = None
    t0 = time.time()
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            if preview and n == preview_frame:
                preview_orig = frame.copy()
            proc.stdin.write(b.apply(frame).tobytes())
            if b.faces and b.miss <= 10:
                face_hits += 1
            n += 1
    finally:
        cap.release()
        if proc.stdin:
            proc.stdin.close()
        err = proc.stderr.read().decode("utf-8", "replace") if proc.stderr else ""
        rc = proc.wait()
    if rc != 0:
        raise ValueError(f"ffmpeg 编码失败：{err[-600:]}")
    info = {"version": "bishengyun-beauty-v1", "src": str(src), "out": str(out), "strength": strength,
            "frames": n, "width": w, "height": h, "fps": fps, "face_frames": face_hits,
            "face_ratio": round(face_hits / max(1, n), 3), "elapsed_s": round(time.time() - t0, 1),
            "crf": crf}
    # optional before/after preview at the preview frame
    if preview and preview_orig is not None:
        bb = Beautifier(w, h, strength)
        after = preview_orig.copy()
        for _ in range(4):
            after = bb.apply(after)
        ok, buf = cv2.imencode(".jpg", np.hstack([preview_orig, after]), [int(cv2.IMWRITE_JPEG_QUALITY), 90])
        if ok:
            Path(preview).parent.mkdir(parents=True, exist_ok=True)
            Path(preview).write_bytes(buf.tobytes())
    return info


def main():
    ap = argparse.ArgumentParser(description="口播母版人脸美颜：检测人脸 → 双边磨皮 + 提亮 + 暖肤")
    ap.add_argument("--in", dest="inp", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--strength", type=float, default=0.55, help="0=关，0.55 默认，1=最强")
    ap.add_argument("--crf", type=int, default=16)
    ap.add_argument("--preview", type=Path, help="输出原图｜美颜 对比图（jpg）")
    ap.add_argument("--preview-at", type=float, default=1.0)
    ap.add_argument("--report", type=Path)
    a = ap.parse_args()
    rec = beauty(a.inp, a.out, a.strength, a.crf, a.preview, a.preview_at)
    if a.report:
        a.report.parent.mkdir(parents=True, exist_ok=True)
        a.report.write_text(json.dumps(rec, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"BEAUTY_OK frames={rec['frames']} face_ratio={rec['face_ratio']} {rec['elapsed_s']}s -> {a.out}")


if __name__ == "__main__":
    if not sys.stdout.isatty():
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    try:
        main()
    except (OSError, ValueError, KeyError) as exc:
        sys.exit(f"beauty 未完成：{exc}")
