"""Plan audible sound events from visible motion — style-driven, budgeted, no synthesis here.

    python build_sfx_plan.py --project <proj> [--out preview/sfx.json]

The per-episode style pack (preview/style.json, see style.py / templates/styles.json) decides WHICH
sound palette the episode uses: per-item chip kind (tick / soft_tick / pop), step, hero/enter/stamp/
closing kinds, tick pitch & gain, and since 3.7.0 a sfx.tier (soft/medium/hard) + sfx.kit_overrides.
Synthesis lives in sfx_synth.py: sfx-kit samples when assets/sfxkit is present (this script annotates
every event with the chosen sound id, its sync offset, play time t_play, rate and speech duck).

Rules kept from 2.6.0 / 3.0.0:
  * every event binds to a visible beat (node chip/row/item, punch, broll in/out, emphasis, closing)
  * events covered by a punch or broll window are dropped per-event (only that window's own events stay)
  * budget: min gap (style, >=0.36s), <=3 events per 0.5s, <=6 per 1.0s; greedy by priority, dropped logged
  * closing chord ONLY when the last punch is explicitly closing=true, time-last and near the end
  * plan carries timeline hashes of the inputs; make_audio refuses a stale plan
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

# GSAP timings mirrored from build_official_preview.py (keep in sync when editing animations)
T_HERO_POP = 0.08
T_HERO_SUB = 0.30
T_WARN_CHIP0, T_WARN_STAG = 0.28, 0.12
T_VS = 0.24
T_NUM_BIG, T_NUM_DING = 0.06, 0.96
T_FLOW_CHIP0, T_FLOW_STAG, T_FLOW_HL0, T_FLOW_HL_STAG = 0.10, 0.16, 0.62, 0.26
T_LIST_ROW0, T_LIST_STAG = 0.08, 0.10
T_FOCUS_ITEM0, T_FOCUS_STAG = 0.28, 0.08
T_STAMP_HIT, T_STAMP_CHIME = 0.10, 0.46
T_TAKEOVER_RISER, T_TAKEOVER_WH = 0.02, 0.52
T_BROLL_OUT_LEAD = -0.18
EMPH_LEAD = 0.16
PIP_TAKEOVER_FOOT_PAD = 0.55
T_CHIP0, T_CHIP_STAG = 0.10, 0.24      # check-chips cascade (animateNode: 0.10 + i*0.24)
T_DOC_RING, T_DOC_HL, T_DOC_BLOCK = 0.34, 0.52, 0.82    # doc-mark: ring draw / marker wipe / red block slam
T_KEYS_KW0, T_KEYS_KW_STAG, T_KEYS_BOX0 = 0.34, 0.30, 0.46   # key-card: marker wipes / takeaway box rise
T_STRIP_LINE0, T_STRIP_LINE_STAG, T_STRIP_SEAL = 0.0, 0.34, 0.46  # paper-strip: strip unroll / seal stamp
CLOSING_WINDOW_S = 2.5

DEFAULT_SFX = {
    "tick_pitch": 1.0, "chord_pitch": 1.0, "gain_scale": 1.0, "min_gap": 0.10,
    "chip_kind": "tick", "chip_step": 1,
    "warn_whoosh": True, "hero": ["whoosh", "pop", "soft_tick"],
    "number": ["impact", "ding"], "flow_highlight": "soft_tick",
    "list_chip": "tick", "focus_whoosh": True,
    "stamp": ["stomp", "chime"], "takeover_enter": ["riser", "whoosh_big"],
    "takeover_item": "tick", "takeover_footer": "ding",
    "question": ["qpop", "wobble"], "emphasis": "marker",
    "broll": ["shutter", "soft_tick"], "closing": "success",
    "section": ["whoosh", "pop"], "chips": "pop",
    "doc": ["whoosh", "marker", "stomp"], "keys": ["marker", "pop", "ding"], "strip": ["whoosh", "pop", "stomp"],
}
PRIORITY = {"slam": 9, "qpop": 9, "success": 9, "impact": 8, "stomp": 8, "vs": 8, "whoosh_big": 7,
            "pop": 6, "whoosh": 6, "riser": 6, "ding": 6, "shutter": 6, "countup": 6, "number-land": 6,
            "wobble": 5, "chime": 5, "marker": 5, "tick": 4, "soft_tick": 3}
MAX_0_5, MAX_1_0 = 3, 6


def split_parts(s, pattern=r"[|｜]"):
    return [x.strip() for x in re.split(pattern, s or "") if x.strip()]


def variant_of(n, takeover_ids):
    if n["node_id"] in takeover_ids:
        return "takeover"
    r = n.get("recipe_id") or n.get("recipe") or ""
    card = ((n.get("reference") or {}).get("card")) if isinstance(n.get("reference"), dict) else None
    if r == "impact-pop":
        return "hero"
    if r == "warning-shake":
        return "warn"
    if r in ("compare-split", "before-after-reveal", "scan-verify"):
        return "versus"
    if r == "counter-roll" or card == "counter-confetti":
        return "number"
    if r in ("connector-flow", "timeline-lock", "seekable-type"):
        return "flow"
    if r in ("stagger-list", "split-reveal", "focus-frame", "spotlight-mask") or card in ("list-reveal", "spotlight-hero-card"):
        if r in ("focus-frame", "spotlight-mask") or card == "spotlight-hero-card":
            return "focus"
        return "list"
    if r == "approval-stamp":
        return "stamp"
    if r == "glass-notification":
        return "toast"
    if r == "section-head":
        return "section"
    if r == "check-chips":
        return "chips"
    if r == "stamp-slam":
        return "stamp"
    if r == "doc-mark":
        return "doc"
    if r == "key-card":
        return "keys"
    if r == "paper-strip":
        return "strip"
    return "hero"


def sfx_style(proj: Path) -> dict:
    try:
        from style import load_pack
        pack = load_pack(proj)
    except Exception:
        pack = {}
    s = dict(DEFAULT_SFX)
    s.update(pack.get("sfx") or {})
    s["style_id"] = pack.get("id", "")
    return s


def covered_by_punch(s, e, punches):
    for p in punches:
        if p["start"] <= s + 0.25 and p["end"] >= e - 0.35:
            return True
    return False


def build(project: Path):
    from core import timeline_hash
    proj = Path(project)
    plan = json.loads((proj / "MOTION_PLAN.json").read_text(encoding="utf-8"))

    def opt(rel, default):
        f = proj / rel
        return json.loads(f.read_text(encoding="utf-8")) if f.is_file() else default

    takeover = opt("preview/takeover.json", {"nodes": {}})
    broll = opt("preview/broll.json", {"items": []})
    punch = opt("preview/punch.json", {"punch": [], "emphasis": []})
    nodes = plan["nodes"]
    takeover_ids = set((takeover.get("nodes") or {}).keys())
    punches = sorted(punch.get("punch", []), key=lambda x: float(x["start"]))
    st = sfx_style(proj)
    gscale = float(st["gain_scale"])
    ev = []

    def add(t, kind, gain=1.0, label="", pan=0.0, idx=None, dur=None):
        if not kind or kind == "none":
            return
        t = round(float(t), 3)
        if t < 0:
            t = 0.0
        item = {"t": t, "kind": kind, "gain": round(float(gain) * gscale, 3), "label": label, "pan": round(float(pan), 2)}
        if idx is not None:
            item["idx"] = int(idx)
        if dur is not None:
            item["dur"] = round(float(dur), 3)
        ev.append(item)

    def step_indices(n, step):
        step = max(1, int(step or 1))
        return list(range(0, max(1, n), step))

    # ---- per-node card sounds ----
    for n in nodes:
        nid = n["node_id"]
        s, e = float(n["start"]), float(n["end"])
        v = variant_of(n, takeover_ids)
        body = n.get("preview_body", "") or ""
        if v == "takeover":
            cfg = (takeover.get("nodes") or {}).get(nid, {})
            cfg_items = cfg.get("items", [])
            out_dur = 0.52
            exit_at = e - out_dur - 0.06
            enter = st.get("takeover_enter") or []
            if len(enter) >= 2:
                add(s + T_TAKEOVER_RISER, enter[0], 1.0, nid + ":riser", idx=0)
                add(s + T_TAKEOVER_WH, enter[1], 1.0, nid + ":enter", idx=0)
            elif len(enter) == 1:
                at = T_TAKEOVER_RISER if enter[0] == "riser" else T_TAKEOVER_WH
                add(s + at, enter[0], 1.0, nid + ":enter", idx=0)
            reveal0 = s + 0.4 + 0.25
            last_reveal = reveal0 + len(cfg_items) * 0.16
            item_kind = st.get("takeover_item", "tick")
            for i, it in enumerate(cfg_items):
                rt = it.get("reveal")
                if not isinstance(rt, (int, float)):
                    rt = reveal0 + i * 0.16
                rt = max(s + 0.37, float(rt))
                last_reveal = max(last_reveal, rt)
                add(rt + 0.04, item_kind, 1.05, f"{nid}:item{i + 1}", pan=(-0.22 if i % 2 == 0 else 0.22), idx=i)
            foot_at = min(exit_at - 0.4, last_reveal + PIP_TAKEOVER_FOOT_PAD)
            if foot_at > last_reveal + 0.1:
                add(foot_at, st.get("takeover_footer", "ding"), 0.8, nid + ":footer", idx=len(cfg_items))
            continue
        if covered_by_punch(s, e, punches):
            continue   # top card is hidden by a punch window; punch owns the sound
        exit_at = max(s + 0.55, e - 0.32)
        if v == "hero":
            kinds = st.get("hero") or ["whoosh", "pop"]
            if len(kinds) == 1:
                add(s + (T_HERO_POP if kinds[0] == "pop" else 0.0), kinds[0], 0.95, nid + ":in", idx=0)
            else:
                times = [0.0, T_HERO_POP, T_HERO_SUB]
                gains = [0.85, 1.0, 0.9]
                for k, kind in enumerate(kinds[:3]):
                    add(s + times[k], kind, gains[k], nid + (":in", ":ribbon", ":sub")[k], idx=min(k, 1))
        elif v == "warn":
            parts = split_parts(body)
            if st.get("warn_whoosh"):
                add(s, "whoosh", 0.8, nid + ":in", pan=-0.15, idx=0)
            chip = st.get("chip_kind", "tick")
            for i in step_indices(len(parts), st.get("chip_step", 1)):
                add(s + T_WARN_CHIP0 + i * T_WARN_STAG, chip, 0.95, f"{nid}:chip{i + 1}", pan=(-0.18 if i % 2 == 0 else 0.18), idx=i)
        elif v == "versus":
            add(s, "whoosh", 0.75, nid + ":in", idx=0)
            add(s + T_VS, st.get("vs", "vs"), 1.0, nid + ":vs", idx=0)
        elif v == "number":
            kinds = st.get("number") or ["impact", "ding"]
            times = [T_NUM_BIG, T_NUM_DING]
            gains = [0.95, 0.75]
            for k, kind in enumerate(kinds[:2]):
                if k and s + times[k] >= exit_at - 0.1:
                    continue
                # 3.7.0: countup 跟着 0→目标 的计数动作走（GUIDE: data-countup + data-number-land）
                add(s + times[k], kind, gains[k], nid + (":num", ":count-end")[k], idx=0,
                    dur=(T_NUM_DING - T_NUM_BIG) if kind == "countup" else None)
        elif v == "flow":
            parts = split_parts(body)
            if len(parts) == 1 and re.search(r"→|->", parts[0]):
                parts = split_parts(parts[0], r"→|->")
            chip = st.get("chip_kind", "tick")
            hl = st.get("flow_highlight", "soft_tick")
            for i in step_indices(len(parts), 1):
                add(s + T_FLOW_CHIP0 + i * T_FLOW_STAG, chip, 0.95, f"{nid}:chip{i + 1}", pan=(-0.2 if i % 2 == 0 else 0.2), idx=i)
                at = s + T_FLOW_HL0 + i * T_FLOW_HL_STAG
                if hl and at + 0.36 < exit_at:
                    add(at, hl, 0.7, f"{nid}:hl{i + 1}", pan=0.0, idx=i)
        elif v == "list":
            parts = split_parts(body)
            chip = st.get("list_chip", st.get("chip_kind", "tick"))
            for i in step_indices(len(parts), st.get("chip_step", 1)):
                add(s + T_LIST_ROW0 + i * T_LIST_STAG, chip, 0.95, f"{nid}:row{i + 1}", pan=(-0.16 if i % 2 == 0 else 0.16), idx=i)
        elif v == "focus":
            items = split_parts(body, r"[|｜·]")
            if st.get("focus_whoosh"):
                add(s, "whoosh", 0.7, nid + ":in", idx=0)
            chip = st.get("chip_kind", "tick")
            for i in step_indices(len(items), st.get("chip_step", 1)):
                add(s + T_FOCUS_ITEM0 + i * T_FOCUS_STAG, chip, 0.9, f"{nid}:item{i + 1}", pan=(-0.16 if i % 2 == 0 else 0.16), idx=i)
        elif v == "section":
            kinds = st.get("section") or ["whoosh", "pop"]
            add(s, kinds[0], 0.8, nid + ":in", idx=0)
            if len(kinds) > 1:
                add(s + 0.10, kinds[1], 0.9, nid + ":num", idx=0)
        elif v == "chips":
            parts = split_parts(body)
            title_only = (not parts)
            items = parts if parts else [n.get("preview_title", "")]
            chip = st.get("chips") or st.get("list_chip", "pop")
            for i in step_indices(len(items), 1):
                add(s + T_CHIP0 + i * T_CHIP_STAG, chip, 0.95, f"{nid}:chip{i + 1}", pan=(-0.18 if i % 2 == 0 else 0.18), idx=i)
        elif v == "stamp":
            kinds = st.get("stamp") or ["stomp", "chime"]
            times = [T_STAMP_HIT, T_STAMP_CHIME]
            gains = [1.0, 0.7]
            for k, kind in enumerate(kinds[:2]):
                add(s + times[k], kind, gains[k], nid + (":seal", ":note")[k], idx=0)
        elif v == "doc":
            kinds = st.get("doc") or ["whoosh", "marker", "stomp"]
            times = [0.0, T_DOC_HL, T_DOC_BLOCK]
            gains = [0.8, 0.85, 1.0]
            for k, kind in enumerate(kinds[:3]):
                add(s + times[k], kind, gains[k], nid + (":in", ":mark", ":slam")[k], idx=0)
        elif v == "keys":
            kinds = st.get("keys") or ["marker", "pop", "ding"]
            body_txt = n.get("preview_body", "") or ""
            kws = len(re.findall(r"\*[^*]+\*", body_txt))
            add(s, "pop", 0.8, nid + ":in", idx=0)
            for i in range(kws):
                add(s + T_KEYS_KW0 + i * T_KEYS_KW_STAG, kinds[0], 0.75, f"{nid}:mark{i + 1}", pan=(-0.14 if i % 2 == 0 else 0.14), idx=i)
            if kws and (n.get("preview_title") or "").strip():
                box_at = s + T_KEYS_BOX0 + kws * T_KEYS_KW_STAG
                add(box_at, kinds[1], 0.9, nid + ":box", idx=kws)
                if len(kinds) > 2:
                    add(box_at + 0.16, kinds[2], 0.65, nid + ":take", idx=kws)
        elif v == "strip":
            kinds = st.get("strip") or ["whoosh", "pop", "stomp"]
            rows = len(split_parts(n.get("preview_title", ""), r"[|｜]")) or 1
            rows = min(2, rows)
            add(s, kinds[0], 0.8, nid + ":in", idx=0)
            for i in range(1, rows):   # line 1 rides the unroll whoosh; later strips pop as they land
                add(s + T_STRIP_LINE0 + i * T_STRIP_LINE_STAG + 0.03, kinds[1], 0.9, f"{nid}:line{i + 1}", pan=(-0.12 if i % 2 == 0 else 0.12), idx=i)
            seal_at = s + (rows - 1) * T_STRIP_LINE_STAG + T_STRIP_SEAL
            add(seal_at, kinds[2], 0.95, nid + ":seal", idx=0)
            add(seal_at + 0.16, "chime", 0.55, nid + ":seal-tone", idx=0)
        else:
            add(s, "pop", 0.8, nid + ":toast", pan=0.2, idx=0)

    # ---- punch (big text / question) ----
    duration = float(plan["timeline_duration"])
    max_punch_end = max([float(q["end"]) for q in punches], default=0.0)
    for p in punches:
        pid = p.get("id", "punch")
        st_t, en = float(p["start"]), float(p["end"])
        if p.get("type") == "question":
            kinds = st.get("question") or ["qpop", "wobble"]
            offsets = [0.06, 0.58]
            gains = [1.0, 0.75]
            for k, kind in enumerate(kinds[:2]):
                add(st_t + offsets[k], kind, gains[k], pid + (":qpop", ":wobble")[k], idx=k)
            if en - st_t > 2.5 and "wobble" in kinds:
                add(st_t + 2.0, "wobble", 0.55, pid + ":wobble2", idx=2)
        else:
            add(st_t + 0.02, "slam", 1.0, pid + ":slam", idx=0)
            if p.get("closing") is True and abs(en - max_punch_end) < 0.001 and en >= duration - CLOSING_WINDOW_S and en - st_t > 1.0:
                add(en - 0.52, st.get("closing", "success"), 0.85, pid + ":end-chord", idx=1)

    # ---- b-roll photo inserts ----
    for b in broll.get("items", []):
        kinds = st.get("broll") or ["shutter", "soft_tick"]
        if kinds:
            add(float(b["start"]), kinds[0], 0.85, b.get("id", "broll") + ":in", idx=0)
        if len(kinds) > 1:
            add(float(b["end"]) + T_BROLL_OUT_LEAD, kinds[1], 0.6, b.get("id", "broll") + ":out", idx=1)

    # ---- caption keyword emphasis ----
    em_kind = st.get("emphasis", "marker")
    if em_kind and em_kind != "none":
        for k, em in enumerate(punch.get("emphasis", [])):
            add(float(em.get("start", 0)), em_kind, 0.8, f"emph-{em.get('idx', k + 1)}", idx=k % 4)

    # ---- window / occlusion / budget ----
    windows = {n["node_id"]: n for n in nodes}
    highlights = {p.get("id", "punch"): p for p in punches}
    min_gap = max(0.05, float(st.get("min_gap", 0.10)))

    def during(x, t):
        return float(x["start"]) <= t < float(x["end"])

    def prio(v):
        if v["label"].endswith(":end-chord"):
            return 10
        return PRIORITY.get(v["kind"], 4)

    keep, dropped = [], []
    for v in sorted(ev, key=lambda v: (-prio(v), v["t"])):
        t = v["t"]
        label = v["label"].split(":")[0]
        reason = None
        if t >= duration - 0.1:
            reason = "out_of_range"
        elif label in windows and not during(windows[label], t):
            reason = "outside_node"
        elif label in highlights and not during(highlights[label], t):
            reason = "outside_punch"
        elif any(during(p, t) for p in punches) and label not in highlights:
            reason = "punch_hidden"
        elif any(during(b, t) for b in broll["items"]) and not any(label == b.get("id", "broll") for b in broll["items"]):
            reason = "broll_hidden"
        elif any(abs(t - q["t"]) < min_gap - 1e-6 for q in keep):
            reason = "min_gap"
        elif sum(1 for q in keep if 0 <= t - q["t"] < 0.5) >= MAX_0_5:
            reason = "density(0.5s)"
        elif sum(1 for q in keep if 0 <= t - q["t"] < 1.0) >= MAX_1_0:
            reason = "density(1.0s)"
        if reason:
            dropped.append({"t": t, "kind": v["kind"], "label": v["label"], "reason": reason})
            continue
        keep.append(v)

    events = sorted(keep, key=lambda x: x["t"])
    # ---- 3.7.0: sfx-kit 选音 + 落点（sync.at）+ 让位（under_voiceover_db） ----
    tier = st.get("tier") if st.get("tier") in ("soft", "medium", "hard") else "medium"
    overrides = st.get("kit_overrides") if isinstance(st.get("kit_overrides"), dict) else {}
    kit_used = 0
    try:
        import sfxkit
        if sfxkit.available():
            cues = sfxkit.speech_windows(proj)
            for x in events:
                if sfxkit.annotate(x, tier, overrides, in_speech=sfxkit.in_speech(float(x["t"]), cues)):
                    kit_used += 1
    except Exception:
        kit_used = 0
    return {
        "schema": "bishengyun-sfx-plan-v3",
        "style_id": st.get("style_id", ""),
        "note": "由 build_sfx_plan.py 生成：每条音效绑定一个可见拍点；音色/组合由 preview/style.json 风格包决定；"
                "3.7.0 起带 sfx-kit 选音（sid/t_play/rate/duck_db）；合成为 sfx_synth.py（kit 采样，缺库回落合成）。",
        "sfx_style": {k: st.get(k) for k in ("tick_pitch", "chord_pitch", "gain_scale", "min_gap", "chip_kind",
                                             "chip_step", "takeover_item", "closing", "question", "broll", "emphasis",
                                             "tier", "kit_overrides")},
        "tier": tier,
        "kit": {"available": bool(kit_used), "resolved": kit_used, "events": len(events)},
        "duration": duration,
        "timeline": timeline_hash(proj),
        "count": len(events),
        "budget": {"min_gap_s": min_gap, "max_per_0_5s": MAX_0_5, "max_per_1_0s": MAX_1_0, "closing_window_s": CLOSING_WINDOW_S},
        "events": events,
        "dropped": dropped,
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--project", required=True)
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    proj = Path(a.project).resolve()
    plan = build(proj)
    out = Path(a.out).resolve() if a.out else proj / "preview/sfx.json"
    out.write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
    kinds = {}
    for x in plan["events"]:
        kinds[x["kind"]] = kinds.get(x["kind"], 0) + 1
    print(f"wrote {out} style={plan['style_id']} events={plan['count']} dropped={len(plan['dropped'])} kinds={kinds}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
