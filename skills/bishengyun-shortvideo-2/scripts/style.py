"""Per-episode creative direction (look + sound). Picks a style pack that recent episodes did not use.

    python style.py --project <proj> [--style <id>] [--history <dir> ...]
    python style.py --list

Design: differentiation must be structural, not just different words.
  - motion: opening form, recipe palette for each semantic, takeover layout map, fx density, broll budget
  - sound : sfx pack (tick pitch/gain, which kinds play on hero/chips/number/list/stamp/takeover/closing)
  - cover: top/bottom layout, bgm suggestion
3.4.0: content-first judging.  Each pack declares `content_fit` (keywords it suits + avoid words).
`recommend(text)` scores every pack against the spoken script (SRT text); `pick_style` takes the best
scoring pack that is not the previous episode's (chosen_by="content", with matched words recorded).
When the script gives no signal (all scores 0 or no SRT yet) it falls back to the structural
"most different from previous / least recently used" rule.  --style still overrides everything.
Written to preview/style.json as a pinned copy so later scripts do not depend on templates changing.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

from core import ROOT, read, save, require, sha

STYLES = ROOT / "templates" / "styles.json"
SCHEMA = "bishengyun-style-v1"


def load_styles(path: Path | None = None) -> list[dict]:
    data = read(path or STYLES)
    styles = data.get("styles", []) if isinstance(data, dict) else []
    require(len(styles) >= 2, "templates/styles.json 至少需要 2 个风格包")
    ids = [s["id"] for s in styles]
    require(len(set(ids)) == len(ids), "styles.json 风格 id 重复")
    return styles


def by_id(style_id: str, path: Path | None = None) -> dict:
    for s in load_styles(path):
        if s["id"] == style_id:
            return s
    raise ValueError("未知风格 " + style_id)


def _history_projects(dirs) -> list[Path]:
    """Expand history roots (project dirs or folders of projects) into existing project dirs, newest first."""
    out: dict[str, Path] = {}
    for d in dirs or []:
        root = Path(d).expanduser().resolve()
        if not root.exists():
            continue
        cands = [root]
        # folder of sibling projects (one or two levels)
        for pat in ("*/preview/style.json", "*/qa/episode_diff.json", "*/*/preview/style.json", "*/*/qa/episode_diff.json"):
            for f in root.glob(pat):
                cands.append(f.parent.parent)
        for c in cands:
            if (c / "preview/style.json").is_file() or (c / "qa/episode_diff.json").is_file():
                out[str(c)] = c
    def stamp(p: Path) -> float:
        vals = []
        for f in ("preview/style.json", "qa/episode_diff.json"):
            fp = p / f
            if fp.is_file():
                vals.append(fp.stat().st_mtime)
        return max(vals) if vals else 0.0
    return sorted(out.values(), key=stamp, reverse=True)


def history_style(proj: Path) -> tuple[str, str]:
    """Return (style_id, source) recorded for a project; empty strings if unknown."""
    sp = proj / "preview/style.json"
    if sp.is_file():
        try:
            sid = read(sp).get("style_id") or ""
            if sid:
                return sid, "preview/style.json"
        except Exception:
            pass
    ep = proj / "qa/episode_diff.json"
    if ep.is_file():
        try:
            d = read(ep)
            sid = (d.get("features") or {}).get("style_id") or d.get("style_id") or ""
            if sid:
                return sid, "qa/episode_diff.json"
        except Exception:
            pass
    return "", ""


def srt_text(project: Path) -> str:
    """Plain text of a project's spoken script (SRT), empty when not copied yet."""
    f = Path(project) / "edit/script-aligned.srt"
    if not f.is_file():
        return ""
    out = []
    for line in f.read_text(encoding="utf-8-sig", errors="ignore").splitlines():
        t = line.strip()
        if not t or t.isdigit() or "-->" in t:
            continue
        out.append(t)
    return "\n".join(out)


def recommend(text: str, styles: list[dict] | None = None) -> list[dict]:
    """Score every style pack against the script text.  Returns rows sorted best-first:
    {style_id, name, score, hits[], avoid_hits[], positive, label}.  Deterministic."""
    styles = styles or load_styles()
    text = text or ""
    n = max(1, len(text))
    rows = []
    for s in styles:
        fit = s.get("content_fit") or {}
        hits, pos = [], 0.0
        for kw in fit.get("keywords", []):
            c = text.count(kw)
            if c:
                # long / specific words weigh more; repeated hits give diminishing returns
                w = 1.0 + 0.22 * max(0, len(kw) - 2)
                pos += w * (1 + min(c - 1, 4) * 0.45)
                hits.append((kw, c))
        avoid = [(kw, text.count(kw)) for kw in fit.get("avoid", []) if text.count(kw)]
        pen = sum(1.6 * (1 + min(c - 1, 2) * 0.4) for _, c in avoid)
        hits.sort(key=lambda x: (-(1.0 + 0.22 * max(0, len(x[0]) - 2)) * (1 + min(x[1] - 1, 4) * 0.45), -x[1], x[0]))
        rows.append(dict(style_id=s["id"], name=s.get("name", s["id"]), label=fit.get("label", s.get("mood", "")),
                         score=round(max(0.0, pos - pen) * 30.0 / n * 10.0 + (pos - pen), 2),
                         raw=round(pos - pen, 2),
                         hits=[k for k, _ in hits[:8]], hit_counts={k: c for k, c in hits[:8]},
                         avoid_hits=[k for k, _ in avoid]))
    rows.sort(key=lambda r: (-r["raw"], r["style_id"]))
    return rows


def recommend_project(project: Path, styles: list[dict] | None = None) -> list[dict]:
    return recommend(srt_text(Path(project)), styles)


def _diff_score(pack: dict, prev: dict | None) -> int:
    """How different a pack looks/sounds from the previous one (structural fields only)."""
    if not prev:
        return 0
    def f(p):
        tk = p.get("takeover") or {}
        sf = p.get("sfx") or {}
        return (tuple(tk.get("layouts", {}).values()), (p.get("opening") or {}).get("mode"),
                p.get("question_mode"), (p.get("closing") or {}).get("mode"),
                tuple((p.get("recipes") or {}).get(k, []) for k in ("warning", "number", "question", "list", "result")),
                sf.get("chip_kind"), sf.get("chip_step"), sf.get("closing"), sf.get("hero"),
                sf.get("number"), sf.get("stamp"), sf.get("takeover_enter"), sf.get("takeover_item"),
                sf.get("takeover_footer"), sf.get("question"), sf.get("broll"), sf.get("emphasis"),
                sf.get("tick_pitch"), sf.get("chord_pitch"), sf.get("gain_scale"), sf.get("min_gap"),
                p.get("fx_stride"), (p.get("broll") or {}).get("seconds"), (p.get("cover") or {}).get("layout"),
                (p.get("bgm") or {}).get("suggest"))
    a, b = f(pack), f(prev)
    return sum(1 for x, y in zip(a, b) if x != y)


def pick_style(project: Path, history=None, requested: str | None = None, content: str | None = None) -> dict:
    """Decide the style for `project`. Deterministic for a given history."""
    styles = load_styles()
    ids = [s["id"] for s in styles]
    projects = _history_projects(history)
    hist = []
    for hp in projects:
        sid, src = history_style(hp)
        if sid in ids and hp.resolve() != project.resolve():
            hist.append({"project": hp.name, "style_id": sid, "source": src})
    prev = hist[0]["style_id"] if hist else ""
    text = content if content is not None else srt_text(project)
    rec = recommend(text, styles) if (text or "").strip() else []
    picked_from = ""
    if requested:
        require(requested in ids, f"未知风格 {requested}，可选：{', '.join(ids)}")
        sid, how, reason = requested, "manual", "手动指定 --style"
    elif rec and rec[0]["raw"] > 0:
        # content-first: the best matching pack that is not the previous episode's style
        allowed = [r for r in rec if r["style_id"] != prev]
        if allowed and allowed[0]["raw"] > 0:
            best = allowed[0]
            sid, how = best["style_id"], "content"
            hit_txt = "、".join(best["hits"][:5]) or "无"
            reason = f"内容判断：像「{best['label']}」——命中 {hit_txt}（得分 {best['raw']}）"
            if rec[0]["style_id"] == prev:
                runner = next((r for r in rec[1:] if r["style_id"] != prev and r["raw"] > 0), None)
                reason += f"；上一期「{prev}」也合适但不连用，改取次优" + (f"（{runner['style_id']} {runner['raw']}）" if runner else "")
            picked_from = "content"
        else:
            best = rec[0]
            sid, how = best["style_id"], "content"
            reason = f"内容判断：全部候选都只匹配到上一期「{prev}」，保留 {best['label']} 以免误判"
            picked_from = "content"
    elif not hist:
        # no history and no content signal: derive from project name so unrelated projects still start differently
        idx = int(hashlib.sha1(project.name.encode("utf-8")).hexdigest()[:8], 16) % len(ids)
        sid, how, reason = ids[idx], "auto", "无历史记录且口播无明显风格信号：按工程名散列选风格"
    else:
        # never the previous style; prefer the candidate most different from it in look & sound; tie-break LRU
        last_seen = {}
        for i, h in enumerate(hist):  # hist is newest first; bigger index = older
            last_seen.setdefault(h["style_id"], i)
        prev_pack = next((s for s in styles if s["id"] == prev), None)
        order = [s for s in styles if s["id"] != prev]
        order.sort(key=lambda s: (-_diff_score(s, prev_pack), -last_seen.get(s["id"], len(hist) + ids.index(s["id"])), ids.index(s["id"])))
        best = order[0]
        sid, how = best["id"], "auto"
        reason = f"口播无明显风格信号，避开上一期「{prev or '无'}」，按与上期观感/音色差异排序取 {_diff_score(best, prev_pack)} 项不同（同分取最久未用）"
    pack = next(s for s in styles if s["id"] == sid)
    record = {
        "schema": SCHEMA,
        "style_id": sid,
        "name": pack["name"],
        "mood": pack.get("mood", ""),
        "chosen_by": how,
        "previous_style": prev,
        "reason": reason,
        "recommend": [dict(style_id=r["style_id"], name=r["name"], raw=r["raw"], hits=r["hits"][:5], label=r["label"]) for r in rec[:6]] if rec else [],
        "content_chars": len(text or ""),
        "history_seen": hist[:10],
        "signature": hashlib.sha256(json.dumps(pack, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()[:12],
        "pack": pack,
    }
    return record


def choose(project: Path, history=None, requested: str | None = None, content: str | None = None) -> dict:
    """Pick + persist preview/style.json (only when missing or explicitly asked via requested)."""
    project = Path(project).resolve()
    out = project / "preview/style.json"
    if requested is None and out.is_file():
        rec = read(out)
        require(rec.get("style_id") in [s["id"] for s in load_styles()], "preview/style.json 风格无效，请用 --style 重选")
        return rec
    rec = pick_style(project, history=history, requested=requested, content=content)
    save(out, rec)
    return rec


def load_pack(project: Path) -> dict:
    """Pinned style pack of a project (falls back to the first style when no style.json)."""
    p = Path(project) / "preview/style.json"
    if p.is_file():
        try:
            rec = read(p)
            if isinstance(rec.get("pack"), dict) and rec["pack"].get("id"):
                return rec["pack"]
        except Exception:
            pass
    return load_styles()[0]


def style_id(project: Path) -> str:
    p = Path(project) / "preview/style.json"
    if p.is_file():
        try:
            return read(p).get("style_id") or ""
        except Exception:
            return ""
    return ""


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--project", type=Path)
    ap.add_argument("--style", default=None)
    ap.add_argument("--history", action="append", default=[])
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--recommend", action="store_true", help="只打分不改文件（读 --project 的 SRT 或 --text）")
    ap.add_argument("--text", default=None, help="直接给口播文本做风格推荐")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    if a.list:
        for s in load_styles():
            print(s["id"], "|", s["name"], "|", s.get("mood", ""), "| theme", s.get("theme", "night"), "| layouts", s["takeover"]["layouts"], "| sfx", s["sfx"].get("chip_kind"), s["sfx"].get("closing"))
        return 0
    if a.recommend:
        require(a.project is not None or a.text is not None, "需要 --project 或 --text")
        text = a.text if a.text is not None else srt_text(a.project.resolve())
        rows = recommend(text)
        if a.json:
            print(json.dumps(rows, ensure_ascii=False, indent=2))
        else:
            print("口播字数", len(text or ""), "→ 风格推荐（得分=命中词加权）")
            for i, r in enumerate(rows, 1):
                print(f"{i}. {r['style_id']:<15} {r['name']:<6} raw {r['raw']:>6}  「{r['label']}」 命中 {'、'.join(r['hits'][:5]) or '—'}  禁区 {('、'.join(r['avoid_hits']) or '—')}")
        return 0
    require(a.project is not None, "需要 --project 或 --list")
    rec = choose(a.project.resolve(), history=a.history, requested=a.style)
    print(json.dumps({k: rec[k] for k in ("style_id", "name", "chosen_by", "previous_style", "reason", "signature")}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, KeyError, OSError) as exc:
        sys.exit("风格未选定 " + str(exc))
