#!/usr/bin/env python3
"""毕昇云短视频自动剪辑2 · 联网素材检索/下载（Pexels，纯标准库）

用法:
  python asset_fetch.py search --type photo --query "circuit board blue" --orientation portrait --per-page 6
  python asset_fetch.py get --type photo --id 8108716 --out <proj>/assets/web/pexels-8108716.jpg

Key 读取顺序: 环境变量 PEXELS_API_KEY → ~/.workbuddy/skills/pexels-material/config.json
下载后自动:
  1) 写 <out>.meta.json（来源/作者/页面/许可/日期）
  2) 追加或更新 <out 所在项目>/assets/CREDITS.md 一行
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import sys
import urllib.parse
import urllib.request
from pathlib import Path

API = "https://api.pexels.com"
UA = "BiShengYun-ShortVideo-Skill/2.0 (bishengyun.com)"


def _load_key() -> str:
    k = os.environ.get("PEXELS_API_KEY", "").strip()
    if k:
        return k
    cfg = Path.home() / ".workbuddy" / "skills" / "pexels-material" / "config.json"
    if cfg.exists():
        try:
            return str(json.loads(cfg.read_text(encoding="utf-8")).get("api_key", "")).strip()
        except Exception:
            pass
    return ""


def _get(url: str, key: str | None = None, raw: bool = False, timeout: int = 40):
    """HTTP GET via curl (this Windows host: urllib direct hangs / proxy TLS handshake times out), urllib fallback."""
    headers = {"User-Agent": UA, "Accept": "application/json"}
    if key:
        headers["Authorization"] = key
    try:
        import subprocess
        cmd = ["curl", "-sS", "-L", "--max-time", str(timeout), "-A", UA]
        for k, v in headers.items():
            if k != "User-Agent":
                cmd += ["-H", f"{k}: {v}"]
        cmd += ["-w", "\n__HTTP__%{http_code}", url]
        pr = subprocess.run(cmd, capture_output=True)
        if pr.returncode == 0 and b"\n__HTTP__" in pr.stdout:
            body, code = pr.stdout.rsplit(b"\n__HTTP__", 1)
            if code.strip() == b"200":
                return body if raw else json.loads(body.decode("utf-8"))
            raise ValueError(f"HTTP {code.decode(errors='replace')} {url[:90]}")
    except FileNotFoundError:
        pass
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = r.read()
    return data if raw else json.loads(data.decode("utf-8"))


def search(args) -> int:
    key = _load_key()
    if not key:
        print("缺少 PEXELS_API_KEY，且未找到 pexels-material/config.json", file=sys.stderr)
        return 2
    q = urllib.parse.urlencode({
        "query": args.query,
        "orientation": args.orientation,
        "per_page": args.per_page,
        "page": args.page,
    })
    ep = "/v1/search" if args.type == "photo" else "/videos/search"
    data = _get(f"{API}{ep}?{q}", key)
    items = data.get("photos" if args.type == "photo" else "videos", [])
    print(f"query={args.query!r} type={args.type} results={len(items)} (total {data.get('total_results')})")
    for i, it in enumerate(items, 1):
        if args.type == "photo":
            print(f"[{i}] id={it['id']} {it['width']}x{it['height']} 作者={it.get('photographer','')}")
            print(f"    alt : {it.get('alt','')[:90]}")
            print(f"    页面: {it.get('url','')}")
            print(f"    直链: {it['src'].get('large2x') or it['src'].get('original')}")
        else:
            files = it.get("video_files", [])
            best = sorted(files, key=lambda f: abs((f.get('height') or 0) - (1920 if f.get('height', 0) > f.get('width', 0) else 1080)))[:1]
            u = best[0].get("link", "") if best else ""
            print(f"[{i}] id={it['id']} {it.get('width')}x{it.get('height')} {it.get('duration')}s 作者={it.get('user',{}).get('name','')}")
            print(f"    页面: {it.get('url','')}")
            print(f"    直链: {u}")
    return 0


def _credits_append(out_path: Path, meta: dict) -> Path:
    credits = out_path.parent.parent / "CREDITS.md" if out_path.parent.name == "web" else out_path.parent / "CREDITS.md"
    rows = []
    if credits.exists():
        rows = credits.read_text(encoding="utf-8").splitlines()
    header = ["# 素材版权台账（CREDITS）", "", "| 文件 | 来源 | 作者 | 页面 | 许可 | 下载日期 |", "|---|---|---|---|---|---|"]
    if not rows:
        rows = header
    file_ref = out_path.name
    new_row = f"| {file_ref} | {meta['source']} #{meta['id']} | {meta['author']} | {meta['page_url']} | {meta['license']} | {meta['downloaded_at']} |"
    rows = [r for r in rows if not r.startswith(f"| {file_ref} |")]
    rows.append(new_row)
    credits.write_text("\n".join(rows) + "\n", encoding="utf-8")
    return credits


def get(args) -> int:
    key = _load_key()
    if not key:
        print("缺少 PEXELS_API_KEY", file=sys.stderr)
        return 2
    if args.type == "photo":
        it = _get(f"{API}/v1/photos/{args.id}", key)
        url = (it.get("src", {}).get("large2x") or it.get("src", {}).get("original"))
        author = it.get("photographer", "")
        page = it.get("url", "")
        alt = it.get("alt", "")
    else:
        it = _get(f"{API}/videos/videos/{args.id}", key)
        files = [f for f in it.get("video_files", []) if f.get("link")]
        if not files:
            print("该视频没有可用流", file=sys.stderr)
            return 3
        portrait = (it.get("height") or 0) > (it.get("width") or 0)
        target = 1920 if portrait else 1080
        files.sort(key=lambda f: (abs((f.get("height") or 0) - target), 0 if (f.get("quality") == "hd") else 1))
        url = files[0]["link"]
        author = (it.get("user") or {}).get("name", "")
        page = it.get("url", "")
        alt = ""
    out = Path(args.out).expanduser().resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists() or Path(str(out)+".meta.json").exists():
        raise FileExistsError("已有文件，请换文件名")
    blob = _get(url, None, raw=True, timeout=120)
    with out.open("xb") as f: f.write(blob)
    meta = {
        "id": args.id, "type": args.type, "source": "Pexels", "author": author,
        "page_url": page, "license": "Pexels License (free commercial use, attribution not required)",
        "alt": alt, "downloaded_at": _dt.date.today().isoformat(),
        "file": out.name, "bytes": len(blob),
    }
    Path(str(out) + ".meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    credits = _credits_append(out, meta)
    print(f"saved {out} ({len(blob)/1024:.0f} KB) author={author}")
    print(f"meta -> {out}.meta.json")
    print(f"credits -> {credits}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="毕昇云 v2 素材检索/下载（Pexels）")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("search")
    s.add_argument("--type", choices=["photo", "video"], default="photo")
    s.add_argument("--query", required=True)
    s.add_argument("--orientation", choices=["portrait", "landscape", "square"], default="portrait")
    s.add_argument("--per-page", type=int, default=6)
    s.add_argument("--page", type=int, default=1)
    s.set_defaults(func=search)
    g = sub.add_parser("get")
    g.add_argument("--type", choices=["photo", "video"], default="photo")
    g.add_argument("--id", required=True)
    g.add_argument("--out", required=True)
    g.set_defaults(func=get)
    args = ap.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
