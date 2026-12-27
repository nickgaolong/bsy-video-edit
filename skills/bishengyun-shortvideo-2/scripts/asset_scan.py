#!/usr/bin/env python3
"""毕昇云短视频自动剪辑2 · 本地素材识别与索引

扫描素材目录（jpg/png/webp/mp4/mov/webm...）：
  ffprobe 读分辨率/时长/编码 → ffmpeg 取 1×1 平均色算亮度 → 本地视觉模型识别，元数据另存 → 给出建议用途
用法:
  python asset_scan.py --dir <proj>/assets --out <proj>/assets/index.json
可选的视觉模型需要 Pillow、numpy、onnxruntime。
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import re
import subprocess, tempfile, hashlib
from core import read,sha
import sys
from pathlib import Path

IMG_EXT = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
VID_EXT = {".mp4", ".mov", ".mkv", ".webm", ".m4v"}
TAG_RULES = {
    "tech": ["tech", "circuit", "chip", "digital", "cyber", "科技", "电路", "数据", "光"],
    "office": ["office", "meeting", "desk", "办公", "会议", "文档"],
    "factory": ["factory", "industrial", "warehouse", "工厂", "车间", "目视化", "标识"],
    "print": ["print", "sign", "advert", "图文", "广告", "印刷", "文化墙"],
    "people": ["people", "person", "portrait", "hand", "人", "员工", "客户"],
    "nature": ["nature", "sky", "grass", "山", "海", "天空", "草原"],
}


def run(cmd: list[str], timeout: int = 30) -> bytes:
    try:
        return subprocess.run(cmd, capture_output=True, timeout=timeout, check=False).stdout
    except Exception:
        return b""


def probe(path: Path) -> dict:
    out = run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
               "stream=width,height,codec_name:format=duration", "-of", "json", str(path)])
    try:
        d = json.loads(out.decode("utf-8") or "{}")
        st = (d.get("streams") or [{}])[0]
        dur = float((d.get("format") or {}).get("duration") or 0)
        return {"width": int(st.get("width") or 0), "height": int(st.get("height") or 0),
                "codec": st.get("codec_name") or "", "duration": round(dur, 2)}
    except Exception:
        return {"width": 0, "height": 0, "codec": "", "duration": 0.0}


def avg_color(path: Path, duration: float) -> tuple[int, int, int]:
    ss = "0" if duration <= 0 else str(round(min(1.0, duration * 0.3), 2))
    raw = run(["ffmpeg", "-v", "error", *([] if path.suffix.lower() in IMG_EXT else ["-ss",ss]), "-i", str(path), "-frames:v", "1",
               "-vf", "scale=1:1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"])
    if len(raw) >= 3:
        return raw[0], raw[1], raw[2]
    return 0, 0, 0


def tags_for(name: str, meta: dict) -> list[str]:
    text = " ".join([name, str(meta.get("alt", "")), str(meta.get("tags", ""))]).lower()
    tags = [t for t, keys in TAG_RULES.items() if any(k in text for k in keys)]
    return tags or ["generic"]


def suggest_use(kind: str, w: int, h: int, brightness: int, dur: float, tags: list[str]) -> str:
    if kind == "video":
        if 3 <= dur <= 14 and h >= w:
            return "broll_clip"
        return "broll_or_trim"
    if brightness > 175 or "people" in tags:
        return "avoid_over_text"
    if h > w and brightness < 75:
        return "takeover_bg_texture"
    if w >= h and brightness < 100:
        return "broll_bg"
    return "card_or_texture"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    from vision import Vision
    try: model=Vision()
    except RuntimeError as exc:
        model=None
        print("仅元数据模式",exc,file=sys.stderr)
    root = Path(args.dir).resolve()
    rows = []
    for p in sorted(root.rglob("*")):
        if not p.is_file():
            continue
        ext = p.suffix.lower()
        if ext in IMG_EXT:
            kind = "image"
        elif ext in VID_EXT:
            kind = "video"
        else:
            continue
        meta = next((a for a in read(p.parent/"manifest.json",{}).get("assets",[]) if Path(a["path"]).name==p.name),{})
        for cand in (Path(str(p) + ".meta.json"), p.with_suffix(".meta.json")):
            if cand.exists():
                try:
                    meta = json.loads(cand.read_text(encoding="utf-8"))
                    break
                except Exception:
                    pass
        info = probe(p)
        r, g, b = avg_color(p, info["duration"])
        bright = int(0.299 * r + 0.587 * g + 0.114 * b)
        w, h = info["width"], info["height"]
        orient = "portrait" if h > w else ("landscape" if w > h else "square")
        if min(w,h)<2:
            print("跳过损坏素材",p,file=sys.stderr)
            continue
        meta_tags=tags_for(p.name,meta)
        tags=set(); results=[]; dhash=None
        if model:
            with tempfile.TemporaryDirectory() as tmp:
                for i,ratio in enumerate([.18,.5,.82] if kind=="video" else [0]):
                    frame=Path(tmp)/f"{i}.png"
                    if kind=="image":frame=p
                    else: run(["ffmpeg","-nostdin","-v","error","-ss",str(info["duration"]*ratio),"-i",str(p),"-frames:v","1","-vf","scale=640:640:force_original_aspect_ratio=decrease",str(frame)])
                    if not frame.exists(): continue
                    try:pred=model.classify(frame)
                    except (RuntimeError,ValueError) as exc:
                        print("无法分类",p,exc,file=sys.stderr)
                        continue
                    if i==0:dhash=model.fingerprint(frame)
                    results.append(pred[:3])
                    tags.update(v["tag"] for v in pred[:3] if v["score"]>=.24 and v["tag"])
        tags=sorted(tags) or ["generic"]
        digest=sha(p)
        license_text=str(meta.get("license") or "").strip()
        reviewed=meta.get("review")=="approved" and meta.get("sha256")==digest and bool(license_text) and not re.search(r"待核实|未知|unknown|editorial|\b(?:NC|ND)\b",license_text,re.I)
        rows.append({
            "path": str(p.relative_to(root)).replace("\\", "/"),
            "kind": kind, "width": w, "height": h, "orientation": orient,
            "duration": info["duration"], "codec": info["codec"],
            "avg_color": f"#{r:02x}{g:02x}{b:02x}", "brightness": bright,
            "tags": tags, "metadata_tags":meta_tags,"predictions":results,"dhash":dhash,"sha256":digest,
            "review":"approved" if reviewed else "pending","approved_tags":meta.get("approved_tags",[]) if reviewed else [],
            "credit":meta.get("credit",""),"license":meta.get("license") or "待核实",
            "author": meta.get("author", ""), "source": meta.get("source", "local"),
            "suggested_use": suggest_use(kind, w, h, bright, info["duration"], tags),
        })
    out = Path(args.out).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"scanned_at": _dt.datetime.now().isoformat(timespec="seconds"),
                               "root": str(root), "count": len(rows), "assets": rows},
                              ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"scanned {len(rows)} assets -> {out}")
    for r in rows:
        print(f"- {r['path']}  {r['width']}x{r['height']} {r['orientation']} bright={r['brightness']} "
              f"tags={','.join(r['tags'])} use={r['suggested_use']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
