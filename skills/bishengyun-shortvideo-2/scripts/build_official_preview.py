#!/usr/bin/env python3
"""Build the official seekable GSAP preview for this project.

V2 top-band redesign: every recipe gets its own geometry, palette and entrance
(hero ribbon / warning bar / versus panels / big number / flow chips / checklist
rows / viewfinder frame / approval stamp) instead of one shared white card.

Inputs: ../MOTION_PLAN.json, ../edit/script-aligned.srt
Output: ./index.html (self-contained data; local ./runtime/gsap.min.js and ./../edit/rough_cut_v3.mp4)
"""
from __future__ import annotations

import argparse,shutil
from core import ROOT,validate,read,save,inputs,require
import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROJ = HERE.parent


def to_sec(ts: str) -> float:
    ts = ts.strip().replace(",", ".")
    h, m, s = ts.split(":")
    return int(h) * 3600 + int(m) * 60 + float(s)


def parse_srt(path: Path) -> list[dict]:
    raw = path.read_text(encoding="utf-8-sig").replace("\r\n", "\n")
    out = []
    for block in [b for b in re.split(r"\n\s*\n", raw.strip()) if b.strip()]:
        lines = [l.rstrip() for l in block.splitlines()]
        timing = next((l for l in lines if "-->" in l), None)
        if not timing:
            continue
        a, b = (p.strip().split()[0] for p in timing.split("-->", 1))
        out.append({"start": to_sec(a), "end": to_sec(b),
                    "text": "\n".join(lines[lines.index(timing) + 1:]).strip()})
    return out


HTML = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>毕昇云 · 成片预览</title>
<script src="runtime/gsap.min.js"></script>
<style>
  :root {
    --accent: #2F7DF4;
    --ink: #16202e;
    --amber: #FF9A3C;
    --orange: #FF8A2B;
    --font-stack: "Microsoft YaHei", "PingFang SC", "Hiragino Sans GB", "Noto Sans CJK SC", sans-serif;
  }
  * { box-sizing: border-box; }
  html, body { margin: 0; height: 100%; background: #0b0e13; overflow: hidden; font-family: var(--font-stack); }
  #viewport { position: relative; width: 100vw; height: 100vh; display: flex; align-items: center; justify-content: center; }
  #stage {
    position: relative; width: 720px; height: 1272px; overflow: hidden; background: #000;
    transform-origin: center center; flex: none;
  }
  /* Camera layer: only the media layer scales; overlays stay fixed. */
  #media { position: absolute; inset: 0; width: 720px; height: 1272px; overflow: hidden; }
  #vid { position: absolute; inset: 0; width: 720px; height: 1272px; object-fit: contain; }

  /* Visual FX (adapted from text-motion-video), masked strictly to safe bands:
     top 0..22% and bottom 86..100%. Presenter face and torso stay clear. */
  #fxLayer {
    position: absolute; inset: 0; pointer-events: none; overflow: hidden;
    -webkit-mask-image: linear-gradient(180deg, #000 0%, #000 16%, transparent 22%, transparent 86%, #000 100%);
    mask-image: linear-gradient(180deg, #000 0%, #000 16%, transparent 22%, transparent 86%, #000 100%);
  }
  /* Zero CSS filter blur: gradients render identically but keep frame capture fast. */
  .glow { position: absolute; border-radius: 50%; pointer-events: none; }
  #fxGrid {
    position: absolute; inset: 0;
    background-image: linear-gradient(rgba(47,125,244,0.34) 1px, transparent 1px),
                      linear-gradient(90deg, rgba(47,125,244,0.34) 1px, transparent 1px);
    background-size: 48px 48px;
    opacity: 0.75;
  }
  #fxBeam {
    position: absolute; top: 26px; left: -840px; width: 840px; height: 300px; opacity: 0;
    background: linear-gradient(105deg, transparent 16%, rgba(47,125,244,0.30) 44%, rgba(110,193,255,0.16) 56%, rgba(255,138,43,0.12) 64%, transparent 84%);
  }
  .fx-particle { position: absolute; width: 10px; height: 10px; border-radius: 50%; opacity: 0; }
  .fx-ring { position: absolute; border-radius: 50%; border: 3px solid rgba(47,125,244,0.65); opacity: 0; }
  .fx-halo {
    position: absolute; top: 40px; left: 26px; width: 668px; height: 280px; opacity: 0;
    background: radial-gradient(ellipse at center, rgba(47,125,244,0.42) 0%, rgba(110,193,255,0.22) 42%, rgba(255,138,43,0.10) 60%, transparent 76%);
  }

  /* Top safe band: y 28..278 of 1272, above the presenter's head. */
  #cards { position: absolute; inset: 0; pointer-events: none; }
  .motion { position: absolute; opacity: 0; visibility: hidden; font-family: var(--font-stack); }
  .tag {
    display: inline-block; font-size: 16px; font-weight: 800; letter-spacing: .06em;
    padding: 3px 11px; border-radius: 999px; line-height: 1.25; white-space: nowrap;
    box-shadow: 0 4px 12px rgba(0,0,0,0.28);
  }
  .shadow-text { text-shadow: 0 2px 10px rgba(0,0,0,0.88), 0 0 2px rgba(0,0,0,0.95); }

  /* A. hero ribbon (impact-pop) */
  .v-hero { left: 0; right: 0; top: 52px; display: flex; flex-direction: column; align-items: center; }
  .v-hero .hero-tag .tag { font-size: 17px; padding: 4px 14px; }
  .v-hero .hero-ribbon {
    position: relative; overflow: hidden;
    margin-top: 12px; padding: 11px 42px; border-radius: 8px;
    background: linear-gradient(100deg, #1d63d0 0%, #2F7DF4 56%, #ff8a2b 112%);
    box-shadow: 0 16px 40px rgba(0,0,0,0.46), inset 0 1px 0 rgba(255,255,255,0.35);
    transform: skewX(-4deg);
  }
  .v-hero .hero-sheen { position: absolute; top: -30%; bottom: -30%; left: 0; width: 76px; opacity: 0; pointer-events: none;
    background: linear-gradient(100deg, transparent, rgba(255,255,255,0.58), transparent); transform: skewX(-20deg); }
  .v-hero .hero-spark { position: absolute; top: -5px; right: -5px; width: 16px; height: 16px; opacity: 0; pointer-events: none;
    background: #ffd35c; clip-path: polygon(50% 0, 61% 39%, 100% 50%, 61% 61%, 50% 100%, 39% 61%, 0 50%, 39% 39%); }
  .v-hero .hero-title {
    display: block; transform: skewX(4deg);
    font-size: 46px; font-weight: 800; letter-spacing: .05em; line-height: 1.15; color: #fff;
    text-shadow: 0 3px 12px rgba(0,0,0,0.38); white-space: nowrap;
  }
  .v-hero .hero-sub {
    margin-top: 14px; font-size: 23px; font-weight: 700; color: #fff;
    background: rgba(8,12,18,0.78); border: 1px solid rgba(255,255,255,0.16);
    padding: 7px 18px; border-radius: 999px; text-shadow: 0 2px 6px rgba(0,0,0,0.6);
    white-space: nowrap;
  }

  /* B. warning bar (warning-shake) */
  .v-warn {
    left: 34px; right: 34px; top: 54px; border-radius: 12px; overflow: hidden;
    background: rgba(28,18,7,0.94); border: 2px solid #ff9a3c;
    box-shadow: 0 18px 44px rgba(0,0,0,0.5);
  }
  .v-warn .warn-stripes {
    height: 9px; background: repeating-linear-gradient(45deg, #ffb020 0 12px, #22160a 12px 24px);
  }
  .v-warn .warn-body { padding: 13px 18px 15px; display: flex; flex-direction: column; gap: 9px; }
  .v-warn .warn-head { display: flex; align-items: center; gap: 10px; }
  .v-warn .warn-badge {
    width: 32px; height: 32px; border-radius: 50%; background: #ffb020; color: #1c1207;
    font-size: 22px; font-weight: 900; display: flex; align-items: center; justify-content: center; flex: none;
  }
  .v-warn .warn-title { font-size: 30px; font-weight: 800; color: #ffc266; line-height: 1.2; text-shadow: 0 2px 8px rgba(0,0,0,0.5); }
  .v-warn .warn-items { display: flex; flex-wrap: wrap; gap: 7px; }
  .v-warn .warn-chip {
    font-size: 19px; font-weight: 700; color: #ffe2bd; line-height: 1.3;
    background: rgba(255,138,43,0.16); border: 1px solid rgba(255,170,80,0.46);
    padding: 4px 11px; border-radius: 6px; white-space: nowrap;
  }

  /* C. versus panels (compare-split) */
  .v-versus { left: 34px; right: 34px; top: 34px; display: flex; flex-direction: column; align-items: center; }
  .v-versus .vs-head { display: flex; align-items: center; gap: 10px; margin-bottom: 12px; }
  .v-versus .vs-title { font-size: 26px; font-weight: 800; color: #fff; text-shadow: 0 2px 10px rgba(0,0,0,0.88), 0 0 2px rgba(0,0,0,0.95); white-space: nowrap; }
  .v-versus .vs-row { position: relative; display: flex; align-items: stretch; justify-content: center; gap: 46px; width: 100%; }
  .v-versus .vs-panel {
    flex: 1; max-width: 282px; min-height: 128px; border-radius: 14px;
    display: flex; align-items: center; justify-content: center; text-align: center;
    padding: 10px 12px; font-size: 22px; font-weight: 800; line-height: 1.34;
    box-shadow: 0 14px 34px rgba(0,0,0,0.4); white-space: nowrap;
  }
  .v-versus .vs-panel.left { background: rgba(238,242,247,0.96); color: #475569; border: 2px solid rgba(255,255,255,0.55); }
  .v-versus .vs-panel.right { background: linear-gradient(140deg, #2F7DF4, #1d5fd0); color: #fff; border: 2px solid rgba(170,212,255,0.85); }
  .v-versus .vs-ring { position: absolute; left: 50%; top: 50%; width: 58px; height: 58px; margin: -29px 0 0 -29px; border-radius: 50%; border: 3px solid rgba(255,179,71,0.9); opacity: 0; pointer-events: none; z-index: 1; }
  .v-versus .vs-badge {
    position: absolute; left: 50%; top: 50%; width: 58px; height: 58px; margin: -29px 0 0 -29px;
    border-radius: 50%; background: #fff; color: #1d63d0; border: 4px solid #ff8a2b;
    display: flex; align-items: center; justify-content: center; font-size: 20px; font-weight: 900;
    box-shadow: 0 8px 20px rgba(0,0,0,0.45); z-index: 2;
  }

  /* D. big number (counter-roll) */
  .v-number { top: 46px; width: 660px; padding: 0 10px; display: flex; flex-direction: column; }
  .v-number.side-left { left: 20px; align-items: flex-start; }
  .v-number.side-right { right: 20px; align-items: flex-end; text-align: right; }
  .v-number .num-head { display: flex; align-items: center; gap: 10px; }
  .v-number .num-title { font-size: 27px; font-weight: 800; color: #fff; text-shadow: 0 2px 10px rgba(0,0,0,0.88), 0 0 2px rgba(0,0,0,0.95); white-space: nowrap; }
  .v-number .num-main { display: flex; align-items: baseline; gap: 10px; margin-top: 2px; }
  .v-number .num-big { font-size: 96px; font-weight: 900; line-height: 1; color: #ffb347; letter-spacing: -0.02em; text-shadow: 0 6px 24px rgba(255,138,43,0.5), 0 3px 0 rgba(0,0,0,0.5); }
  .v-number .num-unit { font-size: 28px; font-weight: 800; color: #fff; text-shadow: 0 2px 10px rgba(0,0,0,0.88); white-space: nowrap; }
  .v-number .num-desc {
    margin-top: 8px; display: inline-block; font-size: 21px; font-weight: 700; color: #f1f5f9;
    background: rgba(8,12,18,0.74); border: 1px solid rgba(255,255,255,0.14);
    padding: 6px 14px; border-radius: 8px; white-space: nowrap;
  }
  .v-number .num-glow { position: absolute; left: 6px; top: 40px; width: 260px; height: 120px; border-radius: 50%; opacity: 0; pointer-events: none;
    background: radial-gradient(closest-side, rgba(255,138,43,0.45), transparent 72%); }
  .v-number.side-right .num-glow { left: auto; right: 6px; }
  .v-number .num-rule { position: absolute; left: 10px; right: 10px; bottom: -22px; height: 5px; border-radius: 3px; background: linear-gradient(90deg, #2F7DF4, #6ec1ff 60%, #ff8a2b); transform-origin: left center; }
  .v-number.side-right .num-rule { transform-origin: right center; }
  .v-number .num-tick { position: absolute; bottom: -22px; left: 10px; width: 14px; height: 5px; border-radius: 3px; background: #fff; box-shadow: 0 0 12px rgba(255,255,255,0.9); opacity: 0; }

  /* E. flow chips (connector-flow) */
  .v-flow { left: 34px; right: 34px; top: 50px; display: flex; flex-direction: column; align-items: center; }
  .v-flow .flow-head { display: flex; align-items: center; gap: 10px; }
  .v-flow .flow-title { font-size: 28px; font-weight: 800; color: #fff; text-shadow: 0 2px 10px rgba(0,0,0,0.88), 0 0 2px rgba(0,0,0,0.95); white-space: nowrap; }
  .v-flow .flow-track { display: flex; align-items: center; justify-content: center; gap: 7px; margin-top: 20px; width: 100%; }
  .v-flow .flow-chip {
    display: flex; align-items: center; gap: 7px; padding: 12px 14px; border-radius: 10px;
    background: #fff; color: #1e293b; font-size: 21px; font-weight: 800; line-height: 1.2;
    box-shadow: 0 10px 24px rgba(0,0,0,0.38); white-space: nowrap;
  }
  .v-flow .flow-chip b { display: flex; align-items: center; justify-content: center; width: 24px; height: 24px; border-radius: 50%; background: #2F7DF4; color: #fff; font-size: 15px; font-weight: 900; flex: none; }
  .v-flow.causal .flow-chip { background: rgba(28,18,7,0.92); color: #ffe2bd; border: 1px solid rgba(255,170,80,0.5); }
  .v-flow.causal .flow-chip b { background: #ff8a2b; color: #1c1207; }
  .v-flow .flow-arrow { font-size: 28px; font-weight: 900; color: #ffb347; line-height: 1; text-shadow: 0 2px 6px rgba(0,0,0,0.6); }
  .v-flow .flow-rule { position: relative; margin-top: 18px; width: 100%; height: 4px; border-radius: 2px; background: linear-gradient(90deg, transparent, #6ec1ff 28%, #ff8a2b 72%, transparent); transform-origin: center; }
  .v-flow .flow-run { position: absolute; left: 0; top: -4px; width: 12px; height: 12px; border-radius: 50%; opacity: 0; background: #ffb347; box-shadow: 0 0 14px rgba(255,179,71,0.95); }

  /* F. checklist rows (stagger-list) */
  .v-list { left: 34px; right: 34px; top: 40px; display: flex; flex-direction: column; }
  .v-list.dense { top: 32px; }
  .v-list .list-head { display: flex; align-items: center; gap: 10px; margin-bottom: 10px; padding-left: 2px; }
  .v-list .list-title { font-size: 27px; font-weight: 800; color: #fff; text-shadow: 0 2px 10px rgba(0,0,0,0.88), 0 0 2px rgba(0,0,0,0.95); white-space: nowrap; }
  .v-list .list-rows { display: flex; flex-direction: column; gap: 6px; }
  .v-list .list-row {
    display: flex; align-items: center; gap: 10px; padding: 5px 12px 5px 10px; border-radius: 9px;
    background: rgba(255,255,255,0.95); color: #1e293b; font-size: 20px; font-weight: 700; line-height: 1.3;
    box-shadow: 0 8px 20px rgba(0,0,0,0.32); border-left: 5px solid #2F7DF4; white-space: nowrap;
  }
  .v-list.dense .list-row { padding: 3px 10px 3px 9px; font-size: 19px; }
  .v-list .list-check {
    display: flex; align-items: center; justify-content: center; width: 22px; height: 22px; border-radius: 50%;
    background: #2F7DF4; color: #fff; font-size: 14px; font-weight: 900; flex: none;
  }

  /* G. viewfinder frame (focus-frame) */
  .v-focus { left: 56px; right: 56px; top: 58px; }
  .v-focus .fc-panel {
    position: relative; padding: 18px 24px 20px; border-radius: 6px;
    background: rgba(8,13,22,0.82); display: flex; flex-direction: column; align-items: center; gap: 8px;
    box-shadow: 0 18px 44px rgba(0,0,0,0.42);
  }
  .v-focus .fc-c { position: absolute; width: 24px; height: 24px; border: 0 solid #6ec1ff; }
  .v-focus .fc-c.c1 { top: -4px; left: -4px; border-top-width: 4px; border-left-width: 4px; }
  .v-focus .fc-c.c2 { top: -4px; right: -4px; border-top-width: 4px; border-right-width: 4px; }
  .v-focus .fc-c.c3 { bottom: -4px; left: -4px; border-bottom-width: 4px; border-left-width: 4px; }
  .v-focus .fc-c.c4 { bottom: -4px; right: -4px; border-bottom-width: 4px; border-right-width: 4px; }
  .v-focus .fc-scan {
    position: absolute; left: 0; right: 0; top: 0; height: 28px; opacity: 0; pointer-events: none;
    background: linear-gradient(180deg, transparent, rgba(110,193,255,0.30));
  }
  .v-focus .fc-title { font-size: 38px; font-weight: 800; color: #fff; line-height: 1.2; white-space: nowrap; text-shadow: 0 2px 12px rgba(0,0,0,0.6); }
  .v-focus .fc-items { display: flex; gap: 9px; flex-wrap: wrap; justify-content: center; }
  .v-focus .fc-item {
    font-size: 21px; font-weight: 700; color: #cfe3ff; line-height: 1.3; white-space: nowrap;
    background: rgba(47,125,244,0.25); border: 1px solid rgba(110,193,255,0.5);
    padding: 5px 12px; border-radius: 6px;
  }

  /* H. approval stamp (approval-stamp) */
  .v-stamp { left: 0; right: 0; top: 50px; display: flex; flex-direction: column; align-items: center; }
  .v-stamp .stamp-ring {
    position: absolute; left: 50%; top: 0; width: 470px; height: 132px; margin-left: -235px;
    border: 4px solid #ffb347; border-radius: 20px; opacity: 0; pointer-events: none;
  }
  .v-stamp .stamp-seal {
    position: relative; padding: 13px 34px 15px; border: 5px solid #ff8a2b; border-radius: 14px;
    background: rgba(30,17,6,0.74);
    box-shadow: 0 0 0 3px rgba(255,138,43,0.22), inset 0 0 0 2px rgba(255,138,43,0.55), 0 16px 40px rgba(0,0,0,0.45);
    display: flex; flex-direction: column; align-items: center; gap: 4px;
  }
  .v-stamp .seal-top { font-size: 16px; font-weight: 800; letter-spacing: .32em; color: #ffb347; text-indent: .32em; }
  .v-stamp .seal-main { font-size: 38px; font-weight: 900; color: #ffc266; line-height: 1.16; letter-spacing: .02em; text-shadow: 0 2px 10px rgba(0,0,0,0.5); white-space: nowrap; }
  .v-stamp .stamp-note {
    margin-top: 14px; font-size: 21px; font-weight: 700; color: #fff; white-space: nowrap;
    background: rgba(8,12,18,0.78); border: 1px solid rgba(255,255,255,0.16);
    padding: 6px 16px; border-radius: 999px; text-shadow: 0 2px 6px rgba(0,0,0,0.6);
  }

  /* I. toast fallback (glass-notification) */
  .v-toast {
    right: 34px; top: 56px; width: 440px; padding: 13px 16px; border-radius: 12px;
    background: rgba(15,24,38,0.92); border: 1px solid rgba(255,255,255,0.28); border-left: 6px solid #ff8a2b;
    box-shadow: 0 16px 40px rgba(0,0,0,0.45); display: flex; flex-direction: column; gap: 7px;
  }
  .v-toast .toast-title { font-size: 24px; font-weight: 800; color: #fff; }
  .v-toast .toast-body { font-size: 19px; font-weight: 500; color: #dbe5f3; line-height: 1.4; }
  .v-toast .toast-bar { height: 5px; border-radius: 3px; background: rgba(255,255,255,0.2); overflow: hidden; }
  .v-toast .toast-bar > i { display: block; height: 100%; width: 0%; background: #ff8a2b; }

  /* Caption band: bottom, larger 44px, max 2 lines, width 668 (26px margin each side). */
  #caption .cap-line { white-space: nowrap; }
  #caption .cap-hot { color: #FFD35C; }  /* 3.6.0 hot words: punch.json "hot_words" (max one per line via buildCapLine) */
  #caption {
    position: absolute; left: 50%; bottom: 54px; transform: translateX(-50%);
    width: 668px; max-width: 668px; text-align: center;
    font-size: 42px; font-weight: 900; line-height: 1.26; color: #fff;
    white-space: normal; word-break: break-all; letter-spacing: 0.01em;
    padding: 12px 14px; border-radius: 14px;
    background: linear-gradient(180deg, rgba(8,13,22,0.92), rgba(4,8,14,0.95));
    border: 1.5px solid rgba(255,255,255,0.26);
    box-shadow: 0 10px 34px rgba(0,0,0,0.55), inset 0 1px 0 rgba(255,255,255,0.12), inset 0 -3px 0 rgba(47,125,244,0.72);
    text-shadow: 0 2px 6px rgba(0,0,0,0.98), 0 0 2px rgba(0,0,0,1), 0 4px 14px rgba(0,0,0,0.85);
    opacity: 0; visibility: hidden;
  }

  /* ================= V7: full-bleed B-roll photo insert (3-5 per video) ================= */
  .broll-on #cards, .broll-on #fxLayer, .broll-on #hudWrap, .broll-on #pipRing { opacity: 0 !important; }
  #broll { position: absolute; inset: 0; z-index: 25; pointer-events: none; overflow: hidden; background: #05080d; opacity: 0; visibility: hidden; }
  #broll .br-img { position: absolute; left: -24px; top: -42px; width: 768px; height: 1356px; object-fit: cover; transform-origin: 50% 46%; will-change: transform; }
  #broll .br-shade { position: absolute; inset: 0; background: linear-gradient(180deg, rgba(3,7,13,0.82) 0%, rgba(3,7,13,0.36) 13%, rgba(3,7,13,0) 34%, rgba(3,7,13,0) 58%, rgba(3,7,13,0.46) 72%, rgba(3,7,13,0.92) 100%); }
  #broll .br-bar { position: absolute; left: 0; right: 0; top: 0; height: 5px; background: linear-gradient(90deg, #2F7DF4 0%, #6ec1ff 55%, #ff8a2b 100%); }
  #broll .br-head { position: absolute; left: 34px; right: 34px; top: 38px; display: flex; align-items: flex-start; justify-content: space-between; }
  #broll .br-no { display: flex; align-items: center; gap: 10px; font-family: Consolas, monospace; font-size: 17px; font-weight: 800; letter-spacing: 0.16em; color: #dff1ff; text-shadow: 0 2px 10px rgba(0,0,0,0.85); }
  #broll .br-no i { display: inline-block; width: 26px; height: 2px; background: #6ec1ff; box-shadow: 0 0 10px rgba(110,193,255,0.9); }
  #broll .br-credit { margin-top: 7px; font-size: 14px; font-weight: 600; letter-spacing: 0.04em; color: rgba(255,255,255,0.74); text-shadow: 0 2px 8px rgba(0,0,0,0.85); }
  /* 3.8.1 截图卡模式：自有素材（产品界面/门店实拍）不做全屏裁切，做成带标题的卡片，慢推+光扫 */
  #broll.mode-card { background: radial-gradient(120% 78% at 50% 40%, #14233d 0%, #070b12 72%); }
  #broll.mode-card .br-img, #broll.mode-card .br-shade { display: none; }
  #broll .br-card { display: none; position: absolute; left: 30px; right: 30px; top: 50%; will-change: transform; }
  #broll.mode-card .br-card { display: block; }
  #broll .br-card-frame { position: relative; overflow: hidden; border-radius: 16px; border: 1.5px solid rgba(110,193,255,0.34); background: #0b1220; box-shadow: 0 30px 64px rgba(0,0,0,0.62), 0 0 0 1px rgba(0,0,0,0.45); }
  #broll .br-card-frame img { display: block; width: 100%; height: auto; }
  #broll .br-card-frame .br-sheen { top: -20%; height: 140%; }
  #broll .br-card-cap { margin-top: 20px; display: flex; flex-direction: column; gap: 8px; }
  #broll .br-card-cap b { font-size: 31px; font-weight: 900; letter-spacing: 0.02em; color: #fff; text-shadow: 0 4px 18px rgba(0,0,0,0.7); }
  #broll .br-card-cap span { font-size: 17px; font-weight: 600; color: rgba(255,255,255,0.62); }
  body.t-cream #broll.mode-card { background: radial-gradient(120% 78% at 50% 40%, #fff7ea 0%, #f3e6d2 72%); }
  body.t-cream #broll .br-card-frame { border: 1px solid rgba(0,0,0,0.06); box-shadow: 0 22px 44px rgba(90,60,25,0.18); }
  body.t-cream #broll .br-card-cap b { color: #1E1F22; text-shadow: none; }
  body.t-cream #broll .br-card-cap span { color: rgba(30,31,34,0.6); }
  body.t-cream #broll.mode-card .br-bar { background: linear-gradient(90deg, #E5533A 0%, #FFC974 100%); }
  body.t-cream #broll.mode-card .br-no { color: #1E1F22; text-shadow: none; }
  body.t-cream #broll.mode-card .br-no i { background: #E5533A; box-shadow: none; }
  body.t-cream #broll.mode-card .br-credit { color: rgba(30,31,34,0.62); text-shadow: none; }
  body.t-cream #broll.mode-card .br-cat { background: #E5533A; border-color: transparent; color: #fff; text-shadow: none; }
  #broll .br-cat { font-size: 19px; font-weight: 800; letter-spacing: 0.10em; color: #fff; padding: 6px 16px; border-radius: 999px; background: rgba(7,12,20,0.66); border: 1px solid rgba(110,193,255,0.55); white-space: nowrap; text-shadow: 0 2px 6px rgba(0,0,0,0.6); }

  #controls {
    position: absolute; left: 0; right: 0; bottom: 0; height: 60px;
    display: flex; align-items: center; gap: 16px; padding: 0 28px;
    background: linear-gradient(180deg, rgba(0,0,0,0) 0%, rgba(0,0,0,0.72) 100%);
    color: #fff; z-index: 50; font-family: var(--font-stack);
  }
  #playBtn { width: 44px; height: 44px; border-radius: 50%; border: none; background: var(--accent); color: #fff; font-size: 18px; cursor: pointer; }
  #scrub { flex: 1; accent-color: var(--accent); }
  #t { font-variant-numeric: tabular-nums; font-size: 22px; min-width: 180px; text-align: right; }
  body.still #controls { display: none; }

  /* ================= V3: tech HUD, PIP, takeover (毕昇云 motion kit) ================= */
  #takeover { position: absolute; inset: 0; z-index: 1; pointer-events: none; }
  #media { z-index: 2; }
  #fxLayer { z-index: 3; }
  #hudWrap { position: absolute; inset: 0; z-index: 4; pointer-events: none; }
  #cards { z-index: 30; }
  #caption { z-index: 35; }
  #hudFrame { position: absolute; left: 14px; top: 14px; width: 692px; height: 266px; }
  #hudFrame .hc { position: absolute; width: 26px; height: 26px; border: 2px solid rgba(110,193,255,0.62); }
  #hudFrame .hc.tl { top: 0; left: 0; border-right: none; border-bottom: none; }
  #hudFrame .hc.tr { top: 0; right: 0; border-left: none; border-bottom: none; }
  #hudFrame .hc.bl { bottom: 0; left: 0; border-right: none; border-top: none; }
  #hudFrame .hc.br { bottom: 0; right: 0; border-left: none; border-top: none; }
  #hudTop { position: absolute; left: 48px; right: 48px; top: 20px; display: flex; justify-content: space-between; align-items: center; font-family: Consolas, "Cascadia Mono", monospace; font-size: 11px; letter-spacing: 0.14em; color: rgba(175,215,255,0.86); text-shadow: 0 1px 4px rgba(0,0,0,0.92); }
  #hudTop .hud-sync { display: flex; align-items: center; gap: 5px; }
  #hudTop .hud-sync i { display: inline-block; width: 7px; height: 7px; border-radius: 50%; background: #6ec1ff; box-shadow: 0 0 8px rgba(110,193,255,0.9); }

  #pipRing { position: absolute; left: 515px; top: 18px; width: 190px; height: 190px; border-radius: 50%; z-index: 20; opacity: 0; visibility: hidden; pointer-events: none; box-shadow: 0 0 0 4px #6ec1ff, 0 0 0 8px rgba(47,125,244,0.35), 0 12px 30px rgba(0,0,0,0.55); }
  #pipRing .pip-dash { position: absolute; inset: -14px; border-radius: 50%; border: 2px dashed rgba(110,193,255,0.55); }
  #pipRing .pip-tag { position: absolute; left: 50%; top: 196px; transform: translateX(-50%); font-size: 16px; font-weight: 800; color: #fff; background: rgba(8,14,26,0.9); border: 1px solid rgba(110,193,255,0.5); padding: 3px 12px; border-radius: 999px; white-space: nowrap; }

  .k-char { display: inline-block; }

  /* takeaway / takeover stage */
  .motion.v-takeover { left: 0; top: 0; width: 720px; height: 1272px; }
  .v-takeover .tk-bg { position: absolute; inset: 0; background: radial-gradient(720px 520px at 86% 4%, rgba(47,125,244,0.46), transparent 64%), radial-gradient(620px 520px at 6% 96%, rgba(255,138,43,0.20), transparent 62%), linear-gradient(168deg, #050912 0%, #0a1528 46%, #070c18 100%); }
  .v-takeover .tk-photo { position: absolute; inset: 0; background: linear-gradient(120deg,#357fd5 0%,transparent 64%) center / cover no-repeat; opacity: 0.14; }
  .v-takeover .tk-grid { position: absolute; inset: 0; background-image: linear-gradient(rgba(110,193,255,0.10) 1px, transparent 1px), linear-gradient(90deg, rgba(110,193,255,0.10) 1px, transparent 1px); background-size: 48px 48px; }
  /* 3.8.0: 底纹轮换 —— 网格不再每张接管都铺；点阵 / 斜线 / 留空轮着来 */
  .v-takeover .tk-dots { position: absolute; inset: 0; background-image: radial-gradient(rgba(110,193,255,0.22) 1.7px, transparent 1.9px); background-size: 30px 30px;
    -webkit-mask-image: linear-gradient(180deg, #000 0%, rgba(0,0,0,0.35) 52%, transparent 86%); mask-image: linear-gradient(180deg, #000 0%, rgba(0,0,0,0.35) 52%, transparent 86%); }
  .v-takeover .tk-lines { position: absolute; inset: 0; background: repeating-linear-gradient(118deg, rgba(110,193,255,0.08) 0 1px, transparent 1px 28px); }
  .v-takeover .tk-board.ladder { top: 316px; }
  .v-takeover .tk-board.ladder .ld-item { position: absolute; left: 0; width: 566px; height: 152px; display: flex; align-items: center; gap: 18px; padding: 0 24px; overflow: hidden; background: rgba(10,20,38,0.80); border: 1.5px solid rgba(110,193,255,0.30); border-radius: 12px; clip-path: polygon(0 0, calc(100% - 16px) 0, 100% 16px, 100% 100%, 0 100%); }
  .v-takeover .tk-board.ladder .ld-no { flex: none; font-family: Consolas, monospace; font-size: 44px; font-weight: 900; color: #6ec1ff; text-shadow: 0 0 18px rgba(110,193,255,0.55); }
  .v-takeover .tk-board.ladder .tk-label { font-size: 38px; font-weight: 900; color: #fff; white-space: nowrap; }
  .v-takeover .tk-board.ladder .tk-ghost { margin-left: auto; font-family: Consolas, monospace; font-size: 22px; font-weight: 700; color: rgba(110,193,255,0.45); white-space: nowrap; }
  .v-takeover .tk-glow { position: absolute; border-radius: 50%; pointer-events: none; }
  .v-takeover .tk-gA { width: 560px; height: 560px; left: -160px; top: -190px; background: radial-gradient(circle, rgba(47,125,244,0.42) 0%, rgba(47,125,244,0.14) 44%, transparent 72%); }
  .v-takeover .tk-gB { width: 520px; height: 520px; right: -170px; bottom: -170px; background: radial-gradient(circle, rgba(255,138,43,0.30) 0%, rgba(255,138,43,0.10) 46%, transparent 72%); }
  .v-takeover .tk-scan { position: absolute; left: 0; top: 0; width: 720px; height: 3px; background: linear-gradient(90deg, transparent, rgba(110,193,255,0.85) 30%, rgba(110,193,255,0.85) 70%, transparent); box-shadow: 0 0 18px rgba(110,193,255,0.6); }
  .v-takeover .tk-backnum { position: absolute; right: 16px; top: 206px; font-family: Arial Black, Arial, sans-serif; font-size: 250px; font-weight: 900; line-height: 1; color: transparent; -webkit-text-stroke: 2px rgba(110,193,255,0.22); letter-spacing: -0.04em; }
  .v-takeover .tk-head { position: absolute; left: 46px; top: 72px; width: 472px; z-index: 5; }
  .v-takeover .tk-kicker { display: flex; align-items: center; gap: 8px; font-size: 16px; font-weight: 800; letter-spacing: 0.16em; color: #9fd0ff; }
  .v-takeover .tk-kicker .dot { width: 8px; height: 8px; border-radius: 50%; background: #6ec1ff; box-shadow: 0 0 10px rgba(110,193,255,0.9); }
  .v-takeover .tk-title { margin-top: 10px; font-size: 62px; font-weight: 900; line-height: 1.08; letter-spacing: 0.02em; color: #fff; white-space: nowrap; text-shadow: -2px 0 rgba(110,193,255,0.55), 2px 0 rgba(255,138,43,0.45), 0 6px 22px rgba(0,0,0,0.6); }
  .v-takeover .tk-code { margin-top: 10px; font-family: Consolas, monospace; font-size: 14px; letter-spacing: 0.16em; color: #6f8fb5; }
  /* 3.8.1 新布局 ring：文字环绕 —— 关键词卡片沿圆环排布，绕中心徽章缓慢摆动旋转 */
  .v-takeover .tk-board.ring { top: 50%; transform: translateY(-50%); height: 700px; }
  .v-takeover .tk-board.ring .rg-orbit { position: absolute; left: 50%; top: 50%; width: 0; height: 0; }
  .v-takeover .tk-board.ring .rg-ring { position: absolute; left: -204px; top: -208px; width: 408px; height: 416px; border-radius: 50%; border: 2px dashed rgba(110,193,255,0.36); }
  .v-takeover .tk-board.ring .rg-ring.r2 { left: -160px; top: -164px; width: 320px; height: 328px; border-style: solid; border-color: rgba(110,193,255,0.16); }
  .v-takeover .tk-board.ring .rg-hub { position: absolute; left: 50%; top: 50%; width: 172px; height: 172px; margin: -86px 0 0 -86px; border-radius: 50%; display: flex; flex-direction: column; align-items: center; justify-content: center; background: radial-gradient(circle at 50% 34%, rgba(36,64,112,0.96), rgba(8,16,30,0.97)); border: 2px solid rgba(110,193,255,0.55); box-shadow: 0 0 48px rgba(47,125,244,0.38), inset 0 0 24px rgba(110,193,255,0.16); }
  .v-takeover .tk-board.ring .rg-hub b { font-family: Consolas, monospace; font-size: 58px; font-weight: 900; color: #6ec1ff; line-height: 1; text-shadow: 0 0 18px rgba(110,193,255,0.6); }
  .v-takeover .tk-board.ring .rg-hub span { margin-top: 8px; font-size: 15px; font-weight: 800; letter-spacing: 0.22em; color: rgba(255,255,255,0.72); }
  .v-takeover .tk-board.ring .rg-slot { position: absolute; transform: translate(-50%,-50%); }
  .v-takeover .tk-board.ring .rg-item { display: flex; align-items: center; padding: 10px 20px; border-radius: 999px; background: rgba(10,20,38,0.90); border: 1.5px solid rgba(110,193,255,0.46); box-shadow: 0 14px 30px rgba(0,0,0,0.5); white-space: nowrap; }
  .v-takeover .tk-board.ring .rg-item .rg-no { margin-right: 10px; font-family: Consolas, monospace; font-size: 18px; font-weight: 800; color: #6ec1ff; }
  .v-takeover .tk-board.ring .rg-item .tk-label { font-size: 28px; font-weight: 900; letter-spacing: 0.02em; color: #fff; }
  /* 3.8.1 新布局 float：词卡漂浮 —— 错落斜排，逐张弹出后缓慢漂移 */
  .v-takeover .tk-board.float { top: 0; left: 0; right: 0; bottom: 0; }
  .v-takeover .tk-board.float .fl-item { position: absolute; display: flex; align-items: center; padding: 16px 28px; border-radius: 16px; background: rgba(10,20,38,0.86); border: 1.5px solid rgba(110,193,255,0.36); box-shadow: 0 18px 38px rgba(0,0,0,0.52); white-space: nowrap; }
  .v-takeover .tk-board.float .fl-item .rg-no { margin-right: 12px; font-family: Consolas, monospace; font-size: 20px; font-weight: 800; color: #6ec1ff; }
  .v-takeover .tk-board.float .fl-item .tk-label { font-size: 42px; font-weight: 900; letter-spacing: 0.02em; color: #fff; }
  body.t-cream .v-takeover .tk-board.ring .rg-hub { background: radial-gradient(circle at 50% 34%, #fff, #f7ecda); border: 1.5px solid rgba(0,0,0,0.08); box-shadow: 0 16px 34px rgba(90,60,25,0.16); }
  body.t-cream .v-takeover .tk-board.ring .rg-hub b { color: #E5533A; text-shadow: none; }
  body.t-cream .v-takeover .tk-board.ring .rg-hub span { color: rgba(30,31,34,0.6); }
  body.t-cream .v-takeover .tk-board.ring .rg-ring { border-color: rgba(229,83,58,0.35); }
  body.t-cream .v-takeover .tk-board.ring .rg-item,
  body.t-cream .v-takeover .tk-board.float .fl-item { background: #fff; border: 1px solid rgba(0,0,0,0.06); box-shadow: 0 16px 32px rgba(90,60,25,0.16); }
  body.t-cream .v-takeover .tk-board.ring .rg-item .tk-label,
  body.t-cream .v-takeover .tk-board.float .fl-item .tk-label { color: #1E1F22; }
  body.t-cream .v-takeover .tk-board.ring .rg-item .rg-no,
  body.t-cream .v-takeover .tk-board.float .fl-item .rg-no { color: #E5533A; }
  .v-takeover .tk-board { position: absolute; left: 46px; right: 46px; top: 318px; z-index: 5; }
  .v-takeover .tk-board.rows { display: flex; flex-direction: column; gap: 14px; }
  .v-takeover .tk-board.rows .tk-item { position: relative; height: 112px; display: flex; align-items: center; gap: 18px; padding: 0 22px; overflow: hidden; background: rgba(10,20,38,0.74); border: 1.5px solid rgba(110,193,255,0.28); border-radius: 10px; clip-path: polygon(0 0, calc(100% - 18px) 0, 100% 18px, 100% 100%, 0 100%); }
  .v-takeover .tk-board.rows .tk-idx { flex: none; width: 46px; font-family: Consolas, monospace; font-size: 24px; font-weight: 800; letter-spacing: 0.08em; color: #6ec1ff; }
  .v-takeover .tk-board.rows .tk-body { position: relative; flex: 1; height: 100%; display: flex; align-items: center; }
  .v-takeover .tk-board.rows .tk-label { font-size: 36px; font-weight: 900; letter-spacing: 0.02em; line-height: 1; color: #fff; white-space: nowrap; }
  .v-takeover .tk-board.rows .tk-ghost { position: absolute; left: 0; top: 50%; transform: translateY(-50%); font-family: Consolas, monospace; font-size: 23px; font-weight: 700; letter-spacing: 0.18em; color: rgba(110,193,255,0.55); white-space: nowrap; }
  .v-takeover .tk-board.rows .tk-mark { position: absolute; right: 18px; top: 50%; transform: translateY(-50%); font-family: Consolas, monospace; font-size: 22px; font-weight: 700; color: rgba(110,193,255,0.55); }
  .v-takeover .tk-board.grid { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; }
  .v-takeover .tk-board.grid .tk-item { position: relative; height: 246px; display: flex; flex-direction: column; align-items: flex-start; padding: 22px; overflow: hidden; background: rgba(10,20,38,0.74); border: 1.5px solid rgba(110,193,255,0.28); border-radius: 10px; clip-path: polygon(0 0, calc(100% - 18px) 0, 100% 18px, 100% 100%, 0 100%); }
  .v-takeover .tk-board.grid .tk-idx { font-family: Consolas, monospace; font-size: 22px; font-weight: 800; letter-spacing: 0.08em; color: #6ec1ff; }
  .v-takeover .tk-board.grid .tk-body { position: relative; flex: 1; width: 100%; display: flex; align-items: center; }
  .v-takeover .tk-board.grid .tk-label { font-size: 42px; font-weight: 900; letter-spacing: 0.02em; line-height: 1.1; color: #fff; white-space: nowrap; text-shadow: -1.5px 0 rgba(110,193,255,0.45), 1.5px 0 rgba(255,138,43,0.35); }
  .v-takeover .tk-board.grid .tk-ghost { position: absolute; left: 0; top: 50%; transform: translateY(-50%); font-family: Consolas, monospace; font-size: 54px; font-weight: 800; color: rgba(110,193,255,0.38); }
  .v-takeover .tk-board.grid .tk-mark { position: absolute; right: 18px; top: 20px; font-family: Consolas, monospace; font-size: 22px; font-weight: 700; color: rgba(110,193,255,0.55); }
  .v-takeover .tk-bar { position: absolute; left: 0; right: 0; bottom: 0; height: 4px; background: rgba(110,193,255,0.12); }
  .v-takeover .tk-bar > i { display: block; height: 100%; width: 100%; background: linear-gradient(90deg, #2F7DF4, #6ec1ff 55%, #ffb347); transform-origin: left center; transform: scaleX(0); }
  .v-takeover .tk-foot { position: absolute; left: 46px; right: 46px; top: 1002px; z-index: 5; padding: 11px 16px; font-size: 22px; font-weight: 700; line-height: 1.4; color: #dbe7fb; white-space: nowrap; background: rgba(8,16,30,0.78); border: 1px solid rgba(110,193,255,0.22); border-left: 4px solid #ff8a2b; border-radius: 6px; }

  /* ================= V8.3: takeover layouts — deck / orbit / terminal / poster ================= */
  .v-takeover .tk-board.deck { top: 318px; }
  .v-takeover .dk-stage { position: relative; height: 352px; perspective: 1200px; }
  .v-takeover .dk-card { position: absolute; left: 0; top: 26px; width: 628px; height: 300px; padding: 24px 30px; overflow: hidden; border-radius: 18px; background: linear-gradient(150deg, rgba(16,32,58,0.95), rgba(8,16,30,0.95)); border: 1.5px solid rgba(110,193,255,0.30); box-shadow: 0 18px 46px rgba(0,0,0,0.55); backdrop-filter: none; }
  .v-takeover .dk-card .dk-top { display: flex; justify-content: space-between; align-items: center; font-family: Consolas, monospace; font-size: 20px; font-weight: 800; letter-spacing: 0.10em; color: #6ec1ff; }
  .v-takeover .dk-card .dk-flag { font-size: 14px; letter-spacing: 0.18em; color: rgba(159,208,255,0.78); padding: 3px 11px; border: 1px solid rgba(110,193,255,0.36); border-radius: 999px; }
  .v-takeover .dk-card .dk-flag, .v-takeover .dk-card .dk-state { display: inline-grid; place-items: center; }
  .v-takeover .dk-card .dk-flag > span, .v-takeover .dk-card .dk-state > span { grid-area: 1 / 1; white-space: nowrap; }
  .v-takeover .dk-card .f-live { color: #ffcf8a; }
  .v-takeover .dk-card .s-live { color: #ffcf8a; }
  .v-takeover .dk-card .dk-label { margin-top: 34px; font-size: 62px; font-weight: 900; line-height: 1.12; letter-spacing: 0.01em; color: #fff; white-space: nowrap; text-shadow: -2px 0 rgba(110,193,255,0.5), 2px 0 rgba(255,138,43,0.4), 0 6px 20px rgba(0,0,0,0.55); }
  .v-takeover .dk-card .dk-ghost { position: absolute; right: 34px; bottom: 34px; font-family: Consolas, monospace; font-size: 88px; font-weight: 800; line-height: 1; color: rgba(110,193,255,0.26); }
  .v-takeover .dk-card .dk-foot { position: absolute; left: 30px; right: 30px; bottom: 22px; display: flex; justify-content: space-between; font-family: Consolas, monospace; font-size: 14px; letter-spacing: 0.16em; color: rgba(140,180,230,0.68); }
  .v-takeover .dk-card .dk-sheen { position: absolute; left: 0; top: -20%; width: 130px; height: 140%; background: linear-gradient(100deg, transparent, rgba(170,220,255,0.34), transparent); transform: skewX(-18deg); opacity: 0; pointer-events: none; }
  .v-takeover .dk-chips { display: flex; flex-wrap: nowrap; gap: 8px; margin-top: 20px; }
  .v-takeover .dk-chip { position: relative; display: grid; place-items: center; padding: 6px 12px; border-radius: 999px; border: 1px solid rgba(110,193,255,0.28); background: rgba(8,15,28,0.62); font-size: 16px; line-height: 1.2; font-weight: 800; color: rgba(159,208,255,0.7); white-space: nowrap; }
  .v-takeover .dk-chip .dk-chip-g, .v-takeover .dk-chip .dk-chip-l { grid-area: 1 / 1; white-space: nowrap; }

  .v-takeover .tk-board.orbit { top: 50%; transform: translateY(-50%); height: 690px; }
  .v-takeover .orb-ring { position: absolute; left: 314px; top: 300px; border-radius: 50%; border: 2px dashed rgba(110,193,255,0.34); pointer-events: none; }
  .v-takeover .orb-ring.r1 { width: 392px; height: 452px; margin: -226px 0 0 -196px; }
  .v-takeover .orb-ring.r2 { width: 292px; height: 340px; margin: -170px 0 0 -146px; border-style: dotted; border-color: rgba(110,193,255,0.26); }
  .v-takeover .orb-link { position: absolute; height: 2px; transform-origin: 0 50%; background: linear-gradient(90deg, rgba(110,193,255,0.7), rgba(110,193,255,0.12)); z-index: 3; }
  .v-takeover .orb-hub { position: absolute; left: 314px; top: 300px; width: 152px; height: 152px; margin: -76px 0 0 -76px; display: flex; flex-direction: column; align-items: center; justify-content: center; border-radius: 50%; border: 2px solid rgba(110,193,255,0.58); background: radial-gradient(circle at 36% 30%, rgba(47,125,244,0.58), rgba(8,16,30,0.96) 72%); box-shadow: 0 0 0 10px rgba(47,125,244,0.13), 0 0 38px rgba(47,125,244,0.45); z-index: 6; }
  .v-takeover .orb-hub-n { font-family: Arial Black, Arial, sans-serif; font-size: 54px; font-weight: 900; line-height: 1; color: #fff; text-shadow: -2px 0 rgba(110,193,255,0.5), 2px 0 rgba(255,138,43,0.4); }
  .v-takeover .orb-hub-t { margin-top: 4px; font-family: Consolas, monospace; font-size: 13px; letter-spacing: 0.22em; color: #9fd0ff; }
  .v-takeover .orb-item { position: absolute; width: 260px; height: 62px; margin: -31px 0 0 -130px; display: flex; align-items: center; justify-content: center; gap: 8px; padding: 0 14px; box-sizing: border-box; overflow: hidden; border-radius: 999px; border: 1.5px solid rgba(110,193,255,0.26); background: rgba(8,15,28,0.74); z-index: 5; }
  .v-takeover .orb-item .orb-no { font-family: Consolas, monospace; font-size: 16px; font-weight: 800; letter-spacing: 0.08em; color: #6ec1ff; }
  .v-takeover .orb-item .tk-label { font-size: 26px; font-weight: 900; line-height: 1; color: #fff; white-space: nowrap; }
  .v-takeover .orb-item .tk-ghost { position: absolute; right: 16px; top: 50%; transform: translateY(-50%); font-family: Consolas, monospace; font-size: 22px; font-weight: 700; color: rgba(110,193,255,0.5); }
  .v-takeover .orb-item .tk-bar { position: absolute; left: 0; right: 0; bottom: 0; height: 3px; }

  .v-takeover .tk-board.term { top: 50%; transform: translateY(-50%); }
  .v-takeover .term-win { overflow: hidden; border-radius: 12px; border: 1px solid rgba(110,193,255,0.28); background: rgba(5,10,18,0.92); box-shadow: 0 16px 40px rgba(0,0,0,0.55); }
  .v-takeover .term-bar { height: 44px; display: flex; align-items: center; gap: 8px; padding: 0 16px; background: linear-gradient(180deg, #16233a, #0d1626); border-bottom: 1px solid rgba(110,193,255,0.2); }
  .v-takeover .term-bar .tdot { width: 11px; height: 11px; border-radius: 50%; display: inline-block; }
  .v-takeover .term-bar .tdot.r { background: #ff5f57; }
  .v-takeover .term-bar .tdot.y { background: #febc2e; }
  .v-takeover .term-bar .tdot.g { background: #28c840; }
  .v-takeover .term-title { margin-left: 10px; font-family: Consolas, monospace; font-size: 15px; letter-spacing: 0.06em; color: #8fb0d8; }
  .v-takeover .term-tag { margin-left: auto; font-family: Consolas, monospace; font-size: 13px; letter-spacing: 0.14em; color: #6ec1ff; }
  .v-takeover .term-body { padding: 20px 20px 22px; font-family: Consolas, "Cascadia Mono", monospace; background-image: repeating-linear-gradient(0deg, rgba(110,193,255,0.05) 0 1px, transparent 1px 4px); }
  .v-takeover .term-cmd { margin-bottom: 12px; font-size: 21px; letter-spacing: 0.04em; color: #7fd0a0; white-space: nowrap; }
  .v-takeover .term-cur { display: inline-block; width: 11px; height: 22px; margin-left: 6px; vertical-align: -3px; background: #7fd0a0; }
  .v-takeover .term-line { position: relative; display: flex; align-items: center; gap: 12px; height: 84px; margin-top: 10px; padding: 0 16px; overflow: hidden; border-left: 3px solid rgba(110,193,255,0.35); border-radius: 0 8px 8px 0; background: rgba(8,15,26,0.62); }
  .v-takeover .term-line .term-ln { font-size: 17px; font-weight: 700; color: #5f83ad; }
  .v-takeover .term-line .term-arrow { font-size: 20px; color: #6ec1ff; }
  .v-takeover .term-line .tk-label { font-size: 38px; font-weight: 900; letter-spacing: 0.02em; color: #fff; white-space: nowrap; }
  .v-takeover .term-line .tk-ghost { position: absolute; left: 98px; top: 50%; transform: translateY(-50%); font-size: 24px; letter-spacing: 0.12em; color: rgba(110,193,255,0.42); }
  .v-takeover .term-line .term-ok { margin-left: auto; font-size: 30px; font-weight: 900; color: #ffb347; }
  .v-takeover .term-line .term-hi { position: absolute; left: 0; top: 0; width: 100%; height: 100%; background: linear-gradient(90deg, rgba(255,179,71,0.22), rgba(255,179,71,0.02)); transform-origin: left center; z-index: 0; }
  .v-takeover .term-end { margin-top: 14px; font-size: 21px; color: #7fd0a0; }

  .v-takeover .tk-board.poster { top: 50%; transform: translateY(-50%); }
  .v-takeover .ps-line { position: relative; display: flex; align-items: center; gap: 16px; height: 140px; padding: 0 2px; overflow: hidden; border-bottom: 1px solid rgba(110,193,255,0.16); }
  .v-takeover .ps-line .ps-idx { flex: none; width: 44px; font-family: Consolas, monospace; font-size: 20px; font-weight: 800; letter-spacing: 0.06em; color: #6ec1ff; }
  .v-takeover .ps-line .ps-text { position: relative; display: inline-block; font-weight: 900; line-height: 1.02; letter-spacing: 0.01em; white-space: nowrap; }
  .v-takeover .ps-line .ps-outline { display: inline-block; color: transparent; -webkit-text-stroke: 2.5px rgba(110,193,255,0.42); }
  .v-takeover .ps-line .ps-fill { position: absolute; left: 0; top: 0; color: #fff; text-shadow: -2px 0 rgba(110,193,255,0.5), 2px 0 rgba(255,138,43,0.4), 0 6px 20px rgba(0,0,0,0.55); }
  .v-takeover .ps-line .tk-ghost { position: absolute; right: 10px; top: 50%; transform: translateY(-50%); font-family: Consolas, monospace; font-size: 44px; font-weight: 900; color: rgba(110,193,255,0.35); }
  .v-takeover .ps-line .ps-underline { position: absolute; left: 60px; right: 0; bottom: 10px; height: 6px; background: linear-gradient(90deg, #ffb347, rgba(255,179,71,0)); transform-origin: left center; }
  .v-takeover .ps-line .ps-sheen { position: absolute; left: 0; top: 0; width: 150px; height: 100%; background: linear-gradient(100deg, transparent, rgba(255,255,255,0.16), transparent); transform: skewX(-20deg); opacity: 0; }

  /* tech polish on top-band variants */
  .v-warn { clip-path: polygon(0 0, calc(100% - 16px) 0, 100% 16px, 100% 100%, 0 100%); }
  .v-versus .vs-panel { clip-path: polygon(0 0, calc(100% - 14px) 0, 100% 14px, 100% 100%, 0 100%); }
  .v-focus .fc-panel { background: repeating-linear-gradient(0deg, rgba(110,193,255,0.06) 0 1px, transparent 1px 4px), rgba(8,13,22,0.84); border: 1px solid rgba(110,193,255,0.26); }
  .v-number .num-big { text-shadow: -3px 0 rgba(110,193,255,0.55), 3px 0 rgba(255,138,43,0.55), 0 6px 24px rgba(255,138,43,0.5), 0 3px 0 rgba(0,0,0,0.5); }
  .v-stamp .stamp-seal { background: repeating-linear-gradient(0deg, rgba(255,179,71,0.05) 0 1px, transparent 1px 4px), rgba(30,17,6,0.78); }

  /* ================= V8: tech polish (scanlines + sweep + timecode) ================= */
  #fxLines { position: absolute; inset: 0; background: repeating-linear-gradient(0deg, rgba(110,193,255,0.075) 0 1px, transparent 1px 4px); opacity: 0.55; }
  #fxScan { position: absolute; left: 0; top: 0; width: 720px; height: 3px; opacity: 0;
    background: linear-gradient(90deg, transparent, rgba(110,193,255,0.85) 28%, rgba(255,255,255,0.92) 50%, rgba(110,193,255,0.85) 72%, transparent); }
  #hudCode { position: absolute; left: 50%; transform: translateX(-50%); font-size: 11px; letter-spacing: 0.12em; color: rgba(160,205,250,0.78); white-space: nowrap; }

  /* ================= V8: PUNCH layer - big text / question splash (deterministic f(t)) ================= */
  .punch-on #cards { opacity: 0 !important; }
  .broll-on #punch, .broll-on #emphSvg, .broll-on #flash { opacity: 0 !important; }
  #punch { position: absolute; inset: 0; z-index: 31; pointer-events: none; }
  #punch .pn { position: absolute; left: 0; right: 0; top: 26px; height: 254px; display: flex; flex-direction: column; align-items: center; justify-content: center; opacity: 0; visibility: hidden; will-change: transform, opacity; }
  #punch .pn-kicker { display: flex; align-items: center; gap: 8px; font-size: 19px; font-weight: 800; letter-spacing: 0.16em; color: #cfe6ff; text-shadow: 0 2px 8px rgba(0,0,0,0.92); margin-bottom: 2px; }
  #punch .pn-kicker i { display: inline-block; width: 24px; height: 3px; background: linear-gradient(90deg, #2F7DF4, #6ec1ff); box-shadow: 0 0 10px rgba(110,193,255,0.9); }
  #punch .pn-stage { position: relative; display: flex; align-items: center; justify-content: center; }
  #punch .pn-word { position: relative; display: inline-flex; align-items: baseline; font-weight: 900; line-height: 1.02; letter-spacing: 0.02em; color: #fff; white-space: nowrap;
    text-shadow: -3px 0 rgba(110,193,255,0.9), 3px 0 rgba(255,138,43,0.85), 0 6px 0 rgba(0,0,0,0.5), 0 0 36px rgba(47,125,244,0.6); }
  #punch .pn-ch { display: inline-block; will-change: transform, opacity; }
  #punch .pn-ghost { position: absolute; left: 0; right: 0; top: 0; font-weight: 900; line-height: 1.02; letter-spacing: 0.02em; white-space: nowrap; text-align: center; opacity: 0; }
  #punch .pn-ghost.g-c { color: #6ec1ff; }
  #punch .pn-ghost.g-o { color: #ff8a2b; }
  #punch .pn-flash { position: absolute; left: 50%; top: 60%; width: 660px; height: 9px; margin-left: -330px; border-radius: 6px; opacity: 0;
    background: linear-gradient(90deg, transparent, #6ec1ff 18%, #ffffff 50%, #ffb347 82%, transparent); }
  #punch .pn-sub { margin-top: 10px; font-size: 24px; font-weight: 800; color: #fff; padding: 5px 18px; border-radius: 999px; background: rgba(8,12,18,0.84); border: 1px solid rgba(255,255,255,0.18); text-shadow: 0 2px 6px rgba(0,0,0,0.6); white-space: nowrap; opacity: 0; }
  #punch .pn-wm { position: absolute; left: 50%; top: 30px; margin-left: -330px; width: 660px; text-align: center; font-size: 286px; font-weight: 900; line-height: 1; letter-spacing: -0.04em; color: rgba(110,193,255,0.05); -webkit-text-stroke: 2px rgba(110,193,255,0.14); z-index: -1; white-space: nowrap; }
  /* question splash */
  #punch .pn-q-row { position: relative; display: flex; align-items: center; justify-content: center; gap: 6px; }
  #punch .pn-q-text { display: inline-flex; font-weight: 900; line-height: 1.05; letter-spacing: 0.01em; color: #fff; white-space: nowrap;
    text-shadow: 0 4px 0 rgba(0,0,0,0.5), 0 0 28px rgba(47,125,244,0.55), -2px 0 rgba(110,193,255,0.75), 2px 0 rgba(255,138,43,0.6); }
  #punch .pn-q-mark { display: inline-block; font-weight: 900; font-size: 172px; line-height: 0.86; color: #ffb347; opacity: 0; transform-origin: 50% 62%;
    text-shadow: -3px 0 rgba(110,193,255,0.85), 3px 0 rgba(255,90,20,0.9), 0 8px 0 rgba(0,0,0,0.5), 0 0 34px rgba(255,138,43,0.65); }
  #punch .pn-q-rings { position: absolute; left: 50%; top: 52%; width: 0; height: 0; }
  #punch .pn-q-rings i { position: absolute; left: -110px; top: -110px; width: 220px; height: 220px; border-radius: 50%; border: 3px solid rgba(255,179,71,0.8); opacity: 0; }
  #punch .pn-q-ghost { position: absolute; right: -10px; top: -78px; font-size: 430px; font-weight: 900; line-height: 1; color: rgba(110,193,255,0.10); -webkit-text-stroke: 2px rgba(110,193,255,0.22); z-index: -1; }

  /* emphasis overlay: hand-drawn annotation ported from rough-notation (MIT) as deterministic SVG paths */
  #emphSvg { position: absolute; left: 0; top: 0; width: 720px; height: 1272px; z-index: 36; pointer-events: none; overflow: visible; }
  #emphSvg path { fill: none; stroke-linecap: round; stroke-linejoin: round; }
  #flash { position: absolute; inset: 0; z-index: 34; pointer-events: none; opacity: 0;
    background: radial-gradient(circle at 50% 16%, rgba(255,255,255,0.95) 0%, rgba(190,225,255,0.6) 42%, rgba(110,193,255,0) 78%); }

  /* ================= 3.4.0: cream_editorial theme (paper + red stamp + hand-drawn) + new recipes ================= */
  body.t-cream #stage { background: radial-gradient(900px 780px at 50% 22%, #F8F3EA 0%, #F4EEE4 58%, #EFE8DB 100%); }
  body.t-cream #stage::before { content: ''; position: absolute; inset: 0; pointer-events: none; z-index: 0; opacity: .5;
    background-image: radial-gradient(rgba(80,60,30,.11) 1.1px, transparent 1.3px); background-size: 24px 24px; }
  body.t-cream #fxLayer, body.t-cream #hudWrap, body.t-cream #flash { display: none !important; }
  body.t-cream #caption { background: linear-gradient(180deg, rgba(30,27,23,0.90), rgba(20,18,15,0.94)); border-color: rgba(255,255,255,0.14);
    box-shadow: 0 10px 30px rgba(40,25,10,0.35), inset 0 -3px 0 rgba(229,83,58,0.85); text-shadow: 0 2px 6px rgba(0,0,0,0.9); }
  body.t-cream #caption .cap-hot { color: #FFC974; }
  body.t-cream #pipRing { border-radius: 26px; box-shadow: 0 0 0 4px #fff, 0 16px 30px rgba(70,45,20,0.28); }
  body.t-cream #pipRing .pip-dash, body.t-cream #pipRing .pip-tag { display: none; }
  #creamFrame { display: none; }
  body.t-cream #creamFrame { display: block; position: absolute; left: 12px; top: 12px; width: 696px; height: 1248px; border-radius: 32px; z-index: 40; pointer-events: none; box-shadow: 0 0 0 4px #fff, 0 14px 30px rgba(70,45,20,0.16); }
  /* hero (opening card in cream) */
  body.t-cream .v-hero .hero-tag .tag { background: #E5533A !important; color: #fff !important; box-shadow: none; }
  body.t-cream .v-hero .hero-ribbon { background: #fff; box-shadow: 0 18px 36px rgba(90,60,25,0.15); border-radius: 20px; transform: none; }
  body.t-cream .v-hero .hero-title { transform: none; color: #1E1F22; text-shadow: none; }
  body.t-cream .v-hero .hero-sub { background: transparent; border: none; color: #6B6459; text-shadow: none; margin-top: 6px; }
  /* number */
  body.t-cream .v-number .num-title { color: #1E1F22; text-shadow: none; }
  body.t-cream .v-number .num-big { color: #E5533A; text-shadow: none; }
  body.t-cream .v-number .num-unit { color: #1E1F22; text-shadow: none; }
  body.t-cream .v-number .num-desc { background: #fff; color: #3A362F; border: 1px solid rgba(0,0,0,0.06); box-shadow: 0 8px 18px rgba(90,60,25,0.10); text-shadow: none; }
  body.t-cream .v-number .num-rule { background: linear-gradient(90deg, #E5533A, #FFC974); }
  /* focus */
  body.t-cream .v-focus .fc-panel { background: #fff; border: none; border-radius: 22px; box-shadow: 0 18px 36px rgba(85,58,25,0.14); }
  body.t-cream .v-focus .fc-c { border-color: #E5533A; }
  body.t-cream .v-focus .fc-title { color: #1E1F22; text-shadow: none; }
  body.t-cream .v-focus .fc-item { background: #FFF6DF; border: 1px solid #F3D48B; color: #7A4A12; }
  body.t-cream .v-focus .fc-scan { background: linear-gradient(180deg, transparent, rgba(255,201,116,0.35)); }
  /* list (stagger-list fallback) */
  body.t-cream .v-list .list-title { color: #1E1F22; text-shadow: none; }
  body.t-cream .v-list .list-row { background: #fff; color: #1E1F22; border-left: 5px solid #E5533A; box-shadow: 0 10px 20px rgba(90,60,25,0.12); }
  body.t-cream .v-list .list-check { background: #57B54A; }
  /* approval stamp (cream: red seal) */
  body.t-cream .v-stamp .stamp-seal { background: #E5533A; border-color: #E5533A; box-shadow: 0 18px 30px rgba(150,45,25,0.32); }
  body.t-cream .v-stamp .seal-top { color: #FFE9D6; }
  body.t-cream .v-stamp .seal-main { color: #fff; text-shadow: none; }
  body.t-cream .v-stamp .stamp-note { background: rgba(30,28,25,0.85); border-color: transparent; color: #fff; text-shadow: none; }
  body.t-cream .v-stamp .stamp-ring { border-color: #E5533A; }
  /* punch on paper (unused by default; kept legible if added) */
  body.t-cream #punch .pn-word, body.t-cream #punch .pn-q-text { color: #1E1F22; text-shadow: none; }
  body.t-cream #punch .pn-kicker { color: #6B6459; text-shadow: none; }
  body.t-cream #punch .pn-kicker i { background: #E5533A; box-shadow: none; }
  body.t-cream #punch .pn-flash, body.t-cream #punch .pn-ghost, body.t-cream #punch .pn-wm, body.t-cream #punch .pn-q-ghost, body.t-cream #punch .pn-q-rings { display: none; }
  body.t-cream #punch .pn-q-mark { color: #E5533A; text-shadow: none; }
  body.t-cream #punch .pn-sub { background: #1F2023; border-color: transparent; text-shadow: none; }
  /* takeover on cream: white cards, red indexes */
  body.t-cream .v-takeover .tk-bg { background: radial-gradient(900px 780px at 50% 22%, #F8F3EA 0%, #F4EEE4 58%, #EFE8DB 100%); }
  body.t-cream .v-takeover .tk-photo, body.t-cream .v-takeover .tk-grid, body.t-cream .v-takeover .tk-dots, body.t-cream .v-takeover .tk-lines, body.t-cream .v-takeover .tk-glow,
  body.t-cream .v-takeover .tk-scan, body.t-cream .v-takeover .tk-backnum, body.t-cream .v-takeover .tk-code { display: none; }
  body.t-cream .v-takeover .tk-head { left: 44px; top: 58px; width: 620px; }
  body.t-cream .v-takeover .tk-kicker { color: #E5533A; letter-spacing: 0.12em; }
  body.t-cream .v-takeover .tk-kicker .dot { background: #E5533A; box-shadow: none; }
  body.t-cream .v-takeover .tk-title { color: #1E1F22; text-shadow: none; font-size: 54px; margin-top: 8px; }
  body.t-cream .v-takeover .tk-board { top: 236px; }
  body.t-cream .v-takeover .tk-board.rows .tk-item { height: 102px; background: #fff; border: 1px solid rgba(0,0,0,0.05); border-radius: 18px; clip-path: none; box-shadow: 0 14px 28px rgba(90,60,25,0.12); }
  body.t-cream .v-takeover .tk-board.rows { gap: 12px; }
  body.t-cream .v-takeover .tk-board.rows .tk-idx { color: #E5533A; font-family: "Arial Black", Arial, sans-serif; font-size: 24px; }
  body.t-cream .v-takeover .tk-board.rows .tk-label { color: #1E1F22; font-size: 36px; }
  body.t-cream .v-takeover .tk-board.grid .tk-item { height: 214px; background: #fff; border: 1px solid rgba(0,0,0,0.05); border-radius: 18px; clip-path: none; box-shadow: 0 14px 28px rgba(90,60,25,0.12); }
  body.t-cream .v-takeover .tk-board.grid .tk-idx { color: #E5533A; font-family: "Arial Black", Arial, sans-serif; font-size: 24px; }
  body.t-cream .v-takeover .tk-board.grid .tk-label { color: #1E1F22; text-shadow: none; font-size: 40px; }
  body.t-cream .v-takeover .tk-ghost, body.t-cream .v-takeover .tk-mark, body.t-cream .v-takeover .tk-bar { display: none; }
  body.t-cream .v-takeover .tk-foot { top: 1006px; background: #fff; border: 1px solid rgba(0,0,0,0.05); border-left: 5px solid #E5533A; color: #3A362F; }

  /* ---- new recipe: section-head (01 + headline + yellow marker sweep + subline) ---- */
  .v-section { left: 30px; top: 40px; width: 660px; height: 260px; }
  .v-section .sc-card { position: relative; height: 244px; border-radius: 26px; background: rgba(10,16,28,0.88); box-shadow: 0 18px 38px rgba(0,0,0,0.45); }
  .v-section .sc-num { position: absolute; left: 22px; top: 26px; font-family: "Arial Black", Arial, sans-serif; font-weight: 900; font-size: 118px; line-height: .9; letter-spacing: -6px; color: #FF8A2B; transform-origin: 30% 60%; white-space: nowrap; }
  .v-section .sc-head { position: absolute; left: 196px; top: 34px; font-size: 52px; font-weight: 900; line-height: 1.15; letter-spacing: 1px; color: #fff; white-space: nowrap; text-shadow: 0 3px 14px rgba(0,0,0,0.55); }
  .v-section .sc-head .hlw { position: relative; display: inline-block; padding: 0 6px; margin: 0 -6px; }
  .v-section .sc-head .hl { position: absolute; left: 0; top: 19px; width: 100%; height: 44px; border-radius: 8px; background: #FFC974; transform-origin: 0 50%; transform: scaleX(0) skewX(-10deg); z-index: 0; }
  .v-section .sc-head .hlt { position: relative; z-index: 1; }
  .v-section .sc-sub { position: absolute; left: 200px; top: 164px; font-size: 25px; font-weight: 700; color: #cbd5e1; letter-spacing: .4px; white-space: nowrap; text-shadow: 0 2px 8px rgba(0,0,0,0.5); }
  body.t-cream .v-section .sc-card { background: rgba(248,243,234,0.96); box-shadow: 0 18px 38px rgba(40,25,10,0.26); }
  body.t-cream .v-section .sc-num { color: #E5533A; }
  body.t-cream .v-section .sc-head { color: #1E1F22; text-shadow: none; }
  body.t-cream .v-section .sc-sub { color: #6B6459; text-shadow: none; }

  /* ---- new recipe: check-chips (green tick chips cascading like steps) ---- */
  .v-chips { left: 0; top: 0; width: 720px; height: 1272px; }
  .v-chips .cp-head { position: absolute; left: 0; right: 0; top: 250px; text-align: center; font-size: 30px; font-weight: 900; color: #fff; text-shadow: 0 2px 10px rgba(0,0,0,0.88); white-space: nowrap; }
  .v-chips .cp-chip { position: absolute; display: flex; align-items: center; gap: 14px; background: #fff; color: #1E1F22; padding: 13px 30px 13px 16px; border-radius: 18px; font-weight: 900; font-size: 42px; letter-spacing: .5px; line-height: 1.15; white-space: nowrap; box-shadow: 0 16px 30px rgba(60,35,10,0.22); transform-origin: 40% 60%; opacity: 0; will-change: transform; }
  .v-chips .cp-tick { width: 48px; height: 48px; border-radius: 50%; background: #57B54A; display: flex; align-items: center; justify-content: center; flex: none; }
  .v-chips .cp-tick svg { width: 28px; height: 28px; stroke: #fff; stroke-width: 3.6; fill: none; stroke-linecap: round; stroke-linejoin: round; }
  body.t-cream .v-chips .cp-head { color: #6B6459; text-shadow: none; font-size: 28px; top: 252px; }

  /* ---- new recipe: stamp-slam (red tilted stamp slams down + black wavy underline) ---- */
  .v-slam { left: 0; top: 0; width: 720px; height: 1272px; }
  .v-slam .sl-box { position: absolute; left: 130px; top: 610px; width: 460px; height: 180px; display: flex; align-items: center; justify-content: center; background: #E5533A; color: #fff; border-radius: 18px; font-weight: 900; letter-spacing: 6px; white-space: nowrap; box-shadow: 0 20px 34px rgba(150,45,25,0.34); transform-origin: 50% 55%; opacity: 0; will-change: transform; }
  .v-slam .sl-box svg { position: absolute; left: 26px; right: 26px; bottom: 12px; width: calc(100% - 52px); height: 18px; overflow: visible; }
  .v-slam .sl-box svg path { fill: none; stroke: #1B1B1B; stroke-width: 7; stroke-linecap: round; stroke-dasharray: 1 1; stroke-dashoffset: 1; }

  /* ==== 3.5.0 opus-motion ports (MIT, github.com/GovinduSasanka/opus-motion-library; see NOTICE-opus-motion.md) ==== */

  /* ---- doc-mark (from document-marker-highlight): tilted paper sheet, hand-drawn red ring on the heading,
          red highlighter bar wiped across line 1, then a red block with a big key word slams in ---- */
  .v-doc { left: 0; top: 0; width: 720px; height: 1272px; }
  .v-doc .dm-wrap { position: absolute; inset: 0; }
  .v-doc .dm-page { position: absolute; left: 46px; top: 90px; width: 628px; padding: 26px 34px 40px; background: #FBF7EC; border-radius: 8px; box-shadow: 0 24px 50px rgba(12,9,6,0.5); transform-origin: 50% 55%; opacity: 0; will-change: transform; }
  .v-doc .dm-top { display: flex; align-items: center; gap: 12px; color: #6B6459; font-family: Consolas, "Courier New", monospace; font-size: 16px; font-weight: 700; letter-spacing: 0.14em; white-space: nowrap; }
  .v-doc .dm-rule { height: 2px; background: rgba(30,31,34,0.55); margin: 10px 0 18px; transform-origin: 0 50%; }
  .v-doc .dm-head { position: relative; display: inline-block; font-size: 46px; font-weight: 900; line-height: 1.22; color: #1E1F22; letter-spacing: 0.5px; max-width: 556px; }
  .v-doc .dm-ring { position: absolute; left: -24px; top: -26px; width: calc(100% + 48px); height: calc(100% + 52px); overflow: visible; pointer-events: none; }
  .v-doc .dm-ring path { fill: none; stroke: #E5533A; stroke-width: 4.5; stroke-linecap: round; stroke-dasharray: 1 1; stroke-dashoffset: 1; vector-effect: non-scaling-stroke; }
  .v-doc .dm-lines { margin-top: 16px; display: flex; flex-direction: column; gap: 10px; }
  .v-doc .dm-line { position: relative; align-self: flex-start; font-size: 25px; font-weight: 700; line-height: 1.5; color: #3A362F; white-space: nowrap; }
  .v-doc .dm-line .dm-t { position: relative; z-index: 1; }
  .v-doc .dm-line .dm-hl { position: absolute; left: -9px; top: 19%; width: calc(100% + 18px); height: 66%; background: #E5533A; opacity: 0.78; mix-blend-mode: multiply; border-radius: 4px 10px 6px 9px; transform-origin: 0 50%; }
  .v-doc .dm-pg { position: absolute; right: 34px; bottom: 16px; font-family: Consolas, monospace; font-size: 13px; letter-spacing: 0.2em; color: rgba(58,54,47,0.5); }
  .v-doc .dm-block { position: absolute; left: 300px; top: 540px; min-width: 336px; height: 152px; padding: 0 30px; display: flex; flex-direction: column; justify-content: center; background: #E5533A; color: #FBF7EC; transform-origin: 45% 55%; opacity: 0; box-shadow: 10px 10px 0 rgba(18,14,10,0.55); will-change: transform; }
  .v-doc .dm-blk-cap { font-family: Consolas, "Courier New", monospace; font-size: 15px; font-weight: 700; letter-spacing: 0.2em; opacity: 0.92; white-space: nowrap; }
  .v-doc .dm-blk-main { font-family: "Arial Black", "Microsoft YaHei", sans-serif; font-weight: 900; font-size: 70px; line-height: 1.06; letter-spacing: 3px; white-space: nowrap; }
  body.t-cream .v-doc .tag, body.t-cream .v-keys .tag { background: #E5533A !important; color: #fff !important; }
  body.t-cream .v-doc .dm-page { box-shadow: 0 22px 46px rgba(40,25,10,0.32); }
  body.t-cream .v-doc .dm-block { box-shadow: 10px 10px 0 rgba(30,31,34,0.88); }

  /* ---- key-card (from key-takeaway-highlight): paper reading card, *key phrases* wiped with a marker one by one,
          then a "remember this" takeaway box rises with a lightbulb ---- */
  .v-keys { left: 34px; top: 62px; width: 652px; display: flex; flex-direction: column; gap: 22px; }
  .v-keys .kc-paper { position: relative; background: #FFFDF8; border-radius: 22px; padding: 24px 30px 28px; box-shadow: 0 20px 42px rgba(30,20,10,0.32); opacity: 0; }
  .v-keys .kc-top { display: flex; align-items: center; gap: 12px; margin-bottom: 12px; }
  .v-keys .kc-label { font-size: 19px; font-weight: 800; letter-spacing: 0.14em; color: #6B6459; white-space: nowrap; }
  .v-keys .kc-text { font-size: 31px; font-weight: 700; line-height: 1.62; color: #2A2721; }
  .v-keys .kc-text .kw { position: relative; display: inline-block; padding: 0 3px; margin: 0 -3px; z-index: 0; }
  .v-keys .kc-text .kw .kb { position: absolute; left: -2px; right: -2px; bottom: 5px; height: 56%; background: #FFD35C; border-radius: 5px; z-index: -1; transform-origin: 0 50%; }
  .v-keys .kc-text .kw.alt .kb { background: #FFB9A6; }
  .v-keys .kc-box { position: relative; background: #fff; border: 4px solid #2F7DF4; border-radius: 22px; padding: 20px 26px 22px; box-shadow: 0 18px 36px rgba(20,15,10,0.28); opacity: 0; will-change: transform; }
  .v-keys .kc-boxhead { display: flex; align-items: center; gap: 14px; margin-bottom: 8px; }
  .v-keys .kc-bulb { width: 46px; height: 46px; border-radius: 50%; background: #2F7DF4; display: flex; align-items: center; justify-content: center; flex: none; }
  .v-keys .kc-bulb svg { width: 26px; height: 26px; display: block; }
  .v-keys .kc-kicker { font-size: 20px; font-weight: 900; letter-spacing: 0.16em; color: #2F7DF4; white-space: nowrap; }
  .v-keys .kc-take { font-size: 35px; font-weight: 900; line-height: 1.34; color: #1E1F22; }
  body.t-cream .v-keys .kc-box { border-color: #E5533A; box-shadow: 0 18px 34px rgba(40,25,10,0.2); }
  body.t-cream .v-keys .kc-bulb { background: #E5533A; }
  body.t-cream .v-keys .kc-kicker { color: #E5533A; }

  /* ---- paper-strip (from paper-strip-title): paper strips unroll from the left edge, a red seal stamps last ---- */
  .v-strip { left: 0; top: 0; width: 720px; height: 1272px; }
  .v-strip .st-wrap { position: absolute; left: 0; right: 0; top: 190px; display: flex; flex-direction: column; align-items: center; gap: 26px; }
  .v-strip .st-row { position: relative; display: flex; align-items: center; justify-content: center; height: 104px; padding: 0 42px; background: linear-gradient(180deg, #F6E3BC 0%, #EFD4A2 100%); box-shadow: 0 16px 30px rgba(12,8,4,0.42); overflow: hidden; opacity: 0; will-change: clip-path; }
  .v-strip .st-row.alt { background: linear-gradient(180deg, #F3DCAE 0%, #E9CC97 100%); }
  .v-strip .st-txt { position: relative; z-index: 1; font-family: "KaiTi", "STKaiti", "Kaiti SC", "楷体", serif; font-weight: 700; font-size: 54px; letter-spacing: 4px; color: #3A2A1A; white-space: nowrap; line-height: 1; padding-top: 2px; }
  .v-strip .st-fiber { position: absolute; inset: 0; background: repeating-linear-gradient(0deg, rgba(90,60,25,0.05) 0 1px, transparent 1px 5px); pointer-events: none; }
  .v-strip .st-seal { position: absolute; width: 86px; height: 86px; border-radius: 10px; background: #C8402E; color: #F7EBD3; display: flex; align-items: center; justify-content: center; font-family: "KaiTi", "STKaiti", "Kaiti SC", serif; font-weight: 700; font-size: 56px; line-height: 1; box-shadow: 0 8px 18px rgba(70,18,8,0.45); transform-origin: 50% 50%; opacity: 0; z-index: 3; will-change: transform; }
  body.t-cream .v-strip .st-row { box-shadow: 0 15px 28px rgba(70,45,20,0.26); }
  body.t-cream .v-strip .st-row::after { content: ''; position: absolute; inset: 0; border: 1px solid rgba(255,255,255,0.5); border-radius: 3px; pointer-events: none; }

  /* ---- B-roll light sweep (from image light-sweep / glint): a soft anamorphic sheen crosses each photo once ---- */
  #broll .br-sheen { position: absolute; top: -10%; left: 0; width: 260px; height: 120%; background: linear-gradient(100deg, rgba(255,255,255,0) 0%, rgba(255,255,255,0.10) 30%, rgba(255,255,255,0.40) 50%, rgba(255,255,255,0.10) 70%, rgba(255,255,255,0) 100%); transform: translateX(-320px) skewX(-14deg); opacity: 0; mix-blend-mode: screen; pointer-events: none; }
  body.t-cream #broll .br-sheen { mix-blend-mode: soft-light; opacity: 0; }

  /* ================= 3.8.4: poster theme (bold_poster 大字海报: 亮黄底 + 墨黑巨字 + 红块 + 硬边阴影) ================= */
  body.t-poster #stage { background: radial-gradient(900px 780px at 50% 22%, #FFD94F 0%, #FFCE2A 60%, #FFC10F 100%); }
  body.t-poster #fxLayer, body.t-poster #hudWrap, body.t-poster #flash { display: none !important; }
  body.t-poster #caption { background: #141414; border-color: #141414; border-radius: 8px;
    box-shadow: 8px 8px 0 rgba(20,20,20,0.30), inset 0 -5px 0 #FFD23F; text-shadow: none; }
  body.t-poster #caption .cap-hot { color: #FFD23F; }
  body.t-poster #pipRing { box-shadow: 0 0 0 5px #141414, 0 0 0 10px #FFD23F, 0 16px 30px rgba(20,15,0,0.42); }
  body.t-poster #pipRing .pip-dash { display: none; }
  body.t-poster #pipRing .pip-tag { background: #141414; color: #FFD23F; border-color: #141414; border-radius: 4px; box-shadow: none; }
  /* hero */
  body.t-poster .v-hero .hero-tag .tag { background: #E5342B !important; color: #fff !important; border-radius: 4px; box-shadow: none; }
  body.t-poster .v-hero .hero-ribbon { background: #141414; border-radius: 4px; box-shadow: 8px 8px 0 #E5342B; transform: rotate(-1.2deg); }
  body.t-poster .v-hero .hero-title { color: #FFD23F; text-shadow: none; transform: none; }
  body.t-poster .v-hero .hero-sub { background: transparent; border: none; color: #FFD23F; margin-top: 8px;
    text-shadow: 3px 3px 0 #141414, -2px -2px 0 #141414, 2px -2px 0 #141414, -2px 2px 0 #141414; }
  /* number */
  body.t-poster .v-number .num-title { color: #FFD23F; text-shadow: 3px 3px 0 #141414, -2px -2px 0 #141414, 2px -2px 0 #141414, -2px 2px 0 #141414; }
  body.t-poster .v-number .num-big { color: #FFD23F; text-shadow: 6px 6px 0 #141414, -3px -3px 0 #141414, 3px -3px 0 #141414, -3px 3px 0 #141414, 3px 3px 0 #141414; }
  body.t-poster .v-number .num-unit { color: #FFD23F; text-shadow: 3px 3px 0 #141414, -2px -2px 0 #141414, 2px -2px 0 #141414, -2px 2px 0 #141414; }
  body.t-poster .v-number .num-desc { background: #FFF9E8; color: #141414; border: 3px solid #141414; border-radius: 8px; box-shadow: 6px 6px 0 #141414; text-shadow: none; }
  body.t-poster .v-number .num-rule { background: #141414; }
  /* focus */
  body.t-poster .v-focus .fc-panel { background: #FFF9E8; border: 3px solid #141414; border-radius: 10px; box-shadow: 8px 8px 0 #141414; }
  body.t-poster .v-focus .fc-c { border-color: #E5342B; }
  body.t-poster .v-focus .fc-title { color: #141414; text-shadow: none; }
  body.t-poster .v-focus .fc-item { background: #FFE38A; border: 2px solid #141414; color: #141414; }
  body.t-poster .v-focus .fc-scan { background: linear-gradient(180deg, transparent, rgba(229,52,43,0.24)); }
  /* warning bar */
  body.t-poster .v-warn { background: #FFF9E8; border: 3px solid #141414; border-radius: 8px; box-shadow: 8px 8px 0 #141414; clip-path: none; }
  body.t-poster .v-warn .warn-stripes { height: 12px; background: repeating-linear-gradient(45deg, #141414 0 14px, #FFD23F 14px 28px); }
  body.t-poster .v-warn .warn-badge { background: #E5342B; color: #fff; border-radius: 4px; }
  body.t-poster .v-warn .warn-title { color: #141414; text-shadow: none; font-weight: 900; }
  body.t-poster .v-warn .warn-chip { color: #141414; background: #FFE38A; border: 2px solid #141414; border-radius: 4px; font-weight: 800; }
  /* flow (connector-flow) */
  body.t-poster .v-flow .flow-title { color: #FFD23F; text-shadow: 3px 3px 0 #141414, -2px -2px 0 #141414, 2px -2px 0 #141414, -2px 2px 0 #141414; font-weight: 900; }
  body.t-poster .v-flow .flow-chip { background: #FFF9E8; color: #141414; border: 3px solid #141414; border-radius: 8px; box-shadow: 4px 4px 0 #141414; }
  body.t-poster .v-flow .flow-chip b { background: #141414; color: #FFD23F; }
  body.t-poster .v-flow.causal .flow-chip { background: #FFF9E8; color: #141414; border: 3px solid #141414; }
  body.t-poster .v-flow.causal .flow-chip b { background: #E5342B; color: #fff; }
  body.t-poster .v-flow .flow-arrow { color: #FFD23F; text-shadow: 2px 2px 0 #141414; }
  body.t-poster .v-flow .flow-rule { background: #141414; border-radius: 0; }
  body.t-poster .v-flow .flow-run { background: #E5342B; box-shadow: none; border-radius: 0; }
  /* list */
  body.t-poster .v-list .list-title { color: #FFD23F; text-shadow: 3px 3px 0 #141414, -2px -2px 0 #141414, 2px -2px 0 #141414, -2px 2px 0 #141414; }
  body.t-poster .v-list .list-row { background: #FFF9E8; color: #141414; border: 3px solid #141414; border-left: 10px solid #E5342B; border-radius: 6px; box-shadow: 6px 6px 0 #141414; }
  body.t-poster .v-list .list-check { background: #141414; }
  /* approval stamp */
  body.t-poster .v-stamp .stamp-seal { background: #E5342B; border-color: #141414; box-shadow: 8px 8px 0 #141414; }
  body.t-poster .v-stamp .seal-top { color: #FFE9C8; }
  body.t-poster .v-stamp .seal-main { color: #fff; text-shadow: none; }
  body.t-poster .v-stamp .stamp-note { background: #141414; border-color: #141414; color: #FFD23F; text-shadow: none; }
  body.t-poster .v-stamp .stamp-ring { border-color: #E5342B; }
  /* punch */
  body.t-poster #punch .pn-word, body.t-poster #punch .pn-q-text { color: #FFD23F;
    text-shadow: 5px 5px 0 #141414, -3px -3px 0 #141414, 3px -3px 0 #141414, -3px 3px 0 #141414, 3px 3px 0 #141414; }
  body.t-poster #punch .pn-kicker { color: #FFD23F; background: #141414; padding: 4px 16px; border-radius: 4px; text-shadow: none; }
  body.t-poster #punch .pn-kicker i { background: #E5342B; box-shadow: none; }
  body.t-poster #punch .pn-flash, body.t-poster #punch .pn-ghost, body.t-poster #punch .pn-wm,
  body.t-poster #punch .pn-q-ghost, body.t-poster #punch .pn-q-rings { display: none; }
  body.t-poster #punch .pn-q-mark { color: #E5342B; text-shadow: 4px 4px 0 #141414; }
  body.t-poster #punch .pn-sub { background: #141414; border-color: #141414; color: #FFD23F; border-radius: 4px; text-shadow: none; }
  /* takeover on poster: yellow field, ink type, red accents */
  body.t-poster .v-takeover .tk-bg { background: radial-gradient(900px 780px at 50% 20%, #FFD94F 0%, #FFCE2A 58%, #FFC10F 100%); }
  body.t-poster .v-takeover .tk-bg::after { content: ''; position: absolute; inset: 0; pointer-events: none;
    background-image: radial-gradient(rgba(20,20,20,.15) 1.5px, transparent 1.7px); background-size: 24px 24px; }
  body.t-poster .v-takeover .tk-photo, body.t-poster .v-takeover .tk-grid, body.t-poster .v-takeover .tk-dots, body.t-poster .v-takeover .tk-lines,
  body.t-poster .v-takeover .tk-glow, body.t-poster .v-takeover .tk-scan, body.t-poster .v-takeover .tk-backnum, body.t-poster .v-takeover .tk-code { display: none; }
  body.t-poster .v-takeover .tk-kicker { color: #141414; }
  body.t-poster .v-takeover .tk-kicker .dot { background: #E5342B; box-shadow: none; }
  body.t-poster .v-takeover .tk-title { color: #141414; text-shadow: 5px 5px 0 #E5342B; }
  body.t-poster .v-takeover .tk-ghost, body.t-poster .v-takeover .tk-mark, body.t-poster .v-takeover .tk-bar { display: none; }
  body.t-poster .v-takeover .tk-foot { background: #141414; color: #FFD23F; border: 1px solid #141414; border-left: 8px solid #E5342B; border-radius: 4px; }
  body.t-poster .v-takeover .tk-foot:empty { display: none; }
  body.t-poster .v-takeover .ps-line { border-bottom: 4px solid #141414; }
  body.t-poster .v-takeover .ps-line .ps-idx { color: #E5342B; }
  body.t-poster .v-takeover .ps-line .ps-outline { -webkit-text-stroke: 2.5px rgba(20,20,20,0.45); }
  body.t-poster .v-takeover .ps-line .ps-fill { color: #141414; text-shadow: none; }
  body.t-poster .v-takeover .ps-line .ps-underline { background: #E5342B; height: 10px; bottom: 6px; }
  body.t-poster .v-takeover .ps-line .ps-sheen { display: none; }
  body.t-poster .v-takeover .tk-board.rows .tk-item { background: #FFF9E8; border: 3px solid #141414; border-radius: 8px; clip-path: none; box-shadow: 6px 6px 0 #141414; }
  body.t-poster .v-takeover .tk-board.rows .tk-idx { color: #E5342B; }
  body.t-poster .v-takeover .tk-board.rows .tk-label { color: #141414; }
  body.t-poster .v-takeover .tk-board.grid .tk-item { background: #FFF9E8; border: 3px solid #141414; border-radius: 8px; clip-path: none; box-shadow: 6px 6px 0 #141414; }
  body.t-poster .v-takeover .tk-board.grid .tk-idx { color: #E5342B; }
  body.t-poster .v-takeover .tk-board.grid .tk-label { color: #141414; text-shadow: none; }
  /* broll card */
  body.t-poster #broll { background: #141414; }
  body.t-poster #broll.mode-card { background: radial-gradient(120% 78% at 50% 40%, #FFD94F 0%, #FFC414 78%); }
  body.t-poster #broll .br-card-frame { border: 4px solid #141414; border-radius: 10px; box-shadow: 10px 10px 0 #141414; }
  body.t-poster #broll .br-card-cap b { color: #141414; text-shadow: none; }
  body.t-poster #broll .br-card-cap span { color: rgba(20,20,20,0.66); }
  body.t-poster #broll.mode-card .br-bar { background: #141414; height: 8px; }
  body.t-poster #broll.mode-card .br-no { color: #141414; text-shadow: none; }
  body.t-poster #broll.mode-card .br-no i { background: #E5342B; box-shadow: none; }
  body.t-poster #broll.mode-card .br-credit { color: rgba(20,20,20,0.66); text-shadow: none; }
  body.t-poster #broll.mode-card .br-cat { background: #141414; border-color: #141414; color: #FFD23F; border-radius: 4px; text-shadow: none; }
  body.t-poster #broll .br-sheen { opacity: 0; }
  /* semantic tag chips on poster: black chip + yellow text (hero tag stays red) */
  body.t-poster .motion .tag, body.t-poster #punch .tag { background: #141414 !important; color: #FFD23F !important; border-radius: 4px; box-shadow: none; }
  /* compare-split (versus) */
  body.t-poster .v-versus .vs-title { color: #FFD23F; text-shadow: 3px 3px 0 #141414, -2px -2px 0 #141414, 2px -2px 0 #141414, -2px 2px 0 #141414; }
  body.t-poster .v-versus .vs-panel { clip-path: none; border: 3px solid #141414; border-radius: 8px; box-shadow: 6px 6px 0 #141414; }
  body.t-poster .v-versus .vs-panel.left { background: #FFF9E8; color: #141414; border: 3px solid #141414; }
  body.t-poster .v-versus .vs-panel.right { background: #E5342B; color: #FFF9E8; border: 3px solid #141414; }
  body.t-poster .v-versus .vs-ring { border-color: #141414; }
  body.t-poster .v-versus .vs-badge { background: #FFD23F; color: #141414; border: 4px solid #141414; box-shadow: 4px 4px 0 #141414; }
</style>
</head>
<body>
<div id="viewport">
  <div id="stage">
    <div id="takeover"></div>
    <div id="media"><video id="vid" playsinline preload="auto"></video><img id="pipeImg" alt="" style="position:absolute;inset:0;width:720px;height:1272px;object-fit:contain;display:none;" /></div>
    <div id="broll">
      <img class="br-img" id="brollImg" alt="" />
      <div class="br-sheen" id="brollSheen"></div>
      <div class="br-card" id="brCard">
        <div class="br-card-frame"><img id="brCardImg" alt="" /><div class="br-sheen" id="brCardSheen"></div></div>
        <div class="br-card-cap"><b id="brCardTitle"></b><span id="brCardDesc"></span></div>
      </div>
      <div class="br-shade"></div>
      <div class="br-bar"></div>
      <div class="br-head">
        <div>
          <div class="br-no"><i></i><span id="brNo">B-ROLL 01 / 05</span></div>
          <div class="br-credit" id="brCredit"></div>
        </div>
        <div class="br-cat" id="brCat"></div>
      </div>
    </div>
    <div id="fxLayer">
      <div class="glow" id="g1"></div>
      <div class="glow" id="g2"></div>
      <div id="fxGrid"></div>
      <div id="fxLines"></div>
      <div id="fxScan"></div>
      <div class="fx-halo" id="fxHalo"></div>
      <div id="fxBeam"></div>
      <div class="fx-ring" id="fxRing" style="left:280px;top:100px;width:160px;height:160px;"></div>
      <div id="fxParticles"></div>
    </div>
    <div id="hudWrap">
      <div id="hudFrame"><i class="hc tl"></i><i class="hc tr"></i><i class="hc bl"></i><i class="hc br"></i></div>
      <div id="hudTop"><span>BSY // 设计 AI 快讯</span><span id="hudCode">TC 00:00:00:00</span><span class="hud-sync"><i></i>SYNC</span></div>
    </div>
    <div id="pipRing"><i class="pip-dash"></i><span class="pip-tag">高龙</span></div>
    <div id="creamFrame"></div>
    <div id="cards"></div>
    <div id="punch"></div>
    <div id="caption"></div>
    <div id="flash"></div>
    <svg id="emphSvg" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 720 1272"></svg>
    <div id="controls">
      <button id="playBtn">▶</button>
      <input id="scrub" type="range" min="0" max="1000" value="0" />
      <span id="t">0.0 / 0.0</span>
    </div>
  </div>
</div>
<script>
const DATA = /*__DATA__*/;
const DURATION = DATA.duration;
const QS = new URLSearchParams(location.search);
const STILL = QS.get('still') === '1';
const STILL_FRAME = QS.get('frame') || '';
const HI = QS.get('hi') === '1';
const PIPE = QS.get('pipe') === '1';
const MEDIA_SRC = QS.get('media') || '../edit/rough_cut_v3.mp4';
const START_T = parseFloat(QS.get('t') || '0');
if (STILL || HI) document.body.classList.add('still');

const stage = document.getElementById('stage');
const mediaEl = document.getElementById('media');
if (STILL_FRAME) {
  const img = document.createElement('img');
  img.src = STILL_FRAME;
  img.style.cssText = 'position:absolute;inset:0;width:720px;height:1272px;object-fit:contain;';
  mediaEl.appendChild(img);
}
function fitStage(){
  const s = HI ? 1 : Math.min(window.innerWidth / 720, window.innerHeight / 1272);
  stage.style.transform = 'scale(' + s + ')';
}
window.addEventListener('resize', fitStage);
fitStage();

const vid = document.getElementById('vid');
const pipeImg = document.getElementById('pipeImg');
if (PIPE) { vid.style.display = 'none'; vid.removeAttribute('src'); pipeImg.style.display = 'block'; }
else if (!STILL_FRAME) vid.src = MEDIA_SRC;
const cardsRoot = document.getElementById('cards');
const captionEl = document.getElementById('caption');
const brollEl = document.getElementById('broll');
const brollImg = document.getElementById('brollImg');
const brollSheen = document.getElementById('brollSheen');
const brCard = document.getElementById('brCard');
const brCardImg = document.getElementById('brCardImg');
const brCardSheen = document.getElementById('brCardSheen');
const brCardTitle = document.getElementById('brCardTitle');
const brCardDesc = document.getElementById('brCardDesc');
const brNo = document.getElementById('brNo');
const brCat = document.getElementById('brCat');
const brCredit = document.getElementById('brCredit');
let _brollIdx = -1;
const tl = gsap.timeline({ paused: true });

function esc(s){
  return String(s || '').replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
}
const TAG_STYLE = {
  question: ['提问', '#2F7DF4', '#fff'],
  warning: ['提醒', '#FF9A3C', '#1c1207'],
  compare: ['对比', '#2F7DF4', '#fff'],
  number: ['算账', '#FFB347', '#1c1207'],
  process: ['路径', '#2F7DF4', '#fff'],
  list: ['清单', '#2F7DF4', '#fff'],
  causality: ['因果', '#FF9A3C', '#1c1207'],
  result: ['结论', '#FF8A2B', '#fff'],
  verify: ['核验', '#2F7DF4', '#fff'],
  timeline: ['同步', '#2F7DF4', '#fff'],
  confirmation: ['确认', '#FF8A2B', '#fff']
};
function tagHtml(n){
  const t = TAG_STYLE[n.semantic_tag] || [n.semantic_tag || '', '#2F7DF4', '#fff'];
  return '<span class="tag" style="background:' + t[1] + ';color:' + t[2] + '">' + esc(t[0]) + '</span>';
}
function splitParts(s, re){
  return String(s || '').split(re || /[|｜]/).map(x => x.trim()).filter(Boolean);
}
function variantOf(n){
  if (isTakeover(n)) return 'takeover';
  const r = n.recipe, card = n.reference && n.reference.card;
  if (r === 'impact-pop') return 'hero';
  if (r === 'warning-shake') return 'warn';
  if (r === 'compare-split' || r === 'before-after-reveal' || r === 'scan-verify') return 'versus';
  if (r === 'counter-roll' || card === 'counter-confetti') return 'number';
  if (r === 'connector-flow' || r === 'timeline-lock' || r === 'seekable-type') return 'flow';
  if (r === 'stagger-list' || r === 'split-reveal' || card === 'list-reveal') return 'list';
  if (r === 'focus-frame' || r === 'spotlight-mask' || card === 'spotlight-hero-card') return 'focus';
  if (r === 'approval-stamp') return 'stamp';
  if (r === 'glass-notification') return 'toast';
  if (r === 'section-head') return 'section';
  if (r === 'check-chips') return 'chips';
  if (r === 'stamp-slam') return 'slam';
  if (r === 'doc-mark') return 'doc';
  if (r === 'key-card') return 'keys';
  if (r === 'paper-strip') return 'strip';
  return 'hero';
}

function splitChars(el){
  if (!el) return [];
  const txt = el.textContent || '';
  el.textContent = '';
  Array.from(txt).forEach(ch => {
    const sp = document.createElement('span');
    sp.className = 'k-char';
    sp.textContent = ch === ' ' ? '\u00A0' : ch;
    el.appendChild(sp);
  });
  return el.querySelectorAll('.k-char');
}
const SCRAMBLE_GLYPHS = '01<>/#%+=_ABCDEFXZ';
const PIP = DATA.pip;
const STYLE = DATA.style || {};
const CREAM = STYLE.theme === 'cream';
const POSTER = STYLE.theme === 'poster';
const LIGHT = CREAM || POSTER;
const PIP_ROUND = PIP.mode === 'rounded' && !!(PIP.dest || []).length;
if (CREAM) document.body.classList.add('t-cream');
if (POSTER) document.body.classList.add('t-poster');
if (PIP_ROUND) {
  const pr = document.getElementById('pipRing');
  pr.style.left = PIP.dest[0] + 'px'; pr.style.top = PIP.dest[1] + 'px';
  pr.style.width = PIP.dest[2] + 'px'; pr.style.height = PIP.dest[3] + 'px';
  pr.style.borderRadius = (PIP.dest[4] || 26) + 'px';
}
document.querySelector(".pip-tag").textContent=DATA.speaker;
function scrambleTextAt(text, t, s, dur, seed){
  const chars = Array.from(text || '');
  const p = Math.max(0, Math.min(1, (t - s) / dur));
  if (p >= 1) return text;
  const n = chars.length, resolved = p * (n + 2), tick = Math.floor(t * 16);
  let out = '';
  for (let i = 0; i < n; i++){
    const ch = chars[i];
    if (ch === ' ' || ch === '\u3000'){ out += ch; continue; }
    if (i < Math.floor(resolved)){ out += ch; continue; }
    if (i > resolved + 1.5){ out += '\u3000'; continue; }
    out += SCRAMBLE_GLYPHS[(i * 131 + seed * 977 + tick * 37) % SCRAMBLE_GLYPHS.length];
  }
  return out;
}
function isTakeover(n){ return !!(DATA.takeover && DATA.takeover.nodes && DATA.takeover.nodes[n.node_id]); }

let numberSide = 0;
let _tkIdx = -1;
function buildNode(n){
  const v = variantOf(n);
  const el = document.createElement('div');
  el.id = 'node-' + n.node_id;
  el.className = 'motion v-' + v;
  el.dataset.variant = v;
  const title = esc(n.preview_title || n.title || '');
  const body = esc(n.preview_body || n.body || '');
  const rawBody = n.preview_body || n.body || '';

  if (v === 'takeover'){
    const cfg = DATA.takeover.nodes[n.node_id];
    const items = cfg.items || [];
    const ghost = esc(cfg.ghost || '?');
    const layout = cfg.layout || 'rows';
    const pad2 = k => String(k).padStart(2, '0');
    // 3.8.0: 每张接管的底纹轮换（网格→点阵→留白→斜线），顶部扫描蓝条只给第一张接管；
    // takeover.json 里可用 "decor": "grid|dots|lines|none" 或 "scan": true/false 单独指定。
    _tkIdx++;
    const tkSeq = DATA.takeover.decor_cycle || ['grid', 'dots', 'none', 'lines'];
    const decor = (cfg.decor && cfg.decor !== 'auto') ? cfg.decor : tkSeq[_tkIdx % tkSeq.length];
    const scanOn = (cfg.scan !== undefined) ? !!cfg.scan : (_tkIdx === 0);
    const decoHtml = decor === 'grid' ? '<div class="tk-grid"></div>'
      : (decor === 'dots' ? '<div class="tk-dots"></div>' : (decor === 'lines' ? '<div class="tk-lines"></div>' : ''));
    const bg = '<div class="tk-bg"></div><div class="tk-photo"></div>' + decoHtml
      + '<div class="tk-glow tk-gA"></div><div class="tk-glow tk-gB"></div>'
      + '<div class="tk-backnum">' + esc(cfg.back_num || '') + '</div>' + (scanOn ? '<div class="tk-scan"></div>' : '');
    const head = '<div class="tk-head"><div class="tk-kicker"><i class="dot"></i>' + esc(cfg.kicker || '') + '</div>'
      + '<div class="tk-title">' + esc(cfg.title || '') + '</div>'
      + '<div class="tk-code">' + esc(cfg.code || '') + '</div></div>';
    const foot = '<div class="tk-foot">' + esc(cfg.footer || '') + '</div>';
    let board = '';
    if (layout === 'deck'){
      board = '<div class="tk-board deck"><div class="dk-stage">'
        + items.map((it, i) => '<div class="tk-item dk-card" data-i="' + i + '">'
            + '<div class="dk-top"><span class="dk-no">' + pad2(i + 1) + '</span><span class="dk-flag"><span class="f-idle">' + (i === 0 ? 'READY' : 'LOCKED') + '</span><span class="f-live">ACTIVE</span></span></div>'
            + '<div class="dk-label tk-label">' + esc(it.label) + '</div>'
            + '<div class="dk-ghost tk-ghost">' + ghost + '</div>'
            + '<div class="dk-foot"><span>NO.' + pad2(i + 1) + ' / ' + pad2(items.length) + '</span><span class="dk-state"><span class="s-idle">' + (i === 0 ? 'STANDBY' : 'QUEUED') + '</span><span class="s-live">REVEALED</span></span></div>'
            + '<div class="dk-sheen"></div><div class="tk-bar"><i></i></div></div>').join('')
        + '</div><div class="dk-chips">'
        + items.map((it, i) => '<span class="dk-chip" data-i="' + i + '"><span class="dk-chip-g">' + pad2(i + 1) + ' · ???</span><span class="dk-chip-l">' + pad2(i + 1) + ' · ' + esc(it.label) + '</span></span>').join('')
        + '</div></div>';
    } else if (layout === 'orbit'){
      const nn = Math.max(1, items.length), hubX = 314, hubY = 300, rx = 196, ry = 226;
      const nodesHtml = items.map((it, i) => {
        const ang = (-90 + i * 360 / nn) * Math.PI / 180;
        const ix = hubX + rx * Math.cos(ang), iy = hubY + ry * Math.sin(ang);
        const dx = ix - hubX, dy = iy - hubY, dist = Math.sqrt(dx * dx + dy * dy);
        const rot = Math.atan2(dy, dx) * 180 / Math.PI;
        return '<div class="orb-link" style="left:' + hubX + 'px;top:' + hubY + 'px;width:' + dist.toFixed(1) + 'px;transform:rotate(' + rot.toFixed(1) + 'deg)"></div>'
          + '<div class="tk-item orb-item" data-i="' + i + '" style="left:' + ix.toFixed(1) + 'px;top:' + iy.toFixed(1) + 'px">'
          + '<span class="orb-no">' + pad2(i + 1) + '</span><span class="tk-label">' + esc(it.label) + '</span>'
          + '<span class="tk-ghost">' + ghost + '</span><div class="tk-bar"><i></i></div></div>';
      }).join('');
      board = '<div class="tk-board orbit">'
        + '<div class="orb-ring r1"></div><div class="orb-ring r2"></div>' + nodesHtml
        + '<div class="orb-hub"><div class="orb-hub-n">' + pad2(nn) + '</div><div class="orb-hub-t">ITEMS</div></div></div>';
    } else if (layout === 'terminal'){
      board = '<div class="tk-board term"><div class="term-win">'
        + '<div class="term-bar"><i class="tdot r"></i><i class="tdot y"></i><i class="tdot g"></i>'
        + '<span class="term-title">bishengyun://brief — zsh</span><span class="term-tag">' + esc(cfg.code || '') + '</span></div>'
        + '<div class="term-body"><div class="term-cmd">$ brief --reveal ' + esc(cfg.title || '') + '<span class="term-cur"></span></div>'
        + items.map((it, i) => '<div class="tk-item term-line" data-i="' + i + '">'
            + '<span class="term-ln">' + pad2(i + 1) + '</span><span class="term-arrow">▸</span>'
            + '<span class="tk-label">' + esc(it.label) + '</span><span class="tk-ghost">' + '░'.repeat(5 + i) + '</span>'
            + '<span class="term-ok">✓</span><span class="term-hi"></span></div>').join('')
        + '<div class="term-end">$ <span class="term-cur"></span></div>'
        + '</div></div></div>';
    } else if (layout === 'poster'){
      const maxLen = Math.max(1, ...items.map(it => Array.from(String(it.label || '')).length));
      const fs = Math.min(112, Math.floor(540 / maxLen));
      board = '<div class="tk-board poster">'
        + items.map((it, i) => '<div class="tk-item ps-line" data-i="' + i + '">'
            + '<span class="ps-idx">' + pad2(i + 1) + '</span>'
            + '<span class="ps-text" style="font-size:' + fs + 'px"><span class="ps-outline">' + esc(it.label) + '</span><span class="ps-fill tk-label">' + esc(it.label) + '</span></span>'
            + '<span class="ps-ghost tk-ghost">' + ghost + '</span>'
            + '<span class="ps-underline"></span><span class="ps-sheen"></span></div>').join('')
        + '</div>';
    } else if (layout === 'ring'){
      // 3.8.1 文字环绕：词条卡片绕中心徽章成环（半径 236px），绕环缓慢摆动 ±16°
      const nn = Math.max(1, items.length);
      const slots = items.map((it, i) => {
        const ang = (-90 + i * 360 / nn) * Math.PI / 180;
        const x = Math.round(192 * Math.cos(ang)), y = Math.round(196 * Math.sin(ang));
        return '<div class="rg-slot" style="left:' + x + 'px;top:' + y + 'px"><div class="tk-item rg-item" data-i="' + i + '">'
          + '<span class="rg-no">' + pad2(i + 1) + '</span><span class="tk-label">' + esc(it.label) + '</span></div></div>';
      }).join('');
      board = '<div class="tk-board ring"><div class="rg-orbit"><div class="rg-ring"></div><div class="rg-ring r2"></div>' + slots + '</div>'
        + '<div class="rg-hub"><b>' + pad2(nn) + '</b><span>' + esc(cfg.hub || 'KEY POINTS') + '</span></div></div>';
    } else if (layout === 'float'){
      // 3.8.1 词卡漂浮：错落斜排（位置/角度固定表，可被 takeover.json 的 items[i].x/y/rot 覆盖）
      const FL = [{x:46,y:236,r:-4},{x:286,y:372,r:3},{x:86,y:512,r:-2.5},{x:300,y:650,r:3.5},{x:130,y:786,r:-3}];
      board = '<div class="tk-board float">'
        + items.map((it, i) => {
            const f = FL[i % FL.length]; const p = Object.assign({}, f, {x: it.x, y: it.y, r: it.rot});
            return '<div class="tk-item fl-item" data-i="' + i + '" style="left:' + p.x + 'px;top:' + p.y + 'px">'
              + '<span class="rg-no">' + pad2(i + 1) + '</span><span class="tk-label">' + esc(it.label) + '</span></div>';
          }).join('')
        + '</div>';
    } else if (layout === 'ladder'){
      // 3.8.0 新布局：阶梯递进 —— 每条比上一条右移 46px、下沉 182px，序号大字 + 词条，逐级亮起
      board = '<div class="tk-board ladder">'
        + items.map((it, i) => '<div class="tk-item ld-item" data-i="' + i + '" style="left:' + (i * 46) + 'px;top:' + (i * 182) + 'px">'
            + '<span class="ld-no">' + pad2(i + 1) + '</span><span class="tk-label">' + esc(it.label) + '</span>'
            + '<span class="tk-ghost">' + ghost + '</span><div class="tk-bar"><i></i></div></div>').join('')
        + '</div>';
    } else {
      board = '<div class="tk-board ' + (layout === 'grid' ? 'grid' : 'rows') + '">'
        + items.map((it, i) => '<div class="tk-item" data-i="' + i + '">'
            + '<div class="tk-idx">' + pad2(i + 1) + '</div>'
            + '<div class="tk-body"><div class="tk-label">' + esc(it.label) + '</div><div class="tk-ghost">' + ghost + '</div></div>'
            + '<div class="tk-mark">+</div><div class="tk-bar"><i></i></div></div>').join('')
        + '</div>';
    }
    el.innerHTML = bg + head + board + foot;
    document.getElementById('takeover').appendChild(el);
    splitChars(el.querySelector('.tk-title'));
    if (layout === 'deck') el.querySelectorAll('.dk-label').forEach(splitChars);
    if (layout === 'terminal') el.querySelectorAll('.term-line .tk-label').forEach(splitChars);
    return el;
  }

  if (v === 'hero'){
    el.innerHTML = '<div class="hero-tag">' + tagHtml(n) + '</div>'
      + '<div class="hero-ribbon"><span class="hero-title">' + title + '</span><div class="hero-sheen"></div><i class="hero-spark"></i></div>'
      + '<div class="hero-sub">' + body + '</div>';
    splitChars(el.querySelector('.hero-title'));
  } else if (v === 'warn'){
    const parts = splitParts(rawBody);
    el.innerHTML = '<div class="warn-stripes"></div><div class="warn-body">'
      + '<div class="warn-head"><span class="warn-badge">!</span><span class="warn-title">' + title + '</span></div>'
      + '<div class="warn-items">' + parts.map(p => '<span class="warn-chip">' + esc(p) + '</span>').join('') + '</div>'
      + '</div>';
  } else if (v === 'versus'){
    const parts = splitParts(rawBody);
    const left = parts[0] || rawBody, right = parts[1] || '';
    el.innerHTML = '<div class="vs-head">' + tagHtml(n) + '<span class="vs-title">' + title + '</span></div>'
      + '<div class="vs-row"><div class="vs-panel left">' + esc(left) + '</div><i class="vs-ring"></i><span class="vs-badge">VS</span>'
      + '<div class="vs-panel right">' + esc(right) + '</div></div>';
  } else if (v === 'number'){
    const side = (numberSide++ % 2 === 0) ? 'side-left' : 'side-right';
    el.classList.add(side);
    el.innerHTML = '<div class="num-head">' + tagHtml(n) + '<span class="num-title">' + title + '</span></div>'
      + '<div class="num-main"><span class="num-glow"></span><span class="num-big" id="num-' + n.node_id + '">0</span><span class="num-unit">' + esc(n.preview_unit || '') + '</span></div>'
      + '<div class="num-desc">' + body + '</div><div class="num-rule"><i class="num-tick"></i></div>';
  } else if (v === 'flow'){
    let parts = splitParts(rawBody);
    if (parts.length === 1 && /→|->/.test(parts[0])) parts = parts[0].split(/→|->/).map(x => x.trim()).filter(Boolean);
    if (n.semantic_tag === 'causality') el.classList.add('causal');
    const chips = parts.map((p, i) => (i ? '<span class="flow-arrow">›</span>' : '')
      + '<span class="flow-chip"><b>' + (i + 1) + '</b>' + esc(p) + '</span>').join('');
    el.innerHTML = '<div class="flow-head">' + tagHtml(n) + '<span class="flow-title">' + title + '</span></div>'
      + '<div class="flow-track">' + chips + '</div><div class="flow-rule"><i class="flow-run"></i></div>';
  } else if (v === 'list'){
    const parts = splitParts(rawBody);
    if (parts.length >= 5) el.classList.add('dense');
    el.innerHTML = '<div class="list-head">' + tagHtml(n) + '<span class="list-title">' + title + '</span></div>'
      + '<div class="list-rows">' + parts.map(p => '<div class="list-row"><span class="list-check">✓</span><span>' + esc(p) + '</span></div>').join('') + '</div>';
  } else if (v === 'focus'){
    const items = splitParts(rawBody, /[|｜·]/);
    el.innerHTML = '<div class="fc-panel"><i class="fc-c c1"></i><i class="fc-c c2"></i><i class="fc-c c3"></i><i class="fc-c c4"></i>'
      + '<div class="fc-scan"></div>' + tagHtml(n) + '<div class="fc-title">' + title + '</div>'
      + '<div class="fc-items">' + items.map(x => '<span class="fc-item">' + esc(x) + '</span>').join('') + '</div></div>';
    const ft = el.querySelector('.fc-title');
    ft.dataset.scrambleText = n.preview_title || '';
    ft.dataset.sStart = String(n.start);
    ft.dataset.sDur = '0.6';
    ft.dataset.sSeed = String(parseInt(n.node_id.replace(/\D/g, ''), 10) || 1);
  } else if (v === 'stamp'){
    el.innerHTML = '<div class="stamp-ring"></div>'
      + '<div class="stamp-seal"><div class="seal-top">毕昇云 · 结论</div><div class="seal-main">' + title + '</div></div>'
      + '<div class="stamp-note">' + body + '</div>';
  } else if (v === 'section'){
    // preview_title: headline; *word* marks the yellow marker highlight.  preview_body: "01|subline" | "01" | "subline"
    const rawT = n.preview_title || n.title || '';
    let num = '', sub = '';
    const rb = String(rawBody || '');
    const mm = rb.match(/^(\d{1,2})\s*[|｜]\s*(.*)$/);
    if (mm){ num = mm[1]; sub = mm[2]; } else if (/^\d{1,2}$/.test(rb.trim())){ num = rb.trim(); } else sub = rb;
    if (!num){ const m2 = String(n.node_id || '').match(/\d+/); num = String(((m2 ? parseInt(m2[0], 10) : 0) % 9) + 1).padStart(2, '0'); }
    num = num.padStart(2, '0');
    const hm = rawT.match(/^(.*?)\*([^*]+)\*(.*)$/s);
    const headHtml = hm
      ? esc(hm[1]) + '<span class="hlw"><span class="hl hl-bar"></span><span class="hlt">' + esc(hm[2]) + '</span></span>' + esc(hm[3])
      : esc(rawT);
    el.innerHTML = '<div class="sc-card"><div class="sc-num">' + esc(num) + '</div><div class="sc-head">' + headHtml + '</div>'
      + (sub ? '<div class="sc-sub">' + esc(sub) + '</div>' : '') + '</div>';
  } else if (v === 'chips'){
    const parts = splitParts(rawBody, /[|｜]/);
    const items = parts.length ? parts : (n.preview_title || n.title ? [n.preview_title || n.title] : []);
    const head = (parts.length && title) ? '<div class="cp-head">' + title + '</div>' : '';
    const st = (LIGHT || items.length > 4) ? 112 : 100;
    const gapY = (LIGHT || items.length > 4) ? 108 : 96;
    const fs = items.length > 4 ? 36 : 42;
    el.innerHTML = head + items.map((p, i) =>
      '<div class="cp-chip" style="left:' + (56 + i * 82) + 'px;top:' + (330 + i * 108) + 'px;font-size:' + fs + 'px">'
      + '<span class="cp-tick"><svg viewBox="0 0 24 24"><path d="M5 12.6 L10 17.6 L19 7.4"/></svg></span><span>' + esc(p) + '</span></div>').join('');
  } else if (v === 'slam'){
    const txt = n.preview_title || n.title || '';
    const len = Math.max(1, Array.from(txt).length);
    const fs = Math.min(100, Math.floor(400 / len));
    el.innerHTML = '<div class="sl-box" style="font-size:' + fs + 'px">' + esc(txt)
      + '<svg viewBox="0 0 360 18" preserveAspectRatio="none"><path class="sl-wav" pathLength="1" d="M4 10 Q 18 2 32 10 T 60 10 T 88 10 T 116 10 T 144 10 T 172 10 T 200 10 T 228 10 T 256 10 T 284 10 T 312 10 T 340 10 T 356 10"/></svg></div>';
  } else if (v === 'doc'){
    // doc-mark: preview_title = heading (circled in red) | preview_body = body lines '|' split (line 1 gets the red marker) | preview_unit = big word on the red block
    const lines = splitParts(rawBody).slice(0, 3);
    const unit = String(n.preview_unit || '').trim() || '依据';
    const capMap = {verify: '依据', result: '结论', number: '数字', warning: '提醒', list: '要点', question: '问题'};
    const cap = '毕昇云 · ' + (capMap[n.semantic_tag] || '依据');
    const seed = 337 + (parseInt(String(n.node_id).replace(/\D/g, ''), 10) || 1) * 29;
    el.innerHTML = '<div class="dm-wrap">'
      + '<div class="dm-page">'
      +   '<div class="dm-top">' + tagHtml(n) + '<span>' + esc(cap) + '</span></div>'
      +   '<div class="dm-rule"></div>'
      +   '<div class="dm-head"><span>' + title + '</span>'
      +     '<svg class="dm-ring" viewBox="0 0 100 100" preserveAspectRatio="none"><path pathLength="1" d="'
      +     sketchEllipse(50, 50, 43.5, 42.5, seed, 1.08) + '"/></svg>'
      +   '</div>'
      +   (lines.length ? '<div class="dm-lines">' + lines.map((ln, i) => '<div class="dm-line">'
              + (i === 0 ? '<span class="dm-hl"></span>' : '') + '<span class="dm-t">' + esc(ln) + '</span></div>').join('') + '</div>' : '')
      +   '<div class="dm-pg">— 01 —</div>'
      + '</div>'
      + '<div class="dm-block"><div class="dm-blk-cap">' + esc(cap) + '</div><div class="dm-blk-main">' + esc(unit) + '</div></div>'
      + '</div>';
  } else if (v === 'keys'){
    // key-card: preview_title = the "remember this" takeaway | preview_body = paragraph with *key phrases* wiped in order
    const segs = String(rawBody || '').split(/(\*[^*]+\*)/).filter(Boolean);
    let hi = 0;
    const para = segs.map(sg => {
      const m = sg.match(/^\*([^*]+)\*$/);
      if (m){ const alt = (hi++ % 2) ? ' alt' : ''; return '<span class="kw' + alt + '"><span class="kb"></span>' + esc(m[1]) + '</span>'; }
      return esc(sg);
    }).join('');
    const plainLen = Array.from(String(rawBody || '').replace(/\*/g, '')).length;
    const pfs = plainLen > 78 ? 23 : (plainLen > 60 ? 26 : (plainLen > 42 ? 28 : 31));
    const tkLen = Array.from(String(n.preview_title || '')).length;
    const tfs = tkLen > 30 ? 26 : (tkLen > 22 ? 30 : 35);
    const hasBody = !!para;
    const bulb = '<svg viewBox="0 0 24 24" fill="none" stroke="#fff" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M9 18h6M10 21h4M12 3a6 6 0 0 0-3.6 10.8c.5.4.9 1 1 1.7l.1.5h5l.1-.5c.1-.7.5-1.3 1-1.7A6 6 0 0 0 12 3z"/></svg>';
    el.innerHTML = '<div class="kc-paper"><div class="kc-top">' + tagHtml(n) + '<span class="kc-label">划重点</span></div>'
      + '<div class="kc-text" style="font-size:' + (hasBody ? pfs : 36) + 'px">' + (hasBody ? para : esc(n.preview_title || '')) + '</div></div>'
      + (hasBody ? '<div class="kc-box"><div class="kc-boxhead"><span class="kc-bulb">' + bulb + '</span><span class="kc-kicker">记住这句</span></div>'
      + '<div class="kc-take" style="font-size:' + tfs + 'px">' + esc(n.preview_title || '') + '</div></div>' : '');
  } else if (v === 'strip'){
    // paper-strip: preview_title = headline, '|' splits up to 2 strips | preview_body = one-character seal glyph (default 毕)
    let rows = splitParts(String(n.preview_title || n.title || ''), /[|｜]/);
    if (!rows.length) rows = [String(n.preview_title || n.title || '')];
    if (rows.length > 2) rows = [rows[0], rows.slice(1).join(' ')];
    const maxLen = Math.max(1, ...rows.map(r => Array.from(r).length));
    const baseFs = maxLen <= 6 ? 56 : (maxLen <= 8 ? 48 : (maxLen <= 10 ? 42 : 36));
    const sealCh = Array.from(String(rawBody || '').trim())[0] || '毕';
    el.innerHTML = '<div class="st-wrap">' + rows.map((r, i) =>
      '<div class="st-row' + (i % 2 ? ' alt' : '') + '" data-i="' + i + '">'
      + '<span class="st-fiber"></span><span class="st-txt" style="font-size:' + (baseFs - i * 4) + 'px">' + esc(r) + '</span></div>').join('')
      + '</div><div class="st-seal">' + esc(sealCh) + '</div>';
  } else {
    el.innerHTML = '<div class="num-head">' + tagHtml(n) + '<span class="num-title">' + title + '</span></div>'
      + '<div class="toast-body">' + body + '</div><div class="toast-bar"><i></i></div>';
  }
  cardsRoot.appendChild(el);
  return el;
}

function fitPanels(el){
  const track = el.querySelector('.flow-track');
  if (track){
    let size = 21;
    const chips = track.querySelectorAll('.flow-chip');
    while (track.scrollWidth > 648 && size > 15){
      size -= 1;
      chips.forEach(c => c.style.fontSize = size + 'px');
    }
  }
  el.querySelectorAll('.vs-panel, .vs-title, .hero-title, .hero-sub, .num-desc, .seal-main, .stamp-note, .flow-title, .list-title').forEach(node => {
    let size = parseFloat(getComputedStyle(node).fontSize) || 20;
    const min = Math.max(14, size - 8);
    let guard = 0;
    while (node.scrollWidth > node.clientWidth + 1 && size > min && guard++ < 12){
      size -= 1;
      node.style.fontSize = size + 'px';
    }
  });
}

function animateNode(n, el, idx){
  const v = el.dataset.variant;
  const s = n.start, e = n.end, d = e - s;
  const exitAt = Math.max(s + 0.55, e - 0.32);

  if (v === 'takeover'){ animateTakeover(n, el, idx); return; }

  if (v === 'hero'){
    const tag = el.querySelector('.hero-tag'), ribbon = el.querySelector('.hero-ribbon'),
          sub = el.querySelector('.hero-sub'), tchars = el.querySelectorAll('.hero-title .k-char');
    tl.fromTo(el, { autoAlpha: 0 }, { autoAlpha: 1, duration: 0.1 }, s);
    tl.fromTo(tag, { autoAlpha: 0, y: -14 }, { autoAlpha: 1, y: 0, duration: 0.28, ease: 'power2.out' }, s);
    tl.fromTo(ribbon, { autoAlpha: 0, scale: 0.55, rotate: -6 },
              { autoAlpha: 1, scale: 1, rotate: 0, duration: 0.46, ease: 'back.out(1.9)' }, s + 0.08);
    if (tchars.length) tl.fromTo(tchars, { autoAlpha: 0, yPercent: 80, rotateX: -50 }, { autoAlpha: 1, yPercent: 0, rotateX: 0, duration: 0.36, ease: 'back.out(1.7)', stagger: 0.045 }, s + 0.17);
    tl.fromTo(sub, { autoAlpha: 0, y: 16 }, { autoAlpha: 1, y: 0, duration: 0.32, ease: 'power2.out' }, s + 0.3);
    if (d > 1.5) tl.to(ribbon, { scale: 1.04, duration: 0.22, yoyo: true, repeat: 1, ease: 'sine.inOut' }, s + 0.8);
    const sheen = el.querySelector('.hero-sheen'), spark = el.querySelector('.hero-spark');
    if (sheen) tl.fromTo(sheen, { x: -90, autoAlpha: 0 }, { x: 520, autoAlpha: 1, duration: 0.62, ease: 'power1.inOut' }, s + 0.42)
                    .to(sheen, { autoAlpha: 0, duration: 0.12 }, s + 1.04);
    if (spark) tl.fromTo(spark, { autoAlpha: 0, scale: 0, rotate: 0 }, { autoAlpha: 1, scale: 1, rotate: 90, duration: 0.34, ease: 'back.out(2.2)' }, s + 0.5)
                 .to(spark, { autoAlpha: 0, scale: 0.4, duration: 0.2 }, s + 1.15);
    tl.to([tag, sub], { autoAlpha: 0, y: -10, duration: 0.2, ease: 'power2.in' }, exitAt);
    tl.to(ribbon, { autoAlpha: 0, scale: 1.12, duration: 0.26, ease: 'power2.in' }, exitAt);
    tl.to(el, { autoAlpha: 0, duration: 0.16 }, exitAt + 0.12);
  } else if (v === 'warn'){
    const stripes = el.querySelector('.warn-stripes'), head = el.querySelector('.warn-head'),
          chips = el.querySelectorAll('.warn-chip');
    tl.fromTo(el, { autoAlpha: 0, x: -70, skewX: -8 },
              { autoAlpha: 1, x: 0, skewX: 0, duration: 0.36, ease: 'back.out(1.5)' }, s);
    tl.fromTo(stripes, { x: -70 }, { x: 0, duration: 0.4, ease: 'power2.out' }, s);
    tl.fromTo(head, { autoAlpha: 0, y: -8 }, { autoAlpha: 1, y: 0, duration: 0.26, ease: 'power2.out' }, s + 0.12);
    tl.fromTo(chips, { autoAlpha: 0, scale: 0.55, y: 8 },
              { autoAlpha: 1, scale: 1, y: 0, duration: 0.26, ease: 'back.out(1.8)', stagger: 0.12 }, s + 0.28);
    tl.to(el, { borderColor: '#ffd07a', duration: 0.28, yoyo: true, repeat: 1, ease: 'sine.inOut' }, s + 0.5);
    tl.to(el, { x: -8, duration: 0.06 }, s + 0.45).to(el, { x: 6, duration: 0.06 }, s + 0.51)
      .to(el, { x: -4, duration: 0.06 }, s + 0.57).to(el, { x: 0, duration: 0.06 }, s + 0.63);
    tl.to(el, { x: -6, skewX: 4, duration: 0.07 }, exitAt).to(el, { x: 4, skewX: -3, duration: 0.07 }, exitAt + 0.07);
    tl.to(el, { autoAlpha: 0, y: -14, duration: 0.22, ease: 'power2.in' }, exitAt + 0.12);
  } else if (v === 'versus'){
    const head = el.querySelector('.vs-head'), left = el.querySelector('.vs-panel.left'),
          right = el.querySelector('.vs-panel.right'), badge = el.querySelector('.vs-badge');
    tl.fromTo(el, { autoAlpha: 0 }, { autoAlpha: 1, duration: 0.1 }, s);
    tl.fromTo(head, { autoAlpha: 0, y: -10 }, { autoAlpha: 1, y: 0, duration: 0.26, ease: 'power2.out' }, s);
    tl.fromTo(left, { autoAlpha: 0, x: -56 }, { autoAlpha: 1, x: 0, duration: 0.42, ease: 'back.out(1.5)' }, s + 0.06);
    tl.fromTo(right, { autoAlpha: 0, x: 56 }, { autoAlpha: 1, x: 0, duration: 0.42, ease: 'back.out(1.5)' }, s + 0.14);
    tl.fromTo(badge, { autoAlpha: 0, scale: 0, rotate: -100 },
              { autoAlpha: 1, scale: 1, rotate: -8, duration: 0.36, ease: 'back.out(2)' }, s + 0.24);
    if (d > 1.4) tl.to(badge, { scale: 1.14, duration: 0.2, yoyo: true, repeat: 1, ease: 'sine.inOut' }, s + 0.78);
    const ring = el.querySelector('.vs-ring');
    if (ring) tl.fromTo(ring, { scale: 0.7, autoAlpha: 0.9 }, { scale: 2.6, autoAlpha: 0, duration: 0.6, ease: 'power2.out' }, s + 0.3)
                 .fromTo(ring, { scale: 0.7, autoAlpha: 0.7 }, { scale: 2.2, autoAlpha: 0, duration: 0.55, ease: 'power2.out' }, s + 1.0);
    tl.to(left, { autoAlpha: 0, x: -28, duration: 0.22, ease: 'power2.in' }, exitAt);
    tl.to(right, { autoAlpha: 0, x: 28, duration: 0.22, ease: 'power2.in' }, exitAt);
    tl.to(badge, { autoAlpha: 0, scale: 0.4, duration: 0.2, ease: 'power2.in' }, exitAt);
    tl.to(head, { autoAlpha: 0, y: -10, duration: 0.2 }, exitAt);
    tl.to(el, { autoAlpha: 0, duration: 0.14 }, exitAt + 0.14);
  } else if (v === 'number'){
    const head = el.querySelector('.num-head'), big = el.querySelector('.num-big'),
          unit = el.querySelector('.num-unit'), desc = el.querySelector('.num-desc'),
          rule = el.querySelector('.num-rule'), dots = el.querySelectorAll('.confetti i');
    const dir = el.classList.contains('side-right') ? -1 : 1;
    tl.fromTo(el, { autoAlpha: 0 }, { autoAlpha: 1, duration: 0.1 }, s);
    tl.fromTo(head, { autoAlpha: 0, y: -12 }, { autoAlpha: 1, y: 0, duration: 0.26, ease: 'power2.out' }, s);
    tl.fromTo(big, { autoAlpha: 0, scale: 0.35, rotate: -6 * dir },
              { autoAlpha: 1, scale: 1, rotate: 0, duration: 0.5, ease: 'back.out(1.8)' }, s + 0.06);
    tl.fromTo(rule, { scaleX: 0 }, { scaleX: 1, duration: 0.5, ease: 'power2.out' }, s + 0.1);
    tl.fromTo(unit, { autoAlpha: 0, x: 18 * dir }, { autoAlpha: 1, x: 0, duration: 0.3, ease: 'power2.out' }, s + 0.22);
    tl.fromTo(desc, { autoAlpha: 0, y: 14 }, { autoAlpha: 1, y: 0, duration: 0.3, ease: 'power2.out' }, s + 0.26);
    if (dots.length){
      tl.fromTo(dots, { scale: 0, autoAlpha: 0 }, { scale: 1, autoAlpha: 0.95, duration: 0.22, stagger: 0.025 }, s + 0.5)
        .to(dots, { autoAlpha: 0, duration: 0.25 }, s + 0.95);
    }
    if (d > 1.8) tl.to(big, { scale: 1.06, duration: 0.22, yoyo: true, repeat: 1, ease: 'sine.inOut' }, s + 1.0);
    const glow = el.querySelector('.num-glow'), tick = el.querySelector('.num-tick');
    if (glow) tl.fromTo(glow, { autoAlpha: 0, scale: 0.6 }, { autoAlpha: 0.9, scale: 1.08, duration: 0.5, ease: 'power2.out' }, s + 0.06)
                 .to(glow, { autoAlpha: 0.45, scale: 1, duration: 0.7, yoyo: true, repeat: Math.max(1, Math.floor((d - 0.6) / 0.7)), ease: 'sine.inOut' }, s + 0.56);
    if (tick) tl.fromTo(tick, { autoAlpha: 0, x: 0 }, { autoAlpha: 1, duration: 0.12 }, s + 0.1)
                 .to(tick, { x: 600, duration: 0.7, ease: 'power2.out' }, s + 0.16)
                 .to(tick, { autoAlpha: 0, duration: 0.18 }, s + 0.86);
    tl.to([head, desc], { autoAlpha: 0, y: -10, duration: 0.2, ease: 'power2.in' }, exitAt);
    tl.to(big, { autoAlpha: 0, y: -14, scale: 0.92, duration: 0.24, ease: 'power2.in' }, exitAt);
    tl.to([unit, rule], { autoAlpha: 0, duration: 0.2 }, exitAt + 0.04);
    tl.to(el, { autoAlpha: 0, duration: 0.12 }, exitAt + 0.14);
  } else if (v === 'flow'){
    const head = el.querySelector('.flow-head'), chips = el.querySelectorAll('.flow-chip'),
          arrows = el.querySelectorAll('.flow-arrow'), rule = el.querySelector('.flow-rule');
    const causal = el.classList.contains('causal');
    tl.fromTo(el, { autoAlpha: 0 }, { autoAlpha: 1, duration: 0.1 }, s);
    tl.fromTo(head, { autoAlpha: 0, y: -10 }, { autoAlpha: 1, y: 0, duration: 0.26, ease: 'power2.out' }, s);
    tl.fromTo(rule, { scaleX: 0, autoAlpha: 0 }, { scaleX: 1, autoAlpha: 1, duration: 0.5, ease: 'power2.out' }, s + 0.08);
    tl.fromTo(chips, { autoAlpha: 0, scale: 0.55, y: 10 },
              { autoAlpha: 1, scale: 1, y: 0, duration: 0.3, ease: 'back.out(1.9)', stagger: 0.16 }, s + 0.1);
    tl.fromTo(arrows, { autoAlpha: 0, scale: 0.3 }, { autoAlpha: 1, scale: 1, duration: 0.22, ease: 'back.out(2)', stagger: 0.16 }, s + 0.22);
    chips.forEach((chip, i) => {
      const at = s + 0.62 + i * 0.26;
      if (at + 0.36 < exitAt){
        tl.to(chip, { backgroundColor: causal ? '#ff8a2b' : '#2F7DF4', color: causal ? '#1c1207' : '#ffffff',
                      borderColor: '#ff8a2b', scale: 1.08, duration: 0.16, yoyo: true, repeat: 1, ease: 'power1.inOut' }, at);
      }
    });
    const run = el.querySelector('.flow-run');
    if (run) tl.fromTo(run, { x: 0, autoAlpha: 0 }, { autoAlpha: 1, duration: 0.15 }, s + 0.5)
                 .to(run, { x: 600, duration: 0.8, ease: 'power1.inOut' }, s + 0.55)
                 .to(run, { autoAlpha: 0, duration: 0.2 }, s + 1.3);
    tl.to([head, rule], { autoAlpha: 0, duration: 0.2, ease: 'power2.in' }, exitAt);
    tl.to(chips, { autoAlpha: 0, y: -12, duration: 0.2, ease: 'power2.in', stagger: 0.04 }, exitAt);
    tl.to(arrows, { autoAlpha: 0, duration: 0.16 }, exitAt);
    tl.to(el, { autoAlpha: 0, duration: 0.14 }, exitAt + 0.16);
  } else if (v === 'list'){
    const head = el.querySelector('.list-head'), rows = el.querySelectorAll('.list-row'),
          checks = el.querySelectorAll('.list-check');
    tl.fromTo(el, { autoAlpha: 0 }, { autoAlpha: 1, duration: 0.1 }, s);
    tl.fromTo(head, { autoAlpha: 0, y: -10 }, { autoAlpha: 1, y: 0, duration: 0.26, ease: 'power2.out' }, s);
    tl.fromTo(rows, { autoAlpha: 0, x: -48 }, { autoAlpha: 1, x: 0, duration: 0.34, ease: 'power2.out', stagger: 0.1 }, s + 0.08);
    tl.fromTo(checks, { scale: 0, rotate: -70 }, { scale: 1, rotate: 0, duration: 0.28, ease: 'back.out(2)', stagger: 0.1 }, s + 0.18);
    if (d > 1.6) tl.to(checks[checks.length - 1], { scale: 1.3, duration: 0.2, yoyo: true, repeat: 1, ease: 'sine.inOut' }, s + 0.3 + rows.length * 0.1);
    tl.to(rows, { autoAlpha: 0, x: 28, duration: 0.22, ease: 'power2.in', stagger: 0.035 }, exitAt);
    tl.to(head, { autoAlpha: 0, y: -10, duration: 0.2 }, exitAt);
    tl.to(el, { autoAlpha: 0, duration: 0.14 }, exitAt + 0.2 + rows.length * 0.035);
  } else if (v === 'focus'){
    const panel = el.querySelector('.fc-panel'), brackets = el.querySelectorAll('.fc-c'),
          scan = el.querySelector('.fc-scan'), titleEl = el.querySelector('.fc-title'),
          items = el.querySelectorAll('.fc-item');
    tl.fromTo(el, { autoAlpha: 0, scale: 0.94 }, { autoAlpha: 1, scale: 1, duration: 0.28, ease: 'power2.out' }, s);
    tl.fromTo(brackets, { autoAlpha: 0, scale: 2.2 }, { autoAlpha: 1, scale: 1, duration: 0.3, ease: 'power2.out', stagger: 0.05 }, s + 0.06);
    tl.fromTo(titleEl, { autoAlpha: 0, y: 14 }, { autoAlpha: 1, y: 0, duration: 0.3, ease: 'power2.out' }, s + 0.14);
    tl.fromTo(items, { autoAlpha: 0, scale: 0.6 }, { autoAlpha: 1, scale: 1, duration: 0.26, ease: 'back.out(1.8)', stagger: 0.08 }, s + 0.28);
    tl.fromTo(scan, { yPercent: -10, autoAlpha: 0 }, { yPercent: 380, autoAlpha: 1, duration: 0.75, ease: 'power1.inOut' }, s + 0.1)
      .to(scan, { autoAlpha: 0, duration: 0.2 }, s + 0.85);
    if (d > 2.6){
      tl.fromTo(scan, { yPercent: -10, autoAlpha: 0 }, { yPercent: 380, autoAlpha: 1, duration: 0.85, ease: 'power1.inOut' }, s + 1.25)
        .to(scan, { autoAlpha: 0, duration: 0.2 }, s + 2.1);
    }
    tl.to(brackets, { borderColor: '#ffb347', duration: 0.24, yoyo: true, repeat: 1, ease: 'sine.inOut' }, s + 0.72);
    tl.to(panel, { autoAlpha: 0, scale: 0.96, duration: 0.24, ease: 'power2.in' }, exitAt);
    tl.to(el, { autoAlpha: 0, duration: 0.14 }, exitAt + 0.14);
  } else if (v === 'section'){
    const num = el.querySelector('.sc-num'), head = el.querySelector('.sc-head'),
          hl = el.querySelector('.hl-bar'), sub = el.querySelector('.sc-sub');
    tl.set(el, { autoAlpha: 0 }, 0);
    tl.to(el, { autoAlpha: 1, duration: 0.08 }, s);
    tl.fromTo(num, { autoAlpha: 0, scale: 0.55 }, { autoAlpha: 1, scale: 1, rotate: -2.2, duration: 0.34, ease: 'back.out(2.2)' }, s + 0.02);
    tl.fromTo(head, { autoAlpha: 0, y: 20 }, { autoAlpha: 1, y: 0, duration: 0.30, ease: 'power2.out' }, s + 0.10);
    if (hl) tl.fromTo(hl, { scaleX: 0, skewX: -10 }, { scaleX: 1, skewX: -10, duration: 0.28, ease: 'power2.out' }, s + 0.36);
    if (sub) tl.fromTo(sub, { autoAlpha: 0, y: 10 }, { autoAlpha: 1, y: 0, duration: 0.26, ease: 'power2.out' }, s + 0.40);
    tl.to(el, { autoAlpha: 0, y: -18, duration: 0.24, ease: 'power2.in' }, exitAt);
  } else if (v === 'chips'){
    const chips = el.querySelectorAll('.cp-chip'), ticks = el.querySelectorAll('.cp-tick'), head = el.querySelector('.cp-head');
    tl.set(el, { autoAlpha: 0 }, 0);
    tl.to(el, { autoAlpha: 1, duration: 0.08 }, s);
    if (head) tl.fromTo(head, { autoAlpha: 0, y: -10 }, { autoAlpha: 1, y: 0, duration: 0.24, ease: 'power2.out' }, s);
    chips.forEach((c, i) => {
      const at = s + 0.10 + i * 0.24;
      tl.fromTo(c, { autoAlpha: 0, y: 30, scale: 0.74, rotate: 0 },
                   { autoAlpha: 1, y: 0, scale: 1, rotate: (i % 2 ? 1.3 : -1.5), duration: 0.42, ease: 'back.out(2.4)' }, at);
      tl.fromTo(ticks[i], { scale: 0, rotate: -70 }, { scale: 1, rotate: 0, duration: 0.30, ease: 'back.out(2.6)' }, at + 0.10);
    });
    tl.to(chips, { autoAlpha: 0, y: -26, duration: 0.22, ease: 'power2.in', stagger: 0.03 }, exitAt);
    tl.to(el, { autoAlpha: 0, duration: 0.14 }, exitAt + 0.14 + chips.length * 0.03);
  } else if (v === 'slam'){
    const box = el.querySelector('.sl-box'), wav = el.querySelector('.sl-wav');
    tl.set(el, { autoAlpha: 0 }, 0);
    tl.set(box, { scale: 1.42, rotate: -19, y: -58 }, 0);
    tl.to(el, { autoAlpha: 1, duration: 0.06 }, s);
    tl.fromTo(box, { autoAlpha: 0 }, { autoAlpha: 1, duration: 0.06 }, s);
    tl.to(box, { scale: 0.90, rotate: -8.4, y: 0, duration: 0.14, ease: 'power3.in' }, s + 0.04);
    tl.to(box, { scale: 1.05, rotate: -7.3, y: -4, duration: 0.10, ease: 'power1.out' }, s + 0.18);
    tl.to(box, { scale: 1.0, rotate: -8, y: 0, duration: 0.08, ease: 'sine.out' }, s + 0.28);
    if (wav) tl.fromTo(wav, { strokeDashoffset: 1 }, { strokeDashoffset: 0, duration: 0.34, ease: 'power2.out' }, s + 0.26);
    if (d > 1.5) tl.to(box, { rotate: -6.6, duration: 0.5, yoyo: true, repeat: 1, ease: 'sine.inOut' }, s + 1.05);
    tl.to(box, { scale: 1.06, y: -14, autoAlpha: 0, duration: 0.24, ease: 'power2.in' }, exitAt);
    tl.to(el, { autoAlpha: 0, duration: 0.14 }, exitAt + 0.14);
  } else if (v === 'doc'){
    const wrap = el.querySelector('.dm-wrap'), page = el.querySelector('.dm-page'), rule = el.querySelector('.dm-rule'),
          ringPath = el.querySelector('.dm-ring path'), hl = el.querySelector('.dm-hl'), block = el.querySelector('.dm-block');
    tl.set(el, { autoAlpha: 0 }, 0);
    tl.set(block, { scale: 1.55, rotate: -5 }, 0);
    tl.to(el, { autoAlpha: 1, duration: 0.06 }, s);
    tl.fromTo(page, { autoAlpha: 0, y: -150, rotate: 4.5 }, { autoAlpha: 1, y: 0, rotate: -2.2, duration: 0.30, ease: 'power4.out' }, s);
    tl.fromTo(rule, { scaleX: 0 }, { scaleX: 1, duration: 0.22, ease: 'power2.out' }, s + 0.16);
    if (ringPath) tl.fromTo(ringPath, { strokeDashoffset: 1 }, { strokeDashoffset: 0, duration: 0.34, ease: 'power2.inOut' }, s + 0.34);
    if (hl){ tl.set(hl, { scaleX: 0, rotation: -0.8 }, 0); tl.to(hl, { scaleX: 1, duration: 0.26, ease: 'power2.inOut' }, s + 0.52); }
    tl.to(block, { autoAlpha: 1, duration: 0.05 }, s + 0.82);
    tl.to(block, { scale: 1.14, rotate: -2.6, duration: 0.10, ease: 'power3.in' }, s + 0.82);
    tl.to(block, { scale: 0.97, rotate: -1.6, duration: 0.08, ease: 'power1.out' }, s + 0.92);
    tl.to(block, { scale: 1, rotate: -1.6, duration: 0.07, ease: 'sine.out' }, s + 1.00);
    tl.fromTo(wrap, { x: 0 }, { x: 3, duration: 0.05, yoyo: true, repeat: 3, ease: 'sine.inOut' }, s + 0.83);
    tl.to(wrap, { autoAlpha: 0, y: -16, duration: 0.22, ease: 'power2.in' }, exitAt);
    tl.to(el, { autoAlpha: 0, duration: 0.10 }, exitAt + 0.16);
  } else if (v === 'keys'){
    const paper = el.querySelector('.kc-paper'), box = el.querySelector('.kc-box'),
          kbs = el.querySelectorAll('.kb'), bulb = el.querySelector('.kc-bulb');
    tl.set(el, { autoAlpha: 0 }, 0);
    tl.to(el, { autoAlpha: 1, duration: 0.08 }, s);
    tl.fromTo(paper, { autoAlpha: 0, y: 26, scale: 0.97 }, { autoAlpha: 1, y: 0, scale: 1, duration: 0.30, ease: 'power2.out' }, s);
    kbs.forEach((b, i) => {
      tl.set(b, { scaleX: 0, rotation: -1 }, 0);
      tl.to(b, { scaleX: 1, duration: 0.26, ease: 'power2.inOut' }, s + 0.34 + i * 0.30);
    });
    if (box){
      const boxAt = s + 0.46 + kbs.length * 0.30;
      tl.fromTo(box, { autoAlpha: 0, y: 56, rotate: 2 }, { autoAlpha: 1, y: 0, rotate: 0, duration: 0.34, ease: 'power3.out' }, boxAt);
      if (bulb){
        tl.fromTo(bulb, { scale: 0.2 }, { scale: 1, duration: 0.30, ease: 'back.out(2.4)' }, boxAt + 0.14);
        if (d > 2.8 && boxAt + 0.62 < exitAt) tl.to(bulb, { rotate: 12, duration: 0.16, yoyo: true, repeat: 3, ease: 'sine.inOut' }, boxAt + 0.62);
      }
      tl.to(box, { autoAlpha: 0, y: -14, duration: 0.20, ease: 'power2.in' }, exitAt);
    }
    tl.to(paper, { autoAlpha: 0, y: -16, duration: 0.22, ease: 'power2.in' }, exitAt);
    tl.to(el, { autoAlpha: 0, duration: 0.10 }, exitAt + 0.16);
  } else if (v === 'strip'){
    const rows = Array.from(el.querySelectorAll('.st-row')), seal = el.querySelector('.st-seal');
    tl.set(el, { autoAlpha: 0 }, 0);
    tl.to(el, { autoAlpha: 1, duration: 0.06 }, s);
    rows.forEach((row, i) => {
      tl.set(row, { clipPath: 'inset(0px 100% 0px 0px)' }, 0);
      tl.to(row, { autoAlpha: 1, duration: 0.05 }, s + i * 0.34);
      tl.fromTo(row, { clipPath: 'inset(0px 100% 0px 0px)' },
                     { clipPath: 'inset(0px 0% 0px 0px)', duration: 0.36, ease: 'power3.out' }, s + i * 0.34);
    });
    const sealAt = s + (rows.length - 1) * 0.34 + 0.46;
    if (seal && rows.length){
      const last = rows[rows.length - 1];
      const rw = last.offsetWidth || 420, rt = 190 + (rows.length - 1) * 130;
      seal.style.left = Math.round(360 + rw / 2 - 58) + 'px';
      seal.style.top = Math.round(rt + 104 - 34) + 'px';
      tl.to(seal, { autoAlpha: 1, duration: 0.05 }, sealAt);
      tl.fromTo(seal, { scale: 1.7, rotate: -18 }, { scale: 0.94, rotate: -6, duration: 0.16, ease: 'power3.in' }, sealAt);
      tl.to(seal, { scale: 1, rotate: -6, duration: 0.12, ease: 'back.out(2.6)' }, sealAt + 0.16);
      tl.to(seal, { autoAlpha: 0, scale: 0.9, duration: 0.18, ease: 'power2.in' }, exitAt);
    }
    tl.to(rows, { autoAlpha: 0, y: -18, duration: 0.22, ease: 'power2.in', stagger: 0.05 }, exitAt);
    tl.to(el, { autoAlpha: 0, duration: 0.12 }, exitAt + 0.16);
  } else if (v === 'stamp'){
    const seal = el.querySelector('.stamp-seal'), ring = el.querySelector('.stamp-ring'),
          note = el.querySelector('.stamp-note');
    tl.fromTo(el, { autoAlpha: 0 }, { autoAlpha: 1, duration: 0.1 }, s);
    tl.fromTo(seal, { autoAlpha: 0, scale: 2.3, rotate: -22 },
              { autoAlpha: 1, scale: 1, rotate: -5, duration: 0.36, ease: 'power4.out' }, s + 0.04);
    tl.fromTo(ring, { scale: 0.55, autoAlpha: 0.9 }, { scale: 1.35, autoAlpha: 0, duration: 0.55, ease: 'power2.out' }, s + 0.38);
    tl.to(seal, { scale: 1.045, duration: 0.11, yoyo: true, repeat: 1, ease: 'sine.inOut' }, s + 0.42);
    tl.fromTo(note, { autoAlpha: 0, y: 14 }, { autoAlpha: 1, y: 0, duration: 0.3, ease: 'power2.out' }, s + 0.44);
    if (d > 1.6) tl.to(seal, { rotate: -3, duration: 0.3, yoyo: true, repeat: 1, ease: 'sine.inOut' }, s + 1.0);
    tl.to([seal, note], { autoAlpha: 0, y: -12, duration: 0.24, ease: 'power2.in' }, exitAt);
    tl.to(seal, { scale: 1.08, duration: 0.24, ease: 'power2.in' }, exitAt);
    tl.to(el, { autoAlpha: 0, duration: 0.14 }, exitAt + 0.14);
  } else {
    const bar = el.querySelector('.toast-bar > i');
    tl.fromTo(el, { autoAlpha: 0, x: 70 }, { autoAlpha: 1, x: 0, duration: 0.34, ease: 'power3.out' }, s);
    if (bar) tl.fromTo(bar, { width: '0%' }, { width: '100%', duration: Math.max(0.4, d - 0.5), ease: 'none' }, s + 0.15);
    tl.to(el, { autoAlpha: 0, x: 50, duration: 0.22, ease: 'power2.in' }, exitAt);
  }
}

function tkRt(cfg, i, s, base, step){
  const it = (cfg.items || [])[i] || {};
  return (typeof it.reveal === 'number') ? Math.max(base, it.reveal) : (base + i * step);
}
function animateDeck(el, cfg, items, s){
  const chips = Array.from(el.querySelectorAll('.dk-chip'));
  items.forEach((it, i) => {
    const chars = it.querySelectorAll('.tk-label .k-char'), ghost = it.querySelector('.tk-ghost'),
          bar = it.querySelector('.tk-bar > i'), sheen = it.querySelector('.dk-sheen'),
          fI = it.querySelector('.f-idle'), fL = it.querySelector('.f-live'),
          sI = it.querySelector('.s-idle'), sL = it.querySelector('.s-live');
    const rt = tkRt(cfg, i, s, s + 1.15 + i * 0.9, 0.9);
    tl.set(it, { autoAlpha: 0, y: 34 + i * 20, scaleX: 1 - i * 0.045, scaleY: 1 - i * 0.045,
                 rotate: i === 0 ? 0 : (i % 2 ? 2.2 : -2.2), rotateY: 0, rotateX: 0, zIndex: 30 - i,
                 transformPerspective: 1200, transformOrigin: '50% 50%' }, 0);
    tl.set(chars, { autoAlpha: 0, yPercent: 64 }, 0);
    if (ghost) tl.set(ghost, { autoAlpha: 0.9, scale: 1 }, 0);
    if (bar) tl.set(bar, { scaleX: 0 }, 0);
    if (sheen) tl.set(sheen, { autoAlpha: 0, x: -180 }, 0);
    if (fL) tl.set(fL, { autoAlpha: 0 }, 0);
    if (sL) tl.set(sL, { autoAlpha: 0 }, 0);
    if (chips[i]) tl.set(chips[i].querySelector('.dk-chip-l'), { autoAlpha: 0 }, 0);
    tl.to(it, { autoAlpha: Math.max(0.5, 1 - i * 0.16), y: -i * 16, duration: 0.4, ease: 'power2.out' }, s + 0.10 + i * 0.07);
    if (chips[i]) tl.to(chips[i], { autoAlpha: 1, duration: 0.3, ease: 'power2.out' }, s + 0.22 + i * 0.06);
    tl.set(it, { zIndex: 40 + i }, rt);
    tl.fromTo(it, { rotateY: 74, rotateX: -6, y: -i * 16 + 24, scaleX: 0.94, scaleY: 0.94, autoAlpha: 0.55 },
              { rotateY: 0, rotateX: 0, y: 0, rotate: 0, scaleX: 1, scaleY: 1, autoAlpha: 1, duration: 0.58, ease: 'back.out(1.25)' }, rt - 0.02);
    if (ghost) tl.to(ghost, { autoAlpha: 0, scale: 0.5, duration: 0.16, ease: 'power2.in' }, rt);
    tl.fromTo(chars, { autoAlpha: 0, yPercent: 64 }, { autoAlpha: 1, yPercent: 0, duration: 0.36, ease: 'back.out(1.7)', stagger: 0.035 }, rt + 0.16);
    if (sheen) tl.fromTo(sheen, { x: -180, autoAlpha: 0.9 }, { x: 720, autoAlpha: 0, duration: 0.62, ease: 'power1.inOut' }, rt + 0.05);
    if (bar) tl.to(bar, { scaleX: 1, duration: 0.55, ease: 'power2.out' }, rt + 0.10);
    for (let j = 0; j < i; j++){
      const dd = i - j;
      tl.to(items[j], { y: -dd * 16, scaleX: 1 - dd * 0.035, scaleY: 1 - dd * 0.035,
                        rotate: (j % 2 ? 1.4 : -1.4) * Math.min(dd, 2), rotateY: 0, rotateX: 0,
                        autoAlpha: Math.max(0.32, 0.68 - dd * 0.14), duration: 0.42, ease: 'power2.inOut' }, rt);
      tl.set(items[j], { zIndex: 28 - dd }, rt);
    }
    if (chips[i]){
      tl.to(chips[i], { backgroundColor: 'rgba(255,179,71,0.20)', borderColor: 'rgba(255,179,71,0.9)', color: '#ffe2bd', duration: 0.25 }, rt);
      tl.set(chips[i].querySelector('.dk-chip-g'), { autoAlpha: 0 }, rt + 0.02);
      tl.to(chips[i].querySelector('.dk-chip-l'), { autoAlpha: 1, duration: 0.2 }, rt + 0.04);
    }
    if (fL){ tl.to(fI, { autoAlpha: 0, duration: 0.14 }, rt); tl.to(fL, { autoAlpha: 1, duration: 0.14 }, rt); }
    if (sL){ tl.to(sI, { autoAlpha: 0, duration: 0.14 }, rt); tl.to(sL, { autoAlpha: 1, duration: 0.14 }, rt); }
  });
}
function animateOrbit(el, cfg, items, s, d){
  const hub = el.querySelector('.orb-hub'), links = Array.from(el.querySelectorAll('.orb-link'));
  if (hub){
    tl.set(hub, { autoAlpha: 0, scale: 0.35 }, 0);
    tl.to(hub, { autoAlpha: 1, scale: 1, duration: 0.46, ease: 'back.out(1.8)' }, s + 0.42);
  }
  Array.from(el.querySelectorAll('.orb-ring')).forEach((r, k) => {
    tl.fromTo(r, { rotate: k ? 24 : -24 }, { rotate: k ? -180 : 180, duration: d, ease: 'none' }, s);
    tl.fromTo(r, { scale: 0.6, autoAlpha: 0 }, { scale: 1, autoAlpha: 1, duration: 0.7, ease: 'power2.out' }, s + 0.2 + k * 0.08);
  });
  items.forEach((it, i) => {
    const dx = parseFloat(it.style.left) - 314, dy = parseFloat(it.style.top) - 300;
    const label = it.querySelector('.tk-label'), ghost = it.querySelector('.tk-ghost'),
          bar = it.querySelector('.tk-bar > i'), link = links[i] || null;
    const rt = tkRt(cfg, i, s, s + 1.5 + i * 0.9, 0.9);
    tl.set(it, { autoAlpha: 0, x: -dx, y: -dy, scale: 0.25 }, 0);
    if (label) tl.set(label, { autoAlpha: 0 }, 0);
    if (bar) tl.set(bar, { scaleX: 0 }, 0);
    if (link) tl.set(link, { scaleX: 0, autoAlpha: 0 }, 0);
    tl.to(it, { autoAlpha: 0.86, x: 0, y: 0, scale: 1, duration: 0.54, ease: 'back.out(1.5)' }, s + 0.52 + i * 0.09);
    if (link) tl.to(link, { scaleX: 1, autoAlpha: 0.42, duration: 0.42, ease: 'power2.out' }, s + 0.62 + i * 0.09);
    if (ghost){
      const gs = s + 0.84 + i * 0.09, span = Math.max(0, rt - gs), reps = Math.max(0, Math.floor(span / 0.7));
      tl.set(ghost, { autoAlpha: 0.55 }, 0);
      if (span > 0.2) tl.fromTo(ghost, { autoAlpha: 0.4 }, { autoAlpha: 0.95, duration: 0.7, yoyo: true, repeat: reps, ease: 'sine.inOut' }, gs);
      tl.to(ghost, { autoAlpha: 0, duration: 0.14 }, rt);
    }
    tl.to(it, { autoAlpha: 1, scale: 1.08, borderColor: 'rgba(255,179,71,0.95)', backgroundColor: 'rgba(30,44,74,0.95)', duration: 0.24, ease: 'power2.out' }, rt);
    tl.to(it, { scale: 1, duration: 0.2, ease: 'sine.inOut' }, rt + 0.26);
    if (link) tl.to(link, { autoAlpha: 1, duration: 0.2 }, rt);
    if (label) tl.fromTo(label, { autoAlpha: 0, y: 10, scale: 0.86 }, { autoAlpha: 1, y: 0, scale: 1, duration: 0.32, ease: 'back.out(1.9)' }, rt + 0.05);
    if (bar) tl.to(bar, { scaleX: 1, duration: 0.42, ease: 'power2.out' }, rt + 0.06);
    if (i > 0){
      tl.to(items[i - 1], { borderColor: 'rgba(110,193,255,0.30)', backgroundColor: 'rgba(8,15,28,0.72)', scale: 0.94, autoAlpha: 0.72, duration: 0.3 }, rt);
      if (links[i - 1]) tl.to(links[i - 1], { autoAlpha: 0.32, duration: 0.3 }, rt);
    }
  });
}
function animateTerminal(el, cfg, items, s, d){
  const win = el.querySelector('.term-win');
  if (win){
    tl.set(win, { autoAlpha: 0, y: 28 }, 0);
    tl.to(win, { autoAlpha: 1, y: 0, duration: 0.42, ease: 'power2.out' }, s + 0.34);
  }
  Array.from(el.querySelectorAll('.term-cur')).forEach((c, k) => {
    const reps = Math.max(1, Math.floor(d / 0.84));
    tl.fromTo(c, { autoAlpha: 1 }, { autoAlpha: 0.12, duration: 0.42, yoyo: true, repeat: reps, ease: 'none' }, s + 0.36 + k * 0.2);
  });
  items.forEach((it, i) => {
    const label = it.querySelector('.tk-label'), chars = label ? label.querySelectorAll('.k-char') : [];
    const ghost = it.querySelector('.tk-ghost'), hi = it.querySelector('.term-hi'), ok = it.querySelector('.term-ok');
    const rt = tkRt(cfg, i, s, s + 1.3 + i * 0.9, 0.9);
    tl.set(it, { autoAlpha: 0, x: -22 }, 0);
    tl.set(chars, { autoAlpha: 0 }, 0);
    if (ghost) tl.set(ghost, { autoAlpha: 0.85 }, 0);
    if (hi) tl.set(hi, { scaleX: 0 }, 0);
    if (ok) tl.set(ok, { autoAlpha: 0, scale: 0.3 }, 0);
    tl.to(it, { autoAlpha: 1, x: 0, duration: 0.28, ease: 'power2.out' }, s + 0.52 + i * 0.08);
    if (ghost){
      const gs = s + 0.78 + i * 0.08, span = Math.max(0, rt - gs), reps = Math.max(0, Math.floor(span / 0.5));
      if (span > 0.2) tl.fromTo(ghost, { autoAlpha: 0.2 }, { autoAlpha: 0.9, duration: 0.5, yoyo: true, repeat: reps, ease: 'none' }, gs);
      tl.to(ghost, { autoAlpha: 0, duration: 0.1 }, rt);
    }
    const cstep = Math.min(0.045, 0.62 / Math.max(1, chars.length));
    if (chars.length) tl.to(chars, { autoAlpha: 1, duration: 0.02, stagger: cstep, ease: 'none' }, rt + 0.04);
    if (hi) tl.to(hi, { scaleX: 1, duration: 0.38, ease: 'power2.out' }, rt + 0.04);
    tl.to(it, { backgroundColor: 'rgba(22,38,64,0.88)', borderLeftColor: 'rgba(255,179,71,0.95)', duration: 0.22 }, rt + 0.02);
    if (ok) tl.to(ok, { autoAlpha: 1, scale: 1, duration: 0.3, ease: 'back.out(2)' }, rt + 0.3);
    if (i > 0) tl.to(items[i - 1], { backgroundColor: 'rgba(8,15,26,0.62)', borderLeftColor: 'rgba(110,193,255,0.35)', duration: 0.3 }, rt);
  });
}
function animatePoster(el, cfg, items, s){
  items.forEach((it, i) => {
    const fill = it.querySelector('.ps-fill'), outline = it.querySelector('.ps-outline'), ghost = it.querySelector('.tk-ghost'),
          ul = it.querySelector('.ps-underline'), sheen = it.querySelector('.ps-sheen'), idx = it.querySelector('.ps-idx');
    const rt = tkRt(cfg, i, s, s + 1.2 + i * 0.9, 0.9);
    tl.set(it, { autoAlpha: 0, x: (i % 2 ? 52 : -52) }, 0);
    if (fill) tl.set(fill, { autoAlpha: 1, clipPath: 'inset(0 100% 0 0)' }, 0);
    if (outline) tl.set(outline, { autoAlpha: 1 }, 0);
    if (ghost) tl.set(ghost, { autoAlpha: 0.9 }, 0);
    if (ul) tl.set(ul, { scaleX: 0 }, 0);
    if (sheen) tl.set(sheen, { autoAlpha: 0, x: -200 }, 0);
    if (idx) tl.set(idx, { autoAlpha: 0.7, scale: 1 }, 0);
    tl.to(it, { autoAlpha: 0.55, x: 0, duration: 0.42, ease: 'power2.out' }, s + 0.44 + i * 0.09);
    if (ghost){
      const gs = s + 0.72 + i * 0.05, span = Math.max(0, rt - gs), reps = Math.max(0, Math.floor(span / 0.7));
      if (span > 0.2) tl.fromTo(ghost, { autoAlpha: 0.35 }, { autoAlpha: 0.95, duration: 0.7, yoyo: true, repeat: reps, ease: 'sine.inOut' }, gs);
      tl.to(ghost, { autoAlpha: 0, duration: 0.14 }, rt);
    }
    tl.to(it, { autoAlpha: 1, duration: 0.24, ease: 'power2.out' }, rt);
    if (fill) tl.to(fill, { clipPath: 'inset(0 0% 0 0)', duration: 0.46, ease: 'power3.out' }, rt + 0.02);
    if (outline) tl.to(outline, { autoAlpha: 0, duration: 0.3 }, rt + 0.18);
    if (ul) tl.to(ul, { scaleX: 1, duration: 0.46, ease: 'power2.out' }, rt + 0.12);
    if (idx) tl.fromTo(idx, { scale: 1.7, autoAlpha: 0.2 }, { scale: 1, autoAlpha: 1, duration: 0.32, ease: 'back.out(2)' }, rt + 0.02);
    if (sheen) tl.fromTo(sheen, { x: -200, autoAlpha: 0.85 }, { x: 760, autoAlpha: 0, duration: 0.62, ease: 'power1.inOut' }, rt + 0.06);
    if (i > 0) tl.to(items[i - 1], { autoAlpha: (POSTER ? 0.55 : 0.32), duration: 0.3 }, rt);
  });
}
function animateRing(el, cfg, items, s, d){
  // 3.8.1 文字环绕：圆环整体缓慢摆动（-16°→+16°），中心徽章弹出+呼吸，词卡在各自 reveal 时刻弹入
  const orbit = el.querySelector('.rg-orbit'), hub = el.querySelector('.rg-hub');
  const rings = el.querySelectorAll('.rg-ring');
  if (orbit) tl.fromTo(orbit, { rotate: -16 }, { rotate: 16, duration: Math.max(1.2, d - 0.5), ease: 'sine.inOut' }, s + 0.3);
  rings.forEach((rg, i) => {
    tl.fromTo(rg, { scale: 0.86, autoAlpha: 0 }, { scale: 1, autoAlpha: 1, duration: 0.6, ease: 'power2.out' }, s + 0.42 + i * 0.1);
    if (d > 2.4) tl.to(rg, { scale: 1.05, duration: 1.2, yoyo: true, repeat: Math.max(1, Math.floor((d - 1.2) / 1.2)) - 1, ease: 'sine.inOut' }, s + 0.9);
  });
  if (hub){
    tl.fromTo(hub, { autoAlpha: 0, scale: 0.4 }, { autoAlpha: 1, scale: 1, duration: 0.52, ease: 'back.out(2.1)' }, s + 0.46);
    if (d > 2.2) tl.to(hub, { scale: 1.06, duration: 0.9, yoyo: true, repeat: Math.max(1, Math.floor((d - 1.4) / 1.8)) - 1, ease: 'sine.inOut' }, s + 1.2);
  }
  items.forEach((it, i) => {
    const ic = (cfg.items || [])[i] || {};
    const rt = (typeof ic.reveal === 'number') ? Math.max(s + 0.5, ic.reveal) : s + 0.9 + i * 0.32;
    tl.fromTo(it, { autoAlpha: 0, scale: 0.45, y: 18 }, { autoAlpha: 1, scale: 1, y: 0, duration: 0.42, ease: 'back.out(2.0)' }, rt);
    tl.to(it, { boxShadow: '0 0 0 3px rgba(255,179,71,0.55), 0 14px 30px rgba(0,0,0,0.5)', duration: 0.18, yoyo: true, repeat: 1, ease: 'sine.inOut' }, rt + 0.16);
  });
}
function animateFloat(el, cfg, items, s, d){
  // 3.8.1 词卡漂浮：各卡带固定倾角弹出，之后整段缓慢漂移（确定性：位移是 t 的线性函数）
  const FL = [{x:46,y:236,r:-4},{x:286,y:372,r:3},{x:86,y:512,r:-2.5},{x:300,y:650,r:3.5},{x:130,y:786,r:-3}];
  items.forEach((it, i) => {
    const ic = (cfg.items || [])[i] || {};
    const f = Object.assign({}, FL[i % FL.length], {x: ic.x, y: ic.y, r: ic.rot});
    const rt = (typeof ic.reveal === 'number') ? Math.max(s + 0.5, ic.reveal) : s + 0.85 + i * 0.3;
    tl.set(it, { rotate: f.r }, 0);
    tl.fromTo(it, { autoAlpha: 0, y: 54, scale: 0.78, rotate: f.r - 7 }, { autoAlpha: 1, y: 0, scale: 1, rotate: f.r, duration: 0.44, ease: 'back.out(1.8)' }, rt);
    const dx = (i % 2 === 0) ? 12 : -12, dy = (i % 3 === 0) ? -8 : 8;
    tl.to(it, { x: dx, y: dy, duration: Math.max(0.8, d - (rt - s) - 0.2), ease: 'sine.inOut' }, rt + 0.44);
  });
}
function animateTakeover(n, el, idx){
  const cfg = DATA.takeover.nodes[n.node_id];
  const s = n.start, e = n.end, d = e - s;
  const layout = cfg.layout || 'rows';
  const shrinkDur = 0.58, outDur = 0.52;
  const exitAt = e - outDur - 0.06;
  const items = Array.from(el.querySelectorAll('.tk-item'));
  const titleChars = el.querySelectorAll('.tk-title .k-char');
  const head = el.querySelector('.tk-head'), foot = el.querySelector('.tk-foot');
  const scan = el.querySelector('.tk-scan'), backnum = el.querySelector('.tk-backnum');
  const pip = document.getElementById('pipRing');
  const clipFull = PIP_ROUND ? 'inset(14px round 30px)' : 'circle(' + PIP.fullR + 'px at 360px 636px)';
  const clipPip = PIP_ROUND ? PIP.clip : 'circle(' + PIP.r + 'px at ' + PIP.cx + 'px ' + PIP.cy + 'px)';

  tl.set(el, { autoAlpha: 0 }, 0);
  tl.fromTo(el, { autoAlpha: 0 }, { autoAlpha: 1, duration: 0.24, ease: 'power1.out' }, s);
  if (!PIP_ROUND){
    tl.to(mediaEl, { scale: PIP.s, x: PIP.tx, y: PIP.ty, clipPath: clipPip, duration: shrinkDur, ease: 'power3.inOut' }, s);
    tl.fromTo(pip, { autoAlpha: 0, scale: 0.6 }, { autoAlpha: 1, scale: 1, duration: 0.36, ease: 'back.out(1.9)' }, s + shrinkDur - 0.12);
    tl.fromTo(pip.querySelector('.pip-dash'), { rotate: 0 }, { rotate: 200, duration: d * 0.55, ease: 'none' }, s);
    tl.to('#fxLayer', { autoAlpha: 0, duration: 0.3, ease: 'power1.out' }, s);
    tl.to('#hudWrap', { autoAlpha: 0, duration: 0.3 }, s);
  }

  if (scan){
    const reps = Math.max(1, Math.floor(d / 3.4));
    tl.fromTo(scan, { y: 0, autoAlpha: 0.9 }, { y: 1272, autoAlpha: 0.9, duration: 3.4, ease: 'none', repeat: reps - 1 }, s + 0.2);
  }
  const gA = el.querySelector('.tk-gA'), gB = el.querySelector('.tk-gB');
  if (gA) tl.fromTo(gA, { x: -30, y: -10 }, { x: 34, y: 22, duration: d * 0.5, yoyo: true, repeat: 1, ease: 'sine.inOut' }, s);
  if (gB) tl.fromTo(gB, { x: 20, y: 16 }, { x: -26, y: -18, duration: d * 0.5, yoyo: true, repeat: 1, ease: 'sine.inOut' }, s);
  if (backnum) tl.fromTo(backnum, { autoAlpha: 0, x: 40 }, { autoAlpha: 1, x: 0, duration: 0.7, ease: 'power2.out' }, s + 0.2);

  tl.fromTo(head.children[0], { autoAlpha: 0, y: -12 }, { autoAlpha: 1, y: 0, duration: 0.3, ease: 'power2.out' }, s + shrinkDur * 0.55);
  tl.fromTo(head.children[2], { autoAlpha: 0, y: -8 }, { autoAlpha: 1, y: 0, duration: 0.3, ease: 'power2.out' }, s + shrinkDur * 0.75);
  if (titleChars.length){
    tl.fromTo(titleChars, { autoAlpha: 0, yPercent: 70, rotateX: -50 },
              { autoAlpha: 1, yPercent: 0, rotateX: 0, duration: 0.46, ease: 'back.out(1.7)', stagger: 0.055 }, s + shrinkDur * 0.65);
  }

  if (layout === 'deck') animateDeck(el, cfg, items, s);
  else if (layout === 'ring') animateRing(el, cfg, items, s, d);
  else if (layout === 'float') animateFloat(el, cfg, items, s, d);
  else if (layout === 'orbit') animateOrbit(el, cfg, items, s, d);
  else if (layout === 'terminal') animateTerminal(el, cfg, items, s, d);
  else if (layout === 'poster') animatePoster(el, cfg, items, s);
  else {
    const reveal0 = s + 0.4 + 0.25;
    const TKBG = CREAM ? 'rgba(255,255,255,0.58)' : (POSTER ? '#FFF9E8' : 'rgba(10,20,38,0.74)');
    const TKBG_ON = CREAM ? '#ffffff' : (POSTER ? '#FFE38A' : 'rgba(34,52,86,0.88)');
    const TKBD = CREAM ? 'rgba(0,0,0,0.05)' : (POSTER ? 'rgba(20,20,20,0.85)' : 'rgba(110,193,255,0.28)');
    const TKBD_ON = CREAM ? 'rgba(229,83,58,0.85)' : (POSTER ? '#E5342B' : 'rgba(255,179,71,0.95)');
    const TKBD_OFF = CREAM ? 'rgba(0,0,0,0.05)' : (POSTER ? 'rgba(20,20,20,0.28)' : 'rgba(110,193,255,0.30)');
    items.forEach((it, i) => {
      const label = it.querySelector('.tk-label'), ghost = it.querySelector('.tk-ghost'), bar = it.querySelector('.tk-bar > i');
      const itCfg = cfg.items[i] || {};
      const slotIn = s + 0.12 + i * 0.04;
      const rt = (typeof itCfg.reveal === 'number') ? Math.max(slotIn + 0.25, itCfg.reveal) : reveal0 + i * 0.16;
      tl.fromTo(it, { autoAlpha: 0, y: 22 }, { autoAlpha: 1, y: 0, duration: 0.28, ease: 'power2.out' }, slotIn);
      tl.set(label, { autoAlpha: 0 }, 0);
      if (ghost) tl.set(ghost, { autoAlpha: 1 }, 0);
      tl.set(bar, { scaleX: 0 }, 0);
      if (ghost){
        const gStart = slotIn + 0.25;
        const span = Math.max(0, rt - gStart);
        const reps = Math.max(0, Math.floor(span / 0.7));
        if (span > 0.2) tl.fromTo(ghost, { autoAlpha: 0.45 }, { autoAlpha: 0.95, duration: 0.7, yoyo: true, repeat: reps, ease: 'sine.inOut' }, gStart);
        tl.to(ghost, { autoAlpha: 0, duration: 0.14 }, rt);
      }
      tl.fromTo(label, { autoAlpha: 0, y: 26, scale: 0.88 }, { autoAlpha: 1, y: 0, scale: 1, duration: 0.34, ease: 'back.out(1.9)' }, rt + 0.04);
      tl.to(bar, { scaleX: 1, duration: 0.42, ease: 'power2.out' }, rt + 0.05);
      tl.fromTo(it, { borderColor: TKBD, backgroundColor: TKBG },
        { borderColor: TKBD_ON, backgroundColor: TKBG_ON, duration: 0.22, ease: 'power1.out' }, rt);
      tl.to(it, { scale: 1.02, duration: 0.14, yoyo: true, repeat: 1, ease: 'sine.inOut' }, rt + 0.05);
      if (i > 0){
        tl.to(items[i - 1], { borderColor: TKBD_OFF, backgroundColor: TKBG, duration: 0.3 }, rt);
      }
    });
  }
  const revealVals = (cfg.items || []).map(x => (typeof x.reveal === 'number' ? x.reveal : 0));
  const lastReveal = (layout === 'grid' || layout === 'rows')
    ? Math.max(s + 0.65 + items.length * 0.16, ...revealVals)
    : Math.max(s + 1.4, ...revealVals);
  if (foot) tl.fromTo(foot, { autoAlpha: 0, y: 16 }, { autoAlpha: 1, y: 0, duration: 0.34, ease: 'power2.out' }, Math.min(exitAt - 0.4, lastReveal + 0.55));

  tl.to([head, foot, backnum], { autoAlpha: 0, duration: 0.24, ease: 'power2.in' }, exitAt);
  tl.to(el.querySelectorAll('.tk-item'), { autoAlpha: 0, y: -14, duration: 0.24, ease: 'power2.in', stagger: 0.025 }, exitAt);
  tl.to(el.querySelectorAll('.dk-chips,.orb-hub,.orb-ring,.orb-link,.term-win,.rg-hub,.rg-ring,.rg-orbit'), { autoAlpha: 0, duration: 0.22, ease: 'power2.in' }, exitAt);
  if (!PIP_ROUND){
    tl.to(pip, { autoAlpha: 0, scale: 0.7, duration: 0.28, ease: 'power2.in' }, exitAt);
    tl.to(mediaEl, { scale: 1, x: 0, y: 0, clipPath: clipFull, duration: outDur, ease: 'power3.inOut' }, exitAt + 0.06);
    tl.to(el, { autoAlpha: 0, duration: 0.26, ease: 'power1.in' }, exitAt + 0.12);
    tl.to('#fxLayer', { autoAlpha: 1, duration: 0.4, ease: 'power1.out' }, exitAt + 0.1);
    tl.to('#hudWrap', { autoAlpha: 1, duration: 0.3 }, exitAt + 0.15);
  } else {
    tl.to(el, { autoAlpha: 0, duration: 0.26, ease: 'power1.in' }, exitAt + 0.12);
  }
}
const built = DATA.nodes.map(n => buildNode(n));
built.forEach(el => fitPanels(el));
DATA.nodes.forEach((n, i) => animateNode(n, built[i], i));

// Motion-visual FX layer (adapted from text-motion-video).
const g1 = document.getElementById('g1');
const g2 = document.getElementById('g2');
g1.style.cssText = 'width:540px;height:540px;left:-150px;top:-180px;opacity:0.42;background:radial-gradient(circle, rgba(47,125,244,0.42) 0%, rgba(47,125,244,0.16) 42%, transparent 72%)';
g2.style.cssText = 'width:520px;height:520px;right:-160px;bottom:-180px;opacity:0.36;background:radial-gradient(circle, rgba(255,138,43,0.36) 0%, rgba(255,138,43,0.12) 44%, transparent 72%)';
const breath = DURATION / 8;
tl.fromTo(g1, { x: 0, y: 0, scale: 1 },
          { x: 48, y: 26, scale: 1.10, duration: breath, ease: 'sine.inOut', repeat: 7, yoyo: true }, 0);
tl.fromTo(g2, { x: 0, y: 0, scale: 1 },
          { x: -44, y: -24, scale: 1.08, duration: breath, ease: 'sine.inOut', repeat: 7, yoyo: true }, 0);
tl.fromTo('.hud-sync i', { opacity: 0.25 }, { opacity: 1, duration: 0.7, yoyo: true, repeat: Math.floor(DURATION / 1.4), ease: 'sine.inOut' }, 0);

// Group-transition light sweeps across the top band (reuse one DOM node).
(DATA.group_beams || []).forEach(t0 => {
  const at = Math.max(0, t0 - 0.35);
  tl.fromTo('#fxBeam', { x: 0, autoAlpha: 0 },
            { x: 1680, autoAlpha: 0.95, duration: 1.05, ease: 'power1.inOut' }, at)
    .to('#fxBeam', { autoAlpha: 0, duration: 0.12 }, at + 1.05);
});

// Deterministic particle burst + expanding ring + halo pulse, reusing a small DOM pool.
const pHost = document.getElementById('fxParticles');
const halo = document.getElementById('fxHalo');
const ring = document.getElementById('fxRing');
const PCOUNT = 10, CX = 360, CY = 180;
// Tech grid + particle burst only on selected high-impact nodes (~1/3 of cut), never on all nodes.
const FX_NODES = new Set(DATA.fx);
const parts = [];
for (let i = 0; i < PCOUNT; i++){
  const p = document.createElement('div');
  p.className = 'fx-particle';
  p.style.left = CX + 'px';
  p.style.top = CY + 'px';
  p.style.background = i % 3 === 0 ? '#ff8a2b' : '#6ec1ff';
  pHost.appendChild(p);
  parts.push(p);
}
tl.set('#fxGrid', { autoAlpha: 0 }, 0);
DATA.nodes.forEach((n, ni) => {
  if (isTakeover(n) || !FX_NODES.has(n.node_id)) return;
  if (['doc', 'keys', 'strip'].indexOf(variantOf(n)) >= 0) return;   // paper recipes carry their own light, keep the tech grid off them
  const gIn = Math.max(0, n.start - 0.12), gOut = Math.min(DURATION - 0.3, n.end + 0.12);
  tl.to('#fxGrid', { autoAlpha: 0.5, duration: 0.32, ease: 'power1.out' }, gIn)
    .to('#fxGrid', { autoAlpha: 0.34, duration: Math.max(0.2, gOut - gIn - 0.62), ease: 'none' }, gIn + 0.32)
    .to('#fxGrid', { autoAlpha: 0, duration: 0.3, ease: 'power1.in' }, Math.max(gIn + 0.52, gOut - 0.3));
  const dur = Math.min(1.1, Math.max(0.5, (n.end - n.start) * 0.35));
  tl.fromTo(halo, { autoAlpha: 0, scale: 0.96 },
            { autoAlpha: 0.85, scale: 1.02, duration: 0.30, ease: 'power2.out' }, n.start)
    .to(halo, { autoAlpha: 0, duration: 0.75, ease: 'power2.in' }, n.start + 0.42);
  tl.fromTo(ring, { scale: 0.45, autoAlpha: 0.75 },
            { scale: 2.4, autoAlpha: 0, duration: 0.95, ease: 'power2.out' }, n.start + 0.04);
  for (let i = 0; i < PCOUNT; i++){
    const ang = (i / PCOUNT) * Math.PI * 2 + (ni % 5) * 0.17;
    const r = 120 + ((i * 37 + ni * 23) % 130);
    const p = parts[i];
    const at = n.start + 0.06;
    tl.fromTo(p, { x: 0, y: 0, scale: 0.3, autoAlpha: 0 },
              { x: Math.cos(ang) * r, y: Math.sin(ang) * r * 0.62, scale: 1, autoAlpha: 0.92,
                duration: dur * 0.55, ease: 'power2.out' }, at)
      .to(p, { autoAlpha: 0, scale: 0.4, duration: dur * 0.45 }, at + dur * 0.55);
  }
});

// Camera layer: punch in only on verified screen-demo intervals (none in this talking-head cut).
gsap.set(mediaEl, { transformOrigin: '0px 0px', clipPath: PIP_ROUND ? 'inset(14px round 30px)' : 'circle(1000px at 360px 636px)' });
if (PIP_ROUND){
  // cream editorial: 0.30–1.02s the presenter card shrinks into the bottom-right rounded PIP and stays there,
  // so every card / section header / stamp lives on the paper background (reference teardown 2026-12-25).
  tl.to(mediaEl, { scale: PIP.s, x: PIP.tx, y: PIP.ty, clipPath: PIP.clip, duration: 0.72, ease: 'power3.inOut' }, 0.30);
  tl.to('#creamFrame', { autoAlpha: 0, duration: 0.3, ease: 'power1.out' }, 0.34);
  tl.fromTo('#pipRing', { autoAlpha: 0, scale: 0.7 }, { autoAlpha: 1, scale: 1, duration: 0.36, ease: 'back.out(1.9)' }, 0.50);
}
(DATA.camera_moves || []).forEach(m => {
  const oy = m.focus ? m.focus[1] : 920;
  const ox = m.focus ? m.focus[0] : 540;
  const ramp = 0.55;
  const dy = 960 - oy, dx = 540 - ox;
  tl.to(mediaEl, { scale: m.scale, x: dx, y: dy, duration: ramp, ease: 'power2.inOut' }, m.start);
  tl.to(mediaEl, { scale: 1, x: 0, y: 0, duration: ramp, ease: 'power2.inOut' },
       Math.max(m.start + ramp, m.end - ramp));
});

const CAP_MAX_H = 142;   // two lines at 42px + padding, stays inside the stage
function splitCaptionText(text){
  const maxChars = 15;
  if (text.length <= maxChars) return [text];
  let best = -1, bestScore = 999;
  const PUNC = '，。？！、；：,?!;';
  for (let i = 0; i < text.length - 1; i++){
    if (!PUNC.includes(text[i])) continue;
    const l = i + 1, r = text.length - l;
    if (l <= maxChars && r <= maxChars){
      const sc = Math.abs(l - r);
      if (sc < bestScore){ bestScore = sc; best = l; }
    }
  }
  if (best < 0){
    const PROTECT = ['毕昇云','图文广告','广告店','加工厂','设计师','短视频','门店','客户','设备','业务','团队','成本','效率','规模','方向','建议','问题','资源','行业','标识','展厅','会务','文化墙','目视化','报价','方案','营业额','利润','同行','2027','2026','矢量','位图','接口','费用','平台','SuperBuddy','Vectorize','Image','API','AI','GPT',
      // 3.7.1: 两类高频被硬拆的词（实测第 3 期：解决/像样/文字/80%到90% 被 mid-split 拆坏）
      '解决','像样','文字','排版','转曲','分层','图片','生成','创意','落地','乱码','效果图','识别','版的问题'];
    const NUM = /[0-9零一二三四五六七八九十百千万亿两点到至]/;
    const mid = Math.ceil(text.length / 2);
    const ok = k => {
      if (k <= 0 || k >= text.length) return false;
      if (/[0-9A-Za-z%]/.test(text[k - 1]) && /[0-9A-Za-z%]/.test(text[k])) return false;
      if (NUM.test(text[k - 1]) && NUM.test(text[k])) return false;      // never split a number
      if ('的地得了着吗呢吧啊么'.includes(text[k])) return false;          // don't start a line with a particle
      for (const w of PROTECT){
        let i = text.indexOf(w);
        while (i !== -1){ if (k > i && k < i + w.length) return false; i = text.indexOf(w, i + 1); }
      }
      return true;
    };
    for (let d = 0; d < text.length; d++){
      for (const k of [mid - d, mid + d]){
        if (ok(k)){ best = k; break; }
      }
      if (best > 0) break;
    }
    if (best < 0) best = mid;
  }
  return [text.slice(0, best), text.slice(best)];
}
const EMPH = (DATA.punch && DATA.punch.emphasis) || [];
function buildCapLine(text, capIdx){
  const d = document.createElement('div');
  d.className = 'cap-line';
  const emphs = EMPH.filter(e => e.cap === capIdx);
  const marks = [];
  emphs.forEach(e => {
    const i = text.indexOf(e.phrase);
    if (i >= 0) marks.push({ i: i, len: e.phrase.length, idx: e.idx });
  });
  marks.sort((a, b) => (a.i - b.i) || (b.len - a.len));
  let pos = 0;
  const HOT = (((DATA.punch && DATA.punch.hot_words) || []).slice()
    .filter(w => typeof w === 'string' && w.length).sort((a, b) => b.length - a.length));
  const addText = s => {
    if (!s) return;
    let rest = s;
    while (rest){
      let at = -1, word = '';
      for (const w of HOT){ const k = rest.indexOf(w); if (k >= 0 && (at < 0 || k < at)){ at = k; word = w; } }
      if (at < 0){ d.appendChild(document.createTextNode(rest)); return; }
      if (at > 0) d.appendChild(document.createTextNode(rest.slice(0, at)));
      const hs = document.createElement('span'); hs.className = 'cap-hot'; hs.textContent = word; d.appendChild(hs);
      rest = rest.slice(at + word.length);
    }
  };
  marks.forEach(mk => {
    if (mk.i < pos) return;            // overlapping phrase: keep the first one
    addText(text.slice(pos, mk.i));
    const sp = document.createElement('span');
    sp.className = 'cap-hl';
    sp.dataset.e = String(mk.idx);
    sp.textContent = text.slice(mk.i, mk.i + mk.len);
    d.appendChild(sp);
    pos = mk.i + mk.len;
  });
  addText(text.slice(pos));
  return d;
}
function fitCaption(text, capIdx){
  const lines = splitCaptionText(text);
  captionEl.innerHTML = '';
  // fixed line height so measuring with emphasis spans is identical to plain lines
  lines.forEach(line => captionEl.appendChild(buildCapLine(line, capIdx)));
  let size = 42;
  captionEl.style.fontSize = size + 'px';
  while (size > 24 && (captionEl.scrollHeight > CAP_MAX_H || captionEl.scrollWidth > captionEl.clientWidth + 1)){
    size -= 2;
    captionEl.style.fontSize = size + 'px';
  }
}
function updateCounters(t){
  // Deterministic counter value derived from timeline time (seek-event safe).
  for (const n of DATA.nodes){
    if (n.preview_target_number == null) continue;
    const el = document.getElementById('num-' + n.node_id);
    if (!el) continue;
    const s = n.start + 0.12;
    const dur = Math.min(0.9, (n.end - n.start) * 0.45);
    const p = Math.max(0, Math.min(1, (t - s) / dur));
    const eased = 1 - Math.pow(1 - p, 2);
    el.textContent = String(Math.round(n.preview_target_number * eased));
  }
}
function updateScramble(t){
  document.querySelectorAll('[data-scramble-text]').forEach(el => {
    const s = parseFloat(el.dataset.sStart || '0');
    const dur = parseFloat(el.dataset.sDur || '0.6');
    const seed = parseInt(el.dataset.sSeed || '1', 10);
    el.textContent = scrambleTextAt(el.dataset.scrambleText, t, s + 0.14, dur, seed);
  });
}
const BROLL_FADE = 0.20;
function updateBroll(t){
  // Deterministic per-t (seek-safe): visibility, fade in/out, Ken Burns scale & drift, header text.
  const items = (DATA.broll && DATA.broll.items) || [];
  let cur = -1;
  for (let i = 0; i < items.length; i++){ const b = items[i]; if (t >= b.start && t < b.end){ cur = i; break; } }
  if (cur < 0){
    brollEl.style.visibility = 'hidden';
    brollEl.style.opacity = '0';
    brollSheen.style.opacity = '0';
    stage.classList.remove('broll-on');
    return;
  }
  const b = items[cur];
  const isCard = b.mode === 'card';
  if (cur !== _brollIdx){
    _brollIdx = cur;
    brollEl.classList.toggle('mode-card', isCard);
    if (isCard){ brCardImg.src = b.img; brCardTitle.textContent = b.title || ''; brCardDesc.textContent = b.desc || ''; }
    else { brollImg.src = b.img; }
    brollSheen.style.opacity = '0';
    brCardSheen.style.opacity = '0';
    brNo.textContent = (isCard ? '自有素材 ' : 'B-ROLL ') + String(cur + 1).padStart(2, '0') + ' / ' + String(items.length).padStart(2, '0');
    brCat.textContent = b.cat || '';
    brCredit.textContent = b.credit ? (isCard ? b.credit : ('素材 © ' + b.credit)) : '';
  }
  const u = (t - b.start) / (b.end - b.start);
  const op = Math.min(1, Math.min((t - b.start) / BROLL_FADE, (b.end - t) / BROLL_FADE));
  brollEl.style.visibility = 'visible';
  brollEl.style.opacity = Math.max(0, op).toFixed(3);
  const sp = (t - b.start - 0.20) / 0.95;
  const sheenOn = sp > 0 && sp < 1;
  if (isCard){
    // 截图卡：整卡慢推 + 轻微上浮 + 光扫（不裁切画面，界面四边完整可见）
    const sc = 1.0 + 0.055 * u;
    const ty = -50 - 1.2 + 2.4 * u;
    brCard.style.transform = 'translate3d(0,' + ty.toFixed(2) + '%,0) scale(' + sc.toFixed(4) + ')';
    brCardSheen.style.opacity = sheenOn ? Math.sin(Math.PI * sp).toFixed(3) : '0';
    if (sheenOn) brCardSheen.style.transform = 'translateX(' + (-320 + sp * 1100).toFixed(1) + 'px) skewX(-14deg)';
  } else {
    const sc = 1.045 + 0.075 * u;
    const tx = -10 + 20 * u;
    brollImg.style.transform = 'translate3d(' + tx.toFixed(2) + 'px,0,0) scale(' + sc.toFixed(4) + ')';
    brollSheen.style.opacity = sheenOn ? Math.sin(Math.PI * sp).toFixed(3) : '0';
    if (sheenOn) brollSheen.style.transform = 'translateX(' + (-320 + sp * 1500).toFixed(1) + 'px) skewX(-14deg)';
  }
  stage.classList.add('broll-on');
}
/* ================= V8: PUNCH engine (big text / question splash) =================
   Every state is a pure function of t (no CSS animation, no onUpdate hooks) so the
   frame-injection renderer can seek to any frame and capture the exact same picture.
   Keyframe shapes ported from animate.css (MIT): rubberBand, jello, tada. */
function clamp01(x){ return x < 0 ? 0 : (x > 1 ? 1 : x); }
function easeOutCubic(p){ return 1 - Math.pow(1 - p, 3); }
function easeOutExpo(p){ return p >= 1 ? 1 : 1 - Math.pow(2, -10 * p); }
function easeOutBack(p, s){ s = (s == null) ? 1.70158 : s; const q = p - 1; return 1 + (s + 1) * q * q * q + s * q * q; }
function keyLerp(keys, p){
  if (p <= keys[0][0]) return keys[0].slice(1);
  for (let i = 1; i < keys.length; i++){
    if (p <= keys[i][0]){
      const a = keys[i - 1], b = keys[i], k = (p - a[0]) / ((b[0] - a[0]) || 1);
      return a.slice(1).map((v, j) => v + (b[j + 1] - v) * k);
    }
  }
  return keys[keys.length - 1].slice(1);
}
const RB_KEYS = [[0,1,1],[.3,1.25,.75],[.4,.75,1.25],[.5,1.15,.85],[.65,.95,1.05],[.75,1.05,.95],[1,1,1]];
const JELLO_KEYS = [[0,0],[.111,0],[.222,-12.5],[.333,6.25],[.444,-3.125],[.555,1.5625],[.666,-0.78125],[.777,0.390625],[.888,-0.1953125],[1,0]];
const TADA_KEYS = [[0,1,0],[.1,.9,-3],[.2,.9,-3],[.3,1.1,3],[.4,1.1,-3],[.5,1.1,3],[.6,1.1,-3],[.7,1.1,3],[.8,1.1,-3],[.9,1.1,3],[1,1,0]];

const PUNCH = (DATA.punch && DATA.punch.punch) || [];
const punchRoot = document.getElementById('punch');
const flashEl = document.getElementById('flash');
const hudCodeEl = document.getElementById('hudCode');
const fxScanEl = document.getElementById('fxScan');
const emphSvg = document.getElementById('emphSvg');
const punchEls = [];
function splitToSpans(host, text, cls){
  Array.from(text || '').forEach(ch => {
    const sp = document.createElement('span');
    sp.className = cls;
    sp.textContent = ch === ' ' ? '\u00A0' : ch;
    host.appendChild(sp);
  });
}
function buildPunch(){
  PUNCH.forEach((p, idx) => {
    const el = document.createElement('div');
    el.className = 'pn pn-' + p.type;
    el.dataset.idx = String(idx);
    el.style.display = 'none';
    if (p.type === 'bigtext'){
      const size = p.size || 150;
      el.innerHTML = '<div class="pn-wm">' + esc(p.watermark || '') + '</div>'
        + '<div class="pn-kicker"><i></i><span>' + esc(p.kicker || '') + '</span></div>'
        + '<div class="pn-stage"><div class="pn-ghost g-c"></div><div class="pn-ghost g-o"></div><div class="pn-word"></div></div>'
        + '<div class="pn-flash"></div>'
        + '<div class="pn-sub">' + esc(p.sub || '') + '</div>';
      const word = el.querySelector('.pn-word');
      word.style.fontSize = size + 'px';
      splitToSpans(word, p.text || '', 'pn-ch');
      el.querySelectorAll('.pn-ghost').forEach(g => { g.textContent = p.text || ''; g.style.fontSize = size + 'px'; });
    } else {
      el.innerHTML = '<div class="pn-q-ghost">？</div>'
        + '<div class="pn-kicker"><i></i><span>' + esc(p.kicker || '') + '</span></div>'
        + '<div class="pn-q-rings"><i></i><i></i><i></i></div>'
        + '<div class="pn-stage"><div class="pn-q-row"><div class="pn-q-text"></div><div class="pn-q-mark">？</div></div></div>'
        + '<div class="pn-sub">' + esc(p.sub || '') + '</div>';
      const tEl = el.querySelector('.pn-q-text');
      tEl.style.fontSize = (p.size || 100) + 'px';
      splitToSpans(tEl, p.text || '', 'pn-ch');
    }
    punchRoot.appendChild(el);
    punchEls.push(el);
  });
}
let _punchIdx = -2;
function updatePunch(t){
  let act = -1;
  for (let i = 0; i < PUNCH.length; i++){ const p = PUNCH[i]; if (t >= p.start && t < p.end){ act = i; break; } }
  if (act !== _punchIdx){
    punchEls.forEach((el, i) => {
      if (i !== act){ el.style.display = 'none'; el.style.opacity = '0'; el.style.visibility = 'hidden'; }
    });
    if (act >= 0){ const el = punchEls[act]; el.style.display = 'flex'; el.style.visibility = 'visible'; }
    _punchIdx = act;
    stage.classList.toggle('punch-on', act >= 0);
  }
  if (act < 0){ flashEl.style.opacity = '0'; return; }
  const p = PUNCH[act], el = punchEls[act];
  const d = p.end - p.start, u = Math.max(0, t - p.start);
  const outP = clamp01((u - (d - 0.22)) / 0.22);
  el.style.opacity = Math.min(clamp01(u / 0.05), 1 - clamp01((u - (d - 0.2)) / 0.2)).toFixed(3);
  el.style.transform = 'translate3d(0,' + (-26 * outP * outP).toFixed(2) + 'px,0) scale(' + (1 + 0.05 * outP).toFixed(4) + ')';
  const kk = el.querySelector('.pn-kicker'), sub = el.querySelector('.pn-sub');
  if (p.type === 'bigtext'){
    const word = el.querySelector('.pn-word'), chars = el.querySelectorAll('.pn-word .pn-ch');
    const g1 = el.querySelector('.g-c'), g2 = el.querySelector('.g-o'), fl = el.querySelector('.pn-flash'), wm = el.querySelector('.pn-wm');
    let sx = 1, sy = 1;
    if (u < 0.30){ const sc = 2.3 - 1.3 * easeOutExpo(clamp01(u / 0.30)); sx = sy = sc; }
    else { const r = keyLerp(RB_KEYS, clamp01((u - 0.30) / 0.55)); sx = r[0]; sy = r[1]; }
    const idle = u > 0.9 ? 1 + 0.012 * Math.sin((u - 0.9) * Math.PI * 2 * 1.3) : 1;
    word.style.transform = 'rotate(' + (-5 * (1 - easeOutCubic(clamp01(u / 0.30)))).toFixed(2) + 'deg) scale(' + (sx * idle).toFixed(4) + ',' + (sy * idle).toFixed(4) + ')';
    word.style.opacity = clamp01(u / 0.07).toFixed(3);
    chars.forEach((c, i) => {
      const q = clamp01((u - 0.05 - i * 0.026) / 0.24);
      const e = easeOutBack(q, 1.9);
      c.style.transform = 'translate3d(0,' + ((1 - e) * 40).toFixed(2) + 'px,0) scale(' + (0.55 + 0.45 * e).toFixed(3) + ')';
      c.style.opacity = clamp01(q * 1.8).toFixed(3);
    });
    const gl = (u < 0.16) ? 1 - u / 0.16 : ((u > 0.44 && u < 0.56) ? 1 - (u - 0.44) / 0.12 : 0);
    const dx = 12 * gl + 3 * gl * Math.sin(u * 90);
    g1.style.opacity = (0.72 * Math.max(0, gl)).toFixed(3);
    g2.style.opacity = (0.62 * Math.max(0, gl)).toFixed(3);
    g1.style.transform = 'translate3d(' + (-dx).toFixed(1) + 'px,0,0)';
    g2.style.transform = 'translate3d(' + dx.toFixed(1) + 'px,0,0)';
    const fp = clamp01(u / 0.26);
    fl.style.transform = 'scaleX(' + easeOutExpo(fp).toFixed(3) + ')';
    fl.style.opacity = (u < 0.26 ? 1 - fp * 0.5 : Math.max(0, 1 - (u - 0.26) / 0.2)).toFixed(3);
    wm.style.transform = 'translate3d(0,' + (6 * Math.sin(u * 1.1)).toFixed(2) + 'px,0)';
    const subP = clamp01((u - 0.38) / 0.22);
    sub.style.opacity = subP.toFixed(3);
    sub.style.transform = 'translate3d(0,' + ((1 - easeOutCubic(subP)) * 14).toFixed(1) + 'px,0)';
    const fx = u < 0.18 ? 1 - u / 0.18 : 0;
    flashEl.style.opacity = (0.5 * fx * fx).toFixed(3);
  } else {
    const chars = el.querySelectorAll('.pn-q-text .pn-ch');
    const mark = el.querySelector('.pn-q-mark'), rings = el.querySelectorAll('.pn-q-rings i');
    const qg = el.querySelector('.pn-q-ghost');
    const mp = clamp01((u - 0.08) / 0.26);
    const msc = easeOutBack(mp, 2.2);
    let sk = 0;
    if (u > 0.58 && u < 1.22) sk = keyLerp(JELLO_KEYS, clamp01((u - 0.58) / 0.62))[0];
    if (d > 2.5 && u > 2.0 && u < 2.64) sk = keyLerp(JELLO_KEYS, clamp01((u - 2.0) / 0.62))[0];
    const breathe = u > 0.55 ? 1 + 0.03 * Math.sin((u - 0.55) * Math.PI * 2 * 1.5) : 1;
    mark.style.transform = 'rotate(' + (-7 + 3 * Math.sin(u * 1.6)).toFixed(2) + 'deg) skewX(' + sk.toFixed(2) + 'deg) skewY(' + (sk * 0.5).toFixed(2) + 'deg) scale(' + (msc * breathe).toFixed(4) + ')';
    mark.style.opacity = clamp01(mp * 2.2).toFixed(3);
    chars.forEach((c, i) => {
      const q = clamp01((u - 0.02 - i * 0.03) / 0.22);
      const e = easeOutBack(q, 1.6);
      c.style.transform = 'translate3d(0,' + ((1 - e) * 30).toFixed(2) + 'px,0)';
      c.style.opacity = clamp01(q * 1.7).toFixed(3);
    });
    rings.forEach((rg, k) => {
      const ph = ((u * 1.1 + k / 3) % 1 + 1) % 1;
      rg.style.transform = 'scale(' + (0.5 + 1.35 * ph).toFixed(3) + ')';
      rg.style.opacity = ((1 - ph) * 0.55).toFixed(3);
    });
    qg.style.transform = 'rotate(' + (4 * Math.sin(u * 0.7)).toFixed(2) + 'deg)';
    kk.style.opacity = clamp01(u / 0.16).toFixed(3);
    const subP = clamp01((u - 0.34) / 0.22);
    sub.style.opacity = subP.toFixed(3);
    sub.style.transform = 'translate3d(0,' + ((1 - easeOutCubic(subP)) * 14).toFixed(1) + 'px,0)';
    const fx = u < 0.16 ? 1 - u / 0.16 : 0;
    flashEl.style.opacity = (0.34 * fx * fx).toFixed(3);
  }
}

/* ================= V8: emphasis annotation (rough-notation, MIT -> deterministic SVG) ================= */
function rng(seed){
  let a = seed >>> 0;
  return function(){
    a = (a + 0x6D2B79F5) | 0;
    let x = Math.imul(a ^ (a >>> 15), 1 | a);
    x = (x + Math.imul(x ^ (x >>> 7), 61 | x)) ^ x;
    return ((x ^ (x >>> 14)) >>> 0) / 4294967296;
  };
}
function sketchLine(x1, y1, x2, y2, seed, amp){
  const r = rng(seed), len = Math.hypot(x2 - x1, y2 - y1) || 1, a = (amp == null ? 1.6 : amp);
  const ax = x1 + (r() - 0.5) * a * 2, ay = y1 + (r() - 0.5) * a * 2;
  const bx = x2 + (r() - 0.5) * a * 2, by = y2 + (r() - 0.5) * a * 2;
  const nx = -(by - ay) / len, ny = (bx - ax) / len, bow = (r() - 0.5) * 2 * (0.8 + len * 0.012);
  const mx = (ax + bx) / 2 + nx * bow, my = (ay + by) / 2 + ny * bow;
  return 'M' + ax.toFixed(1) + ' ' + ay.toFixed(1) + ' Q' + mx.toFixed(1) + ' ' + my.toFixed(1) + ' ' + bx.toFixed(1) + ' ' + by.toFixed(1);
}
function sketchEllipse(cx, cy, rx, ry, seed, over){
  const r = rng(seed), pts = [], n = 46, total = Math.PI * 2 * (over || 1.10), start = -Math.PI * 0.62;
  for (let i = 0; i <= n; i++){
    const th = start + total * (i / n);
    const wob = 1 + (r() - 0.5) * 0.05 + 0.025 * Math.sin(th * 3 + (seed % 7));
    const grow = 1 + 0.05 * (i / n);
    pts.push([cx + Math.cos(th) * rx * grow * wob, cy + Math.sin(th) * ry * grow * wob]);
  }
  return pts.map((p, i) => (i ? 'L' : 'M') + p[0].toFixed(1) + ' ' + p[1].toFixed(1)).join(' ');
}
/* HyperFrames marker-highlight (Apache-2.0, Copyright HeyGen; github.com/heygen-com/hyperframes, registry/components/marker-highlight; see NOTICE-hyperframes.md)
   Hand-drawn marker strokes authored in a fixed viewBox and stretched into the word box with preserveAspectRatio="none"
   (the anisotropic stretch gives the ink its nib weight).  box = [left, top, width, height] as fractions of the word box. */
const MARKER_STYLES = {
  highlight: {viewBox: '0 0 100 40', d: 'M 3 24 C 22 20.5, 47 25.5, 68 22.5 C 79 21, 90 23, 97 21.5', sw: 26, op: 0.5, color: '#6EC1FF', box: [-0.03, 0.14, 1.06, 0.76]},
  circle: {viewBox: '0 0 100 40', d: 'M 22 7 C 58 1, 95 8, 97 20 C 99 31, 74 38, 44 37 C 16 36, 2 29, 3 19 C 4 10, 22 4, 52 4.5', sw: 3.2, op: 1, color: '#FFB347', box: [-0.13, -0.26, 1.26, 1.52]},
  underline: {viewBox: '0 0 100 12', d: 'M 2 7 C 20 4.5, 46 8.5, 66 6 C 80 4.5, 92 7.5, 98 5.5', sw: 6, op: 1, color: '#FFB347', box: [-0.02, 0.92, 1.05, 0.22]},
  scribble: {viewBox: '0 0 100 40', d: 'M 6 13 C 34 9.5, 66 11, 94 9 C 60 15, 26 16, 7 20 C 36 18, 68 21, 93 18 C 62 25, 28 27, 8 29', sw: 2.6, op: 0.45, color: '#FFB347', box: [-0.02, 0.12, 1.04, 0.76]},
};
let _emphNodes = {};
function buildEmph(capIdx){
  emphSvg.innerHTML = '';
  _emphNodes = {};
  const list = EMPH.filter(e => e.cap === capIdx);
  if (!list.length) return;
  const NS = 'http://www.w3.org/2000/svg';
  list.forEach(e => {
    const spans = document.querySelectorAll('#caption [data-e="' + e.idx + '"]');
    if (!spans.length) return;
    let x0 = 1e9, y0 = 1e9, x1 = -1, y1 = -1;
    // #caption is left:50% + translateX(-50%): offsetLeft is the untransformed 360, so subtract half its width
    const capX = captionEl.offsetLeft - captionEl.offsetWidth / 2;
    const capY = captionEl.offsetTop;
    spans.forEach(sp => {
      const sx = capX + sp.offsetLeft, sy = capY + sp.offsetTop;
      x0 = Math.min(x0, sx); y0 = Math.min(y0, sy);
      x1 = Math.max(x1, sx + sp.offsetWidth); y1 = Math.max(y1, sy + sp.offsetHeight);
    });
    const w = x1 - x0, h = y1 - y0, seed = 1000 + e.idx * 37;
    const g = document.createElementNS(NS, 'g');
    const paths = [];
    let calloutRef = null;
    const add = (d, sw, op, color) => {
      const pe = document.createElementNS(NS, 'path');
      pe.setAttribute('d', d);
      pe.setAttribute('pathLength', '1');
      pe.setAttribute('stroke', color || e.color || '#FFB347');
      pe.setAttribute('stroke-width', String(sw));
      pe.setAttribute('opacity', String(op == null ? 1 : op));
      pe.style.strokeDasharray = '1 1';
      pe.style.strokeDashoffset = '1';
      g.appendChild(pe);
      paths.push(pe);
    };
    if (MARKER_STYLES[e.style]){
      const MS = MARKER_STYLES[e.style];
      const nx = document.createElementNS(NS, 'svg');
      nx.setAttribute('x', (x0 + w * MS.box[0]).toFixed(1));
      nx.setAttribute('y', (y0 + h * MS.box[1]).toFixed(1));
      nx.setAttribute('width', Math.max(4, w * MS.box[2]).toFixed(1));
      nx.setAttribute('height', Math.max(4, h * MS.box[3]).toFixed(1));
      nx.setAttribute('viewBox', MS.viewBox);
      nx.setAttribute('preserveAspectRatio', 'none');
      nx.style.overflow = 'visible';
      const pe = document.createElementNS(NS, 'path');
      pe.setAttribute('d', MS.d);
      pe.setAttribute('stroke', e.color || MS.color);
      pe.setAttribute('stroke-width', String(MS.sw));
      pe.setAttribute('stroke-opacity', String(MS.op));
      nx.appendChild(pe);
      g.appendChild(nx);
      const L = pe.getTotalLength();
      pe.style.strokeDasharray = L + ' ' + L;
      pe.style.strokeDashoffset = String(L);
      pe.style.opacity = '0';
      pe.__L = L;
      paths.push(pe);
    } else if (e.style === 'callout'){
      // hand-drawn ellipse + elbow leader + arrow head + kai-style label (reference teardown 2026-12-25)
      const col = e.color || (CREAM ? '#E5533A' : (POSTER ? '#141414' : '#FFB347'));
      const MS = MARKER_STYLES.circle;
      const nx = document.createElementNS(NS, 'svg');
      nx.setAttribute('x', (x0 + w * -0.12).toFixed(1));
      nx.setAttribute('y', (y0 + h * -0.30).toFixed(1));
      nx.setAttribute('width', Math.max(4, w * 1.24).toFixed(1));
      nx.setAttribute('height', Math.max(4, h * 1.62).toFixed(1));
      nx.setAttribute('viewBox', MS.viewBox);
      nx.setAttribute('preserveAspectRatio', 'none');
      nx.style.overflow = 'visible';
      const pe = document.createElementNS(NS, 'path');
      pe.setAttribute('d', MS.d);
      pe.setAttribute('stroke', col);
      pe.setAttribute('stroke-width', String(e.sw || 5.2));
      pe.setAttribute('fill', 'none');
      pe.setAttribute('stroke-linecap', 'round');
      nx.appendChild(pe);
      g.appendChild(nx);
      const L = pe.getTotalLength();
      pe.style.strokeDasharray = L + ' ' + L;
      pe.style.strokeDashoffset = String(L);
      pe.style.opacity = '0';
      const label = String(e.label || '');
      const fs = Math.max(34, Math.min(58, Math.round(h * 1.28)));
      const tw = fs * Math.max(1, Array.from(label).length) + 8;
      let dir = e.dir || 'br';
      if ((dir === 'br' || dir === 'tr') && x1 + 46 + tw > 704) dir = dir[0] + 'l';
      if ((dir === 'bl' || dir === 'tl') && x0 - 46 - tw < 14) dir = dir[0] + 'r';
      const right = dir[1] === 'r', below = dir[0] === 'b';
      const ax = right ? x1 + 6 : x0 - 6, ay = below ? y1 + 2 : y0 - 2;
      const bx = right ? Math.min(704 - tw - 4, x1 + 26) : Math.max(8 + tw, x0 - 26);
      const by = below ? Math.min(1136, y1 + 56) : Math.max(56, y0 - 42);
      const mx = (ax + bx) / 2 + (right ? 10 : -10), my = (ay + by) / 2 + (below ? -6 : 8);
      const lead = document.createElementNS(NS, 'path');
      lead.setAttribute('d', 'M ' + ax.toFixed(1) + ' ' + ay.toFixed(1) + ' Q ' + mx.toFixed(1) + ' ' + my.toFixed(1) + ' ' + bx.toFixed(1) + ' ' + by.toFixed(1));
      lead.setAttribute('pathLength', '1'); lead.setAttribute('stroke', col); lead.setAttribute('stroke-width', '5');
      lead.setAttribute('fill', 'none'); lead.setAttribute('stroke-linecap', 'round');
      lead.style.strokeDasharray = '1 1'; lead.style.strokeDashoffset = '1';
      g.appendChild(lead);
      let dx = bx - mx, dy = by - my; const dl = Math.hypot(dx, dy) || 1; dx /= dl; dy /= dl;
      const hl = 15, sp = 0.55;
      const hx1 = bx - hl * (dx * Math.cos(sp) - dy * Math.sin(sp)), hy1 = by - hl * (dy * Math.cos(sp) + dx * Math.sin(sp));
      const hx2 = bx - hl * (dx * Math.cos(-sp) - dy * Math.sin(-sp)), hy2 = by - hl * (dy * Math.cos(-sp) + dx * Math.sin(-sp));
      const head2 = document.createElementNS(NS, 'path');
      head2.setAttribute('d', 'M ' + hx1.toFixed(1) + ' ' + hy1.toFixed(1) + ' L ' + bx.toFixed(1) + ' ' + by.toFixed(1) + ' L ' + hx2.toFixed(1) + ' ' + hy2.toFixed(1));
      head2.setAttribute('pathLength', '1'); head2.setAttribute('stroke', col); head2.setAttribute('stroke-width', '5');
      head2.setAttribute('fill', 'none'); head2.setAttribute('stroke-linecap', 'round'); head2.setAttribute('stroke-linejoin', 'round');
      head2.style.strokeDasharray = '1 1'; head2.style.strokeDashoffset = '1';
      g.appendChild(head2);
      const txt = document.createElementNS(NS, 'text');
      const tx = right ? bx + 8 : bx - 8;
      const ty = by + (below ? fs * 0.42 : -fs * 0.05);
      txt.setAttribute('x', tx.toFixed(1)); txt.setAttribute('y', ty.toFixed(1));
      txt.setAttribute('text-anchor', right ? 'start' : 'end');
      txt.setAttribute('font-family', '"KaiTi","STKaiti","Kaiti SC",serif');
      txt.setAttribute('font-weight', '700'); txt.setAttribute('font-size', String(fs));
      txt.setAttribute('letter-spacing', '2'); txt.setAttribute('fill', col);
      txt.setAttribute('paint-order', 'stroke'); txt.setAttribute('stroke', CREAM ? 'rgba(255,252,246,0.92)' : (POSTER ? 'rgba(255,217,79,0.95)' : 'rgba(5,10,18,0.85)'));
      txt.setAttribute('stroke-width', '6'); txt.setAttribute('stroke-linejoin', 'round');
      txt.setAttribute('opacity', '0');
      txt.textContent = label;
      g.appendChild(txt);
      calloutRef = { circle: pe, L: L, lead: lead, head: head2, txt: txt, tx: tx, ty: ty };
      paths.push(pe);
    } else if (e.style === 'underline'){
      add(sketchLine(x0 - 4, y1 + 5, x1 + 5, y1 + 6, seed, 1.4), 5, 1);
      add(sketchLine(x0 + 2, y1 + 9, x1 - 2, y1 + 10, seed + 11, 1.8), 3, 0.55);
    } else if (e.style === 'circle'){
      add(sketchEllipse((x0 + x1) / 2, (y0 + y1) / 2 - 3, w / 2 + 14, h / 2 + 4, seed, 1.12), 4.5, 0.95);
      add(sketchEllipse((x0 + x1) / 2, (y0 + y1) / 2 - 3, w / 2 + 18, h / 2 + 5, seed + 5, 1.05), 2.5, 0.5);
    } else if (e.style === 'highlight'){
      add(sketchLine(x0 - 3, y0 + h * 0.60, x1 + 6, y0 + h * 0.58, seed, 1.2), Math.max(18, h * 0.72), 0.36, e.color || '#6EC1FF');
    } else if (e.style === 'box'){
      add(sketchLine(x0 - 8, y0 + 3, x1 + 9, y0 + 4, seed, 1.6), 4, 1);
      add(sketchLine(x1 + 9, y0 + 2, x1 + 8, y1 - 1, seed + 3, 1.6), 4, 1);
      add(sketchLine(x1 + 10, y1 - 2, x0 - 9, y1, seed + 7, 1.6), 4, 1);
      add(sketchLine(x0 - 8, y1 + 1, x0 - 9, y0 + 1, seed + 9, 1.6), 4, 1);
    }
    emphSvg.appendChild(g);
    _emphNodes[e.idx] = { g: g, paths: paths, start: e.start, callout: calloutRef, dur: e.dur || (calloutRef ? 0.90 : (MARKER_STYLES[e.style] ? 0.55 : 0.34)), end: e.end || 1e9, marker: !!MARKER_STYLES[e.style] || !!calloutRef };
  });
}
function updateEmph(t){
  for (const k in _emphNodes){
    const n = _emphNodes[k];
    const vis = (t >= n.start && t <= n.end);
    n.g.style.opacity = vis ? '1' : '0';
    if (!vis) continue;
    const p = clamp01((t - n.start) / n.dur);
    if (n.callout){
      const c = n.callout, tt = (t - n.start) * (0.90 / Math.max(0.05, n.dur));
      const p1 = clamp01(tt / 0.46), p2 = clamp01((tt - 0.40) / 0.24), p3 = clamp01((tt - 0.56) / 0.14), p4 = clamp01((tt - 0.62) / 0.26);
      c.circle.style.opacity = p1 > 0 ? '1' : '0';
      c.circle.style.strokeDashoffset = (c.L * (1 - easeOutCubic(p1))).toFixed(2);
      c.lead.style.strokeDashoffset = (1 - easeOutCubic(p2)).toFixed(3);
      c.head.style.strokeDashoffset = (1 - easeOutCubic(p3)).toFixed(3);
      if (p4 > 0){
        const sc = 0.8 + 0.2 * easeOutBack(p4, 1.8), dy = (1 - easeOutCubic(p4)) * 12;
        c.txt.setAttribute('opacity', clamp01(p4 * 3).toFixed(3));
        c.txt.setAttribute('transform', 'translate(' + c.tx.toFixed(1) + ' ' + c.ty.toFixed(1) + ') rotate(-4) scale(' + sc.toFixed(3) + ') translate(' + (-c.tx).toFixed(1) + ' ' + (-c.ty).toFixed(1) + ') translate(0 ' + dy.toFixed(2) + ')');
      } else {
        c.txt.setAttribute('opacity', '0');
      }
      continue;
    }
    if (n.marker){
      const pe = n.paths[0];
      pe.style.opacity = p > 0 ? '1' : '0';
      pe.style.strokeDashoffset = (pe.__L * (1 - easeOutCubic(p))).toFixed(2);
      continue;
    }
    const m = n.paths.length || 1;
    n.paths.forEach((pe, i) => {
      const pi = (m === 1) ? p : clamp01((p - i * 0.16) / 0.74);
      pe.style.strokeDashoffset = (1 - easeOutCubic(pi)).toFixed(3);
    });
  }
}

/* ================= V8: tech HUD ticker (timecode + scan line + takeover reveal lock counter) ================= */
function fmtTC(t){
  const f = Math.max(0, Math.floor(t * 30 + 1e-6));
  const ff = f % 30, s = Math.floor(f / 30), ss = s % 60, mm = Math.floor(s / 60) % 60, hh = Math.floor(s / 3600);
  const p = n => String(n).padStart(2, '0');
  return p(hh) + ':' + p(mm) + ':' + p(ss) + ':' + p(ff);
}
function updateTech(t){
  hudCodeEl.textContent = 'TC ' + fmtTC(t) + ' // ' + String(Math.floor(t * 30)).padStart(4, '0') + 'F';
  fxScanEl.style.transform = 'translate3d(0,' + ((t * 110) % 420 - 20).toFixed(1) + 'px,0)';
  fxScanEl.style.opacity = '0.6';
  for (const n of DATA.nodes){
    if (!isTakeover(n)) continue;
    if (t >= n.start + 0.2 && t < n.end - 0.5){
      const el = document.getElementById('node-' + n.node_id);
      if (!el) continue;
      const code = el.querySelector('.tk-code');
      if (!code) continue;
      if (code.dataset.base == null) code.dataset.base = code.textContent;
      const items = (DATA.takeover.nodes[n.node_id].items || []);
      let k = 0;
      for (const it of items){ if (typeof it.reveal === 'number' && t >= it.reveal + 0.04) k++; }
      code.textContent = code.dataset.base + '  >>  LOCKED ' + String(k).padStart(2, '0') + '/' + String(items.length).padStart(2, '0');
    }
  }
}

let _capCur = -2;
function updateCaption(t){
  updateBroll(t);
  updateScramble(t);
  updateTech(t);
  updatePunch(t);
  let curIdx = -1;
  for (let i = 0; i < DATA.captions.length; i++){
    const c = DATA.captions[i];
    if (t >= c.start && t < c.end){ curIdx = i; break; }
  }
  if (curIdx !== _capCur){
    _capCur = curIdx;
    if (curIdx >= 0){
      fitCaption(DATA.captions[curIdx].text, curIdx);
      captionEl.style.opacity = 1;
      captionEl.style.visibility = 'visible';
      buildEmph(curIdx);
    } else {
      captionEl.style.opacity = 0;
      captionEl.style.visibility = 'hidden';
      emphSvg.innerHTML = '';
      _emphNodes = {};
    }
  }
  updateEmph(t);
  updateCounters(t);
}
buildPunch();
function sync(){
  const t = vid.currentTime;
  tl.seek(t);
  updateCaption(t);
  scrub.value = (t / DURATION) * 1000;
  tEl.textContent = t.toFixed(1) + ' / ' + DURATION.toFixed(1);
}
function loop(){ if (!vid.paused){ sync(); } requestAnimationFrame(loop); }

const playBtn = document.getElementById('playBtn');
const scrub = document.getElementById('scrub');
const tEl = document.getElementById('t');
playBtn.addEventListener('click', () => { vid.paused ? vid.play() : vid.pause(); });
vid.addEventListener('play', () => playBtn.textContent = '❚❚');
vid.addEventListener('pause', () => playBtn.textContent = '▶');
scrub.addEventListener('input', () => { vid.currentTime = (scrub.value / 1000) * DURATION; sync(); });

if (STILL_FRAME) { vid.style.display = 'none'; vid.removeAttribute('src'); vid.load(); }
window.__seekTo = function(t){
  const target = Math.max(0, Math.min(DURATION, t));
  if (!STILL_FRAME) { vid.pause(); vid.currentTime = target; }
  tl.seek(target);
  updateCaption(target);
  tEl.textContent = target.toFixed(1) + ' / ' + DURATION.toFixed(1);
  return true;
};
window.__seekReady = function(t, dataUrl){
  const target = Math.max(0, Math.min(DURATION, t));
  return new Promise((resolve, reject) => {
    const finish = () => {
      if (!PIPE && !STILL_FRAME && Math.abs(vid.currentTime - target) > 0.05) {
        reject(new Error('video seek failed: target=' + target + ' currentTime=' + vid.currentTime + ' (server without Range?)'));
        return;
      }
      tl.seek(target);
      updateCaption(target);
      tEl.textContent = target.toFixed(1) + ' / ' + DURATION.toFixed(1);
      if (PIPE && brollEl.style.visibility === 'visible') {
        // B-roll photo must be decoded before capture; otherwise wait 2 compositor frames.
        const activeImg = brollEl.classList.contains('mode-card') ? brCardImg : brollImg;
        const d = (activeImg.decode && !activeImg.complete) ? activeImg.decode().catch(() => {}) : Promise.resolve();
        d.then(() => requestAnimationFrame(() => requestAnimationFrame(() => resolve(true))));
      } else {
        resolve(true);
      }
    };
    if (PIPE && dataUrl){
      // 帧注入模式：等图片解码完成 + 两帧合成器刷新，保证截图拿到的是新一帧
      pipeImg.onload = () => {
        const dec = pipeImg.decode ? pipeImg.decode().catch(() => {}) : Promise.resolve();
        dec.then(() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(() => setTimeout(r, 60))))).then(finish);
      };
      pipeImg.onerror = () => reject(new Error('pipe frame decode failed at t=' + target));
      pipeImg.src = dataUrl;
      return;
    }
    if (STILL_FRAME || (!vid.seeking && Math.abs(vid.currentTime - target) < 0.001)) { finish(); return; }
    vid.addEventListener('seeked', finish, { once: true });
    vid.pause();
    vid.currentTime = target;
  });
};
const __brollPreload = ((DATA.broll && DATA.broll.items) || []).map(b => new Promise((res,reject) => {
  const im = new Image();
  im.onload = () => { if (im.decode) { im.decode().then(res,reject); } else { res(); } };
  im.onerror = () => reject(new Error(b.img));
  im.src = b.img;
}));
window.__ready = false;
Promise.all([document.fonts.ready, ...__brollPreload]).then(() => {
  tl.seek(0);
  if (START_T > 0 || STILL){ window.__seekTo(START_T); }
  else { sync(); }
  window.__ready = true;
});
requestAnimationFrame(loop);
</script>
</body>
</html>
"""


def build(project):
    PROJ=Path(project).resolve()
    HERE=PROJ/"preview"
    (HERE/"runtime").mkdir(parents=True,exist_ok=True)
    shutil.copyfile(ROOT/"runtime/gsap.min.js",HERE/"runtime/gsap.min.js")
    brand=read(PROJ/"brand.json",read(ROOT/"templates/brand.json"))
    plan = json.loads((PROJ / "MOTION_PLAN.json").read_text(encoding="utf-8"))
    captions = parse_srt(PROJ / "edit/script-aligned.srt")
    warnings=validate(PROJ,plan,captions)
    nodes = []
    for n in plan["nodes"]:
        nodes.append({
            "node_id": n["node_id"],
            "recipe": n["recipe_id"],
            "semantic_tag": n.get("semantic_tag","result"),
            "start": n["start"],
            "end": n["end"],
            "preview_title": n.get("preview_title", ""),
            "preview_body": n.get("preview_body", ""),
            "preview_target_number": n.get("preview_target_number"),
            "preview_unit": n.get("preview_unit", ""),
            "reference": n.get("reference"),
        })
    group_beams = []
    seen_groups = set()
    for n in plan["nodes"]:
        g = n.get("logic_group_id")
        if g and g not in seen_groups:
            seen_groups.add(g)
            group_beams.append(n["start"])
    tk_path = PROJ / "preview/takeover.json"
    takeover = json.loads(tk_path.read_text(encoding="utf-8")) if tk_path.exists() else {"nodes": {}}
    broll_path = PROJ / "preview/broll.json"
    broll = json.loads(broll_path.read_text(encoding="utf-8")) if broll_path.exists() else {"items": []}
    punch_path = PROJ / "preview/punch.json"
    punch = json.loads(punch_path.read_text(encoding="utf-8")) if punch_path.exists() else {"punch": [], "emphasis": []}
    hot = punch.get("hot_words") or []
    hot = [str(w).strip() for w in hot if str(w).strip()] if isinstance(hot, list) else []
    punch["hot_words"] = hot
    caption_all = "".join(c["text"] for c in captions)
    for w in hot:
        if w not in caption_all:
            warnings.append("热词未在字幕里出现：" + w)
    data = {"duration": plan["timeline_duration"], "captions": captions,
            "nodes": nodes, "camera_moves": plan.get("camera_moves", []),
            "group_beams": group_beams, "takeover": takeover, "broll": broll, "punch": punch}
    pip=takeover.get("pip",brand["pip"])
    if takeover["nodes"] and "pip" not in takeover:
        from quality import estimate
        pip=estimate(PROJ/"edit/rough_cut_v3.mp4",[(n["start"],n["end"]) for n in nodes if n["node_id"] in takeover["nodes"]])
    cx,cy,r=[float(pip[k]) for k in ("cx","cy","r")]
    require(64<=r<=min(cx,720-cx,cy,1272-cy),"圆形取景超出画布")
    sp=PROJ/"preview/style.json"
    pack=(read(sp,{}) or {}).get("pack") or {}
    style_info={"id":pack.get("id",""),"name":pack.get("name",""),"theme":pack.get("theme","night")}
    pipd=dict(cx=cx,cy=cy,r=r,s=95/r,tx=610-cx*95/r,ty=113-cy*95/r,fullR=1000,mode="circle")
    if (pack.get("pip") or {}).get("shape")=="rounded":
        # 3.4.0 cream_editorial: speaker shrinks into a rounded card at bottom-right (paper frame stays visible)
        hw,hh=0.80*r,1.15*r
        dw=float(pack["pip"].get("w",232)); dh=float(pack["pip"].get("h",334)); cr=26
        require(hw<cx and cx+hw<720 and hh<cy and cy+hh<1272,"圆角 PIP 取景超出画布")
        require(dw<=720-40 and dh<=1272-40,"圆角 PIP 尺寸过大")
        bottom=float(pack["pip"].get("bottom",20))
        sc=dw/(2*hw); dcx=720-20-dw/2; dcy=1272-bottom-dh/2
        pipd.update(mode="rounded",s=sc,tx=dcx-cx*sc,ty=dcy-cy*sc,cr=cr,
                    dest=[round(dcx-dw/2,1),round(dcy-dh/2,1),dw,dh,cr],
                    clip="inset(%.1fpx %.1fpx %.1fpx %.1fpx round %dpx)"%(cy-hh,720-(cx+hw),1272-(cy+hh),cx-hw,cr))
    data["style"]=style_info
    data.update(speaker=brand["speaker"],pip=pipd,
        fx=plan.get("fx_nodes",[n["node_id"] for n in nodes[::3] if n["node_id"] not in takeover["nodes"]]))
    html = HTML.replace("/*__DATA__*/", json.dumps(data,ensure_ascii=False,allow_nan=False).replace("<",chr(92)+"u003c"))
    import hashlib
    version=hashlib.sha256(html.encode()).hexdigest()
    html=html.replace("<head>","<head><script>window.__buildId='"+version+"'</script>",1)
    out = HERE / "index.html"
    out.write_text(html, encoding="utf-8")
    save(HERE/"build.json",dict(version=version,inputs=inputs(PROJ),warnings=warnings,pip=data["pip"]))
    print("warnings",warnings)
    print("wrote", out, "nodes:", len(nodes), "captions:", len(captions),
          "broll:", len(broll.get("items", [])),
          "punch:", len(punch.get("punch", [])), "emphasis:", len(punch.get("emphasis", [])))
    return 0


if __name__ == "__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("--project",required=True)
    build(ap.parse_args().project)
