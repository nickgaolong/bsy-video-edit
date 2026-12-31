"""3.8.1 自有素材接入：把「自有素材」（产品截图 / 门店实拍 / 案例图）接进工程当「截图卡」B-roll。

起因：第 3 期高总把 3 张毕昇云 AI 设计工具的界面截图放进 `D:/BSY-Video/03_素材库/自有素材/`，
剪出来的片子一张没用上 —— 旧流程只认 Pexels 图库（assets/index.json 里 review=approved 且带 credit 的）。

规则：
  · 素材目录优先级：工程 `assets/own/` > 环境变量 BSY_OWN_DIR > `D:/BSY-Video/03_素材库/自有素材`
  · 同目录 `manifest.json`（bishengyun-own-assets-v1）给每张图 title / desc / keywords / tags / credit；
    没有清单也能用（title 取文件名），但关键词命中要靠清单。
  · `match(text, index)`：字幕文本里命中 keywords 越多越优先，返回 (条目, 命中词)。
  · planner 选 B-roll 时先试自有素材（命中 ≥1 个关键词且时长够 2.0s），命中则写 `mode:"card"` 的截图卡，
    没命中才轮到 Pexels 图库。

用法：
  python own_assets.py --project <proj>            # 把自有素材复制进 工程/assets/own + 写 index.json
  python own_assets.py --project <proj> --list     # 只列清单
  python own_assets.py --dir <dir> --list          # 列某个目录
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
IMG_EXT = {".png", ".jpg", ".jpeg", ".webp"}


def own_dirs(p: Path | None = None) -> list[Path]:
    out = []
    if p is not None:
        out.append(Path(p) / "assets" / "own")
    env = os.environ.get("BSY_OWN_DIR", "")
    out += [Path(x) for x in env.split(os.pathsep) if x]
    out.append(ROOT / "assets" / "own")
    out.append(Path("D:/BSY-Video/03_素材库/自有素材"))
    seen, res = set(), []
    for d in out:
        k = str(d).lower()
        if k not in seen:
            seen.add(k)
            res.append(d)
    return res


def _size(path: Path) -> tuple[int, int]:
    try:
        r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                            "stream=width,height", "-of", "csv=p=0", str(path)], capture_output=True, text=True, timeout=20)
        w, h = (r.stdout.strip().split(",") + ["0", "0"])[:2]
        return int(float(w)), int(float(h))
    except Exception:
        return 0, 0


def scan(dirs: list[Path] | None = None, p: Path | None = None) -> list[dict]:
    """读所有自有素材目录（含 manifest.json），返回条目列表（含 sha256 / 尺寸 / 命中词）。"""
    import hashlib
    res, seen = [], set()
    for d in (dirs or own_dirs(p)):
        if not d.is_dir():
            continue
        man = {}
        mf = d / "manifest.json"
        if mf.is_file():
            try:
                for a in json.loads(mf.read_text(encoding="utf-8")).get("assets", []):
                    man[a.get("file", "")] = a
            except Exception:
                pass
        for f in sorted(d.iterdir()):
            if not f.is_file() or f.suffix.lower() not in IMG_EXT:
                continue
            digest = hashlib.sha256(f.read_bytes()).hexdigest()
            if digest in seen:
                continue
            seen.add(digest)
            meta = man.get(f.name, {})
            w, h = _size(f)
            res.append(dict(file=f.name, path=str(f), dir=str(d), sha256=digest, width=w, height=h,
                            title=meta.get("title") or f.stem[:16],
                            desc=meta.get("desc", ""),
                            keywords=[k for k in (meta.get("keywords") or []) if k],
                            tags=meta.get("tags") or [],
                            credit=meta.get("credit") or "毕昇云自有素材"))
    return res


def install(p: Path) -> list[dict]:
    """把自有素材复制到 工程/assets/own/（同名不覆盖），返回安装后的清单。"""
    p = Path(p).resolve()
    dst = p / "assets" / "own"
    dst.mkdir(parents=True, exist_ok=True)
    for it in scan(p=p):
        src = Path(it["path"])
        if src.resolve().parent == dst.resolve():
            continue
        target = dst / src.name
        if not target.exists():
            shutil.copy2(src, target)
        mf = src.parent / "manifest.json"
        if mf.is_file() and not (dst / "manifest.json").exists():
            shutil.copy2(mf, dst / "manifest.json")
    items = scan(dirs=[dst])
    (dst / "index.json").write_text(json.dumps({"schema": "bishengyun-own-index-v1", "assets": items},
                                               ensure_ascii=False, indent=2), encoding="utf-8")
    return items


def match(text: str, items: list[dict]) -> tuple[dict | None, list[str]]:
    """字幕文本 → 最合适的自有素材（关键词命中最多者；至少 1 个）。"""
    best, hits = None, []
    for it in items:
        got = [k for k in it.get("keywords", []) if k and k in text]
        if got and len(got) > len(hits):
            best, hits = it, got
    return best, hits


def main() -> int:
    ap = argparse.ArgumentParser(description="自有素材接入（产品截图/门店实拍/案例图）")
    ap.add_argument("--project", type=Path, default=None)
    ap.add_argument("--dir", type=Path, default=None)
    ap.add_argument("--list", action="store_true")
    a = ap.parse_args()
    if a.project and not a.list:
        items = install(a.project)
        print(f"OWN_ASSETS installed {len(items)} -> {a.project / 'assets' / 'own'}")
    else:
        items = scan(dirs=[a.dir]) if a.dir else scan(p=a.project)
        print(f"OWN_ASSETS {len(items)}")
    for it in items:
        print(f"- {it['file']}  {it['width']}x{it['height']}  {it['title']}  kw={','.join(it['keywords'][:5])}")
    return 0


if __name__ == "__main__":
    if not sys.stdout.isatty():
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
