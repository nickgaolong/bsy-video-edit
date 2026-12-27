"""Per-episode differentiation gate: 10-dim content fingerprint + style check (3.1.0).

    python check_episode_diff.py --project <proj> --new <episode name> [--force]
    python check_episode_diff.py --project <proj> --prev <last episode dir or episode_diff.json> [--min-diff 5]
    python check_episode_diff.py --project <proj> --history <projects root>

Why a gate and not a suggestion: two episodes that only change words / filenames / node ids / -1 dB still
look and sound the same. `fingerprint()` reads what the viewer actually sees and hears:
  opening_form, motion_sequence, takeover_layouts, broll_assets (content sha), cover_layout, bgm,
  rhythm, sfx_density, sfx_palette (kinds mix + style), footage_ratio
PASS = at least `--min-diff` (default 5) of the 10 dims differ from the previous episode AND the style id
is not the same as the previous episode. Missing previous data -> 基线不足 (not a failure).

`features()` keeps the 3.0.0 readable fields (opening/layouts/takeovers/photos/cover/music) plus `fp`.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import sys
from collections import Counter
from difflib import SequenceMatcher
from pathlib import Path

from core import *  # noqa: F401,F403
from core import cfg, read, save, sha, require, local

SCHEMA = "bishengyun-episode-diff-v3"
DIFF_DIMS = ["opening_form", "motion_sequence", "takeover_layouts", "broll_assets", "cover_layout",
             "bgm", "rhythm", "sfx_density", "sfx_palette", "footage_ratio"]
MIN_COMPARE = 5
ABBR = {"impact-pop": "hero", "warning-shake": "warn", "compare-split": "vs", "counter-roll": "num",
        "connector-flow": "flow", "stagger-list": "list", "focus-frame": "focus", "approval-stamp": "stamp",
        "before-after-reveal": "vs", "scan-verify": "vs", "timeline-lock": "flow", "seekable-type": "flow",
        "split-reveal": "list", "spotlight-mask": "focus", "glass-notification": "toast"}


def _captions(p: Path) -> int:
    f = p / "edit/script-aligned.srt"
    if not f.is_file():
        return 0
    return sum(1 for line in f.read_text(encoding="utf-8-sig", errors="replace").splitlines() if "-->" in line)


def _num(x, default=0.0):
    try:
        return float(x)
    except Exception:
        return default


def fingerprint(p: Path) -> dict:
    p = Path(p)
    tk, br, pu = cfg(p)
    plan = read(p / "MOTION_PLAN.json")
    nodes = plan.get("nodes", [])
    dur = _num(plan.get("timeline_duration"), 0.0) or 1.0
    audio = read(p / "final/audio/audio_report.json", {}) or {}
    bgm = audio.get("bgm") or {}
    cover = read(p / "final/cover/cover.json", {}) or {}
    st_rec = read(p / "preview/style.json", {}) if (p / "preview/style.json").is_file() else {}
    style_id = st_rec.get("style_id", "")
    sfx = read(p / "preview/sfx.json", {}) or {}
    ev = sfx.get("events", []) or []
    st = sfx.get("sfx_style") or (st_rec.get("pack") or {}).get("sfx") or {}

    tk_layouts = []
    seq = []
    tk_nodes, tk_dur = [], 0.0
    for n in nodes:
        nid = n.get("node_id") or n.get("id")
        if nid in tk["nodes"]:
            lay = tk["nodes"][nid].get("layout", "rows")
            k = len(tk["nodes"][nid].get("items", []) or [])
            tk_layouts.append(f"{lay}({k})")
            seq.append(f"tk:{lay}")
            tk_nodes.append(nid)
            tk_dur += max(0.0, _num(n.get("end")) - _num(n.get("start")))
        else:
            r = n.get("recipe_id") or n.get("recipe") or "?"
            seq.append(ABBR.get(r, r))
    punching = sorted(pu.get("punch", []) or [], key=lambda x: _num(x.get("start")))
    if punching and _num(punching[0].get("start"), 99) <= 0.5:
        opening_form = f"punch:{punching[0].get('type', 'bigtext')}"
    elif nodes and _num(nodes[0].get("start"), 99) <= 0.5:
        nid = nodes[0].get("node_id")
        if nid in tk["nodes"]:
            opening_form = f"takeover:{tk['nodes'][nid].get('layout', 'rows')}"
        else:
            opening_form = "card:" + ABBR.get(nodes[0].get("recipe_id") or "?", nodes[0].get("recipe_id") or "?")
    else:
        opening_form = "person"

    imgs = []
    for x in br.get("items", []):
        try:
            f = local(p / "preview", x["img"])
            imgs.append(sha(f)[:10] if f.is_file() else "missing")
        except Exception:
            imgs.append("missing")
    br_dur = sum(max(0.0, _num(x.get("end")) - _num(x.get("start"))) for x in br.get("items", []))

    counts = Counter(e.get("kind", "?") for e in ev if isinstance(e, dict))
    palette = ",".join(f"{k}{v}" for k, v in sorted(counts.items()))
    palette += f"|chip={st.get('chip_kind', '?')}|step={st.get('chip_step', '?')}|pitch={st.get('tick_pitch', '?')}|close={st.get('closing', '?')}|emph={st.get('emphasis', '?')}"

    cover_layout = f"{cover.get('layout', 'none')}|t{cover.get('time', '?')}"
    bgm_name = Path(str(bgm.get("path", ""))).name if bgm else "none"
    fp = {
        "opening_form": opening_form,
        "motion_sequence": ">".join(seq),
        "takeover_layouts": ">".join(tk_layouts) if tk_layouts else "none",
        "broll_assets": f"{len(imgs)}:" + ",".join(sorted(imgs)),
        "cover_layout": cover_layout,
        "bgm": bgm_name,
        "rhythm": f"{len(nodes) / dur * 10:.1f}n/{_captions(p) / dur * 10:.1f}c",
        "sfx_density": f"{(len(ev) / dur):.2f}/s",
        "sfx_palette": palette if ev else "none",
        "footage_ratio": f"{(tk_dur + br_dur) / dur * 100:.1f}%",
        "style_id": style_id or "none",
    }
    return fp


def features(p: Path) -> dict:
    p = Path(p)
    tk, br, pu = cfg(p)
    plan = read(p / "MOTION_PLAN.json")
    audio = read(p / "final/audio/audio_report.json", {}) or {}
    bgm = audio.get("bgm") or {}
    cover = read(p / "final/cover/cover.json", {}) or {}
    layouts = [tk["nodes"].get(n["node_id"], {}).get("layout", n.get("recipe_id")) for n in plan.get("nodes", [])]
    fp = fingerprint(p)
    photos = []
    for x in br.get("items", []):
        try:
            f = local(p / "preview", x["img"])
            photos.append(sha(f))
        except Exception:
            pass
    music = bgm.get("sha256") or Path(str(bgm.get("path", ""))).name or ""
    return dict(opening=fp["opening_form"], layouts=layouts,
                takeovers=[x.get("layout", "rows") for x in tk["nodes"].values()],
                photos=sorted(set(photos)), cover=cover.get("layout"), music=music,
                style_id=fp["style_id"], fp=fp)


def compare(cur: dict, prev: dict, min_diff: int = 5) -> dict:
    """Compare two feature dicts (must carry `fp`; otherwise baseline insufficient)."""
    cf = (cur or {}).get("fp") or {}
    pf = (prev or {}).get("fp") or {}
    if not cf or not pf or not str((prev or {}).get("opening", "")).strip():
        return {"status": "基线不足", "dims_total": 0, "diffs": {}, "same": [], "style_same": False}
    compared = [k for k in DIFF_DIMS if k in cf and k in pf]
    if len(compared) < MIN_COMPARE:
        return {"status": "基线不足", "dims_total": len(compared), "diffs": {}, "same": compared, "style_same": False}
    diffs = {k: {"cur": cf[k], "prev": pf[k]} for k in compared if cf[k] != pf[k]}
    same = [k for k in compared if cf[k] == pf[k]]
    style_same = bool(cf.get("style_id") not in (None, "", "none") and cf.get("style_id") == pf.get("style_id"))
    sim = 0.0
    try:
        sim = round(SequenceMatcher(None, cur.get("layouts", []), prev.get("layouts", [])).ratio(), 2)
    except Exception:
        pass
    dup = len(set(cur.get("photos", [])) & set(prev.get("photos", [])))
    ok = len(diffs) >= min_diff and not style_same
    reason = ""
    if style_same:
        reason = "风格与上期相同（style_id=%s）" % cf.get("style_id")
    elif len(diffs) < MIN_COMPARE:
        reason = f"差异维度过少 {len(diffs)}/{len(compared)}（要求 ≥{MIN_COMPARE}）"
    return {"status": "PASS" if ok else "FAIL", "dims_total": len(compared), "diffs": diffs, "same": same,
            "style_same": style_same, "layout_similarity": sim, "repeated_photos": dup, "reason": reason}


def _load_prev(path: Path) -> tuple[str, dict]:
    path = Path(path).resolve()
    if path.is_dir():
        rec = path / "qa/episode_diff.json"
        if rec.is_file():
            d = read(rec)
            if d.get("features"):
                # 3.5.0 fix: features alone has no `fp`; merge the record's top-level fp so compare() can run
                feat = dict(d["features"])
                feat.setdefault("fp", d.get("fp") or {})
                return path.name, feat
        return path.name, features(path)
    d = read(path)
    return path.parent.parent.name, (d.get("features") or {"fp": d.get("fp", {}), "opening": (d.get("fp") or {}).get("opening_form", "")})


def _append_history(project: Path, data: dict, keep: int = 10):
    hp = project / "qa/episode_history.json"
    rows = []
    if hp.is_file():
        try:
            old = read(hp)
            rows = old.get("episodes", []) if isinstance(old, dict) else old
        except Exception:
            rows = []
    rows = [r for r in rows if not (r.get("episode") == data["episode"] and r.get("fp") == data["fp"])]
    rows.append({"episode": data["episode"], "recorded_at": data["recorded_at"], "style_id": data["style_id"],
                 "fp": data["fp"], "summary": data.get("summary", {})})
    save(hp, {"schema": "bishengyun-episode-history-v2", "episodes": rows[-keep:]})


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--project", type=Path, required=True)
    ap.add_argument("--new", nargs="?", const="", default=None)
    ap.add_argument("--prev", type=Path, action="append", default=[])
    ap.add_argument("--history", type=Path)
    ap.add_argument("--min-diff", type=int, default=5)
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    project = a.project.resolve()
    target = project / "qa/episode_diff.json"
    cur = features(project)
    prevs = list(a.prev)
    if a.history:
        recs = sorted((x for x in a.history.rglob("episode_diff.json") if x.resolve() != target),
                      key=lambda x: x.stat().st_mtime, reverse=True)
        prevs += recs
    comparisons = []
    for pv in prevs[:10]:
        try:
            name, pf = _load_prev(pv)
            comparisons.append(dict(episode=name, **compare(cur, pf, a.min_diff)))
        except Exception as exc:  # unreadable prev should not silently pass
            comparisons.append(dict(episode=str(pv), status="基线不足", reason="上期读取失败 " + str(exc)))
    latest = comparisons[0] if comparisons else None
    data = dict(schema=SCHEMA, episode=a.new or project.name, recorded_at=_dt.datetime.now().isoformat(timespec="seconds"),
                style_id=cur["style_id"], fp=cur["fp"],
                features={k: cur[k] for k in ("opening", "layouts", "takeovers", "photos", "cover", "music", "style_id")},
                comparisons=comparisons, min_dims_changed=a.min_diff, dims=DIFF_DIMS,
                mode="硬门槛：≥5/10 维指纹不同 且 风格不与上期相同；基线不足不拦")
    if a.new is not None or not target.exists():
        if target.exists() and not a.force:
            require(a.new is None, "记录已存在，请加 --force 刷新")
        else:
            save(target, data)
            _append_history(project, data)
    if a.prev or a.history:
        print(f"本期 {data['episode']}  style={cur['style_id']}")
        for i, k in enumerate(DIFF_DIMS):
            if latest and latest.get("diffs") is not None and latest.get("dims_total"):
                cur_v = cur["fp"].get(k)
                if k in (latest.get("diffs") or {}):
                    print(f"  [{i + 1:02d}] {k:<18} 不同   本期 {str(cur_v)[:60]}  ← 上期 {str(latest['diffs'][k]['prev'])[:60]}")
                elif k in (latest.get("same") or []):
                    print(f"  [{i + 1:02d}] {k:<18} 相同   {str(cur_v)[:60]}")
        if latest:
            st = latest.get("status")
            print(f"差异维度 {len(latest.get('diffs') or {})}/{latest.get('dims_total', 0)}（要求 ≥{a.min_diff}）  风格相同={latest.get('style_same')}  布局相似度={latest.get('layout_similarity')}  重复素材={latest.get('repeated_photos')}")
            if st == "基线不足":
                print("RESULT: 基线不足（上期没有可比指纹，本次不拦）")
            else:
                print("RESULT: " + st + ("  " + latest.get("reason", "") if latest.get("reason") else ""))
                if st == "FAIL":
                    return 1
        else:
            print("RESULT: PASS（无上期可比）")
    print(f"record: {target} style={cur['style_id']} dims={len(DIFF_DIMS)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
