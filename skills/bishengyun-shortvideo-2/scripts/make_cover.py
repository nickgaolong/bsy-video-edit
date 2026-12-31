#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""bishengyun-shortvideo-2 / make_cover.py  (V8.1)

Design a 1080x1920 vertical cover (Douyin / 视频号) from a clean rough-cut frame:
big year numeral + two-line hook + subtitle pill + founder tag, on the 毕昇云 dark-tech palette.
Renders with headless Edge (`--screenshot`), no extra Python packages required.

★ 自 2.4.2 起：文案参数（--time/--kicker/--year/--line1/--line2/--sub）全部 **必填，无默认值**。
  缺任何一个直接报错退出（exit 2）—— 防止下一期不传参把上一期的封面文案再出一遍。

必填:
  --project  --time  --kicker  --year  --line1  --line2  --sub
可选:
  --layout top|bottom   封面构图：top=上字下人（默认，V8 版式）；bottom=上图下字（标题压在画面下三分之一，
                        适合人脸偏上/手势在上半幅的帧；此版式里年份数字缩为 120px，主标 100px）
  --tag "2027 经营笔记 · 图文广告店"   左下角小字；不给则不渲染
  --name 高龙  --role "毕昇云图文广告品牌创始人"  --badge-num 320+  --badge-text 家门店
  --out final/cover  --ffmpeg ffmpeg  --edge ""

Usage:
  python make_cover.py --project "C:/.../wx-203503-project" --time 100.4 \
      --kicker "毕昇云 · 2027 经营笔记" --year "2027" --line1 "别急着转行" --line2 "换个干法" \
      --sub "轻门店 · 低成本 · 高效率 · 深客户" \
      --tag "2027 经营笔记 · 图文广告店" --out final/cover
  python make_cover.py ... --layout bottom --out final/cover_bottom
"""
import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

EDGE_CANDIDATES = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
]

HTML = r"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8" />
<style>
  * { box-sizing: border-box; margin: 0; padding: 0; }
  html, body { width: 1080px; height: 1920px; overflow: hidden; }
  body { font-family: "Microsoft YaHei", "PingFang SC", "Noto Sans CJK SC", sans-serif; background: #05080d; }
  .cover { position: relative; width: 1080px; height: 1920px; overflow: hidden; background: radial-gradient(900px 700px at 88% 6%, #12305c 0%, transparent 62%), linear-gradient(168deg, #050912 0%, #0a1628 48%, #060b14 100%); }
  .face { position: absolute; left: 0; bottom: 0; width: 1080px; height: 1908px; object-fit: cover; object-position: 50% 42%; }
  .grid { position: absolute; inset: 0; background-image: linear-gradient(rgba(110,193,255,0.10) 1px, transparent 1px), linear-gradient(90deg, rgba(110,193,255,0.10) 1px, transparent 1px); background-size: 72px 72px; -webkit-mask-image: linear-gradient(180deg, #000 0%, #000 34%, transparent 52%, transparent 78%, #000 100%); }
  .shade-top { position: absolute; inset: 0; background: linear-gradient(180deg, rgba(4,8,15,0.98) 0%, rgba(4,8,15,0.95) 20%, rgba(4,8,15,0.80) 31%, rgba(4,8,15,0.34) 41%, rgba(4,8,15,0) 52%); }
  .shade-bot { position: absolute; inset: 0; background: linear-gradient(0deg, rgba(4,8,15,0.98) 0%, rgba(4,8,15,0.88) 12%, rgba(4,8,15,0.30) 27%, rgba(4,8,15,0) 38%); }
  .glowA { position: absolute; left: -180px; top: 520px; width: 620px; height: 620px; border-radius: 50%; background: radial-gradient(circle, rgba(47,125,244,0.42) 0%, rgba(47,125,244,0.12) 46%, transparent 72%); }
  .glowB { position: absolute; right: -200px; bottom: 240px; width: 560px; height: 560px; border-radius: 50%; background: radial-gradient(circle, rgba(255,138,43,0.30) 0%, rgba(255,138,43,0.08) 48%, transparent 72%); }
  .bar-top { position: absolute; left: 0; right: 0; top: 0; height: 8px; background: linear-gradient(90deg, #2F7DF4 0%, #6ec1ff 55%, #ff8a2b 100%); }
  .scan { position: absolute; left: 0; right: 0; top: 726px; height: 4px; background: linear-gradient(90deg, transparent, rgba(110,193,255,0.9) 26%, #fff 50%, rgba(110,193,255,0.9) 74%, transparent); box-shadow: 0 0 26px rgba(110,193,255,0.65); }
  .corner { position: absolute; width: 46px; height: 46px; border: 3px solid rgba(110,193,255,0.62); }
  .corner.tl { left: 34px; top: 34px; border-right: none; border-bottom: none; }
  .corner.tr { right: 34px; top: 34px; border-left: none; border-bottom: none; }
  .corner.bl { left: 34px; bottom: 34px; border-right: none; border-top: none; }
  .corner.br { right: 34px; bottom: 34px; border-left: none; border-top: none; }
  .kicker { position: absolute; left: 78px; top: 84px; display: flex; align-items: center; gap: 16px; font-size: 35px; font-weight: 800; letter-spacing: 0.14em; color: #cfe6ff; text-shadow: 0 3px 14px rgba(0,0,0,0.9); }
  .kicker i { display: inline-block; width: 52px; height: 5px; background: linear-gradient(90deg, #2F7DF4, #6ec1ff); box-shadow: 0 0 16px rgba(110,193,255,0.9); }
  .badge { position: absolute; right: 78px; top: 70px; width: 186px; height: 186px; border-radius: 50%; background: radial-gradient(circle at 34% 28%, #2b3f63, #101c30 70%); border: 2px solid rgba(255,179,71,0.75); box-shadow: 0 0 0 8px rgba(255,179,71,0.12), 0 16px 40px rgba(0,0,0,0.5); display: flex; flex-direction: column; align-items: center; justify-content: center; transform: rotate(6deg); }
  .badge b { font-family: "Arial Black", Arial, sans-serif; font-size: 58px; line-height: 1; color: #ffb347; text-shadow: 0 3px 0 rgba(0,0,0,0.45); }
  .badge span { margin-top: 6px; font-size: 25px; font-weight: 800; letter-spacing: 0.12em; color: #ffe2bd; }
  .title { position: absolute; left: 74px; top: 168px; }
  .y { font-family: "Arial Black", "Impact", Arial, sans-serif; font-size: 278px; line-height: 0.90; letter-spacing: -0.02em; color: #ffb347; transform: skewX(-5deg); transform-origin: left bottom; text-shadow: -7px 0 rgba(110,193,255,0.55), 6px 0 rgba(255,110,40,0.55), 0 14px 0 rgba(0,0,0,0.55), 0 0 60px rgba(255,138,43,0.45); }
  .l1 { margin-top: 14px; font-size: 146px; font-weight: 900; letter-spacing: 0.01em; line-height: 1.06; color: #ffffff; white-space: nowrap; text-shadow: 0 8px 0 rgba(0,0,0,0.45), 0 0 44px rgba(0,0,0,0.85), -3px 0 rgba(110,193,255,0.55), 3px 0 rgba(255,138,43,0.45); }
  .l2 { position: relative; z-index: 0; display: inline-block; margin-top: 10px; font-size: 146px; font-weight: 900; letter-spacing: 0.02em; line-height: 1.12; white-space: nowrap; color: #eaf5ff; text-shadow: 0 8px 0 rgba(0,0,0,0.45), 0 0 44px rgba(0,0,0,0.85), -3px 0 rgba(110,193,255,0.65), 3px 0 rgba(255,138,43,0.5); }
  .l2 em { font-style: normal; color: #ffcf87; }
  .l2 u { position: absolute; left: -8px; right: -8px; bottom: 4px; height: 16px; background: linear-gradient(90deg, #2F7DF4, #6ec1ff 46%, #ffb347); border-radius: 8px; transform: skewX(-14deg); opacity: 0.92; z-index: -1; }
  .subwrap { position: absolute; left: 0; right: 0; bottom: 268px; display: flex; flex-direction: column; align-items: center; gap: 26px; }
  .sub { font-size: 52px; font-weight: 900; letter-spacing: 0.04em; color: #fff; padding: 16px 36px; border-radius: 999px; background: rgba(8,14,26,0.84); border: 2px solid rgba(110,193,255,0.5); box-shadow: 0 12px 34px rgba(0,0,0,0.5); white-space: nowrap; }
  .sub b { color: #ffcf87; }
  .foot { font-size: 40px; font-weight: 800; color: #dbe9fb; display: flex; align-items: center; gap: 18px; text-shadow: 0 3px 10px rgba(0,0,0,0.9); white-space: nowrap; }
  .foot .name { font-size: 44px; color: #1c1207; background: linear-gradient(120deg, #ffcf87, #ff8a2b); padding: 6px 26px; border-radius: 12px; transform: skewX(-8deg); text-shadow: none; }
  .bar-bot { position: absolute; left: 0; right: 0; bottom: 0; height: 10px; background: linear-gradient(90deg, #ff8a2b 0%, #6ec1ff 55%, #2F7DF4 100%); }
  .tag { position: absolute; left: 78px; bottom: 150px; font-size: 30px; font-weight: 800; letter-spacing: 0.18em; color: rgba(180,214,250,0.85); }

  /* ---------- layout: bottom（上图下字） ---------- */
  .bottom .title { top: auto; bottom: 492px; left: 78px; }
  .bottom .y { font-size: 112px; line-height: 0.94; }
  .bottom .l1 { margin-top: 2px; font-size: 94px; line-height: 1.04; }
  .bottom .l2 { margin-top: 0; font-size: 94px; line-height: 1.08; }
  .bottom .l2 u { height: 12px; bottom: 3px; }
  .bottom .shade-top { background: linear-gradient(180deg, rgba(4,8,15,0.94) 0%, rgba(4,8,15,0.78) 10%, rgba(4,8,15,0.16) 24%, rgba(4,8,15,0) 36%); }
  .bottom .shade-bot { background: linear-gradient(0deg, rgba(4,8,15,0.985) 0%, rgba(4,8,15,0.95) 16%, rgba(4,8,15,0.84) 27%, rgba(4,8,15,0.40) 37%, rgba(4,8,15,0) 46%); }
  .bottom .scan { display: none; }
  .bottom .subwrap { bottom: 248px; }
</style></head>
<body>
<div class="cover __LAYOUT__">
  <img class="face" src="frame.jpg" alt="" />
  <div class="glowA"></div><div class="glowB"></div>
  <div class="grid"></div>
  <div class="shade-top"></div><div class="shade-bot"></div>
  <div class="scan"></div>
  <i class="corner tl"></i><i class="corner tr"></i><i class="corner bl"></i><i class="corner br"></i>
  <div class="bar-top"></div><div class="bar-bot"></div>
  <div class="kicker"><i></i>__KICKER__</div>
  <div class="badge"><b>__BADGE_NUM__</b><span>__BADGE_TEXT__</span></div>
  <div class="title">
    <div class="y">__YEAR__</div>
    <div class="l1">__LINE1__</div>
    <div class="l2"><em>__LINE2__</em><u></u></div>
  </div>
  <div class="subwrap">
    <div class="sub">__SUB__</div>
    <div class="foot"><span class="name">__NAME__</span><span>__ROLE__</span></div>
  </div>
  __TAG_HTML__
</div>
</body></html>
"""

POSTER_CSS = r"""
  /* 3.8.4 poster theme (bold_poster 大字海报封面): 亮黄底 + 墨黑巨字 + 红块 + 硬边阴影 */
  body .cover.poster { background: radial-gradient(900px 760px at 50% 10%, #FFDD66 0%, #FFD23F 46%, #FFC414 100%); }
  body .cover.poster .grid { background-image: radial-gradient(rgba(20,20,20,0.16) 2.4px, transparent 2.8px); background-size: 40px 40px; -webkit-mask-image: none; mask-image: none; }
  body .cover.poster .glowA, body .cover.poster .glowB, body .cover.poster .scan { display: none; }
  body .cover.poster .shade-top { background: linear-gradient(180deg, #FFD23F 0%, #FFD23F 29%, rgba(255,210,63,0.86) 34%, rgba(255,210,63,0) 43%); }
  body .cover.poster .shade-bot { background: linear-gradient(0deg, #FFD23F 0%, #FFD23F 10%, rgba(255,210,63,0.72) 16%, rgba(255,210,63,0) 25%); }
  body .cover.poster .bar-top, body .cover.poster .bar-bot { background: #141414; height: 18px; }
  body .cover.poster .corner { border-color: #141414; border-width: 7px; }
  body .cover.poster .kicker { left: 70px; top: 78px; background: #141414; color: #FFD23F; padding: 10px 28px; border-radius: 6px; font-size: 40px; letter-spacing: 0.10em; text-shadow: none; box-shadow: 10px 10px 0 #E5342B; }
  body .cover.poster .kicker i { background: #E5342B; box-shadow: none; width: 44px; height: 8px; }
  body .cover.poster .badge { background: #E5342B; border: 10px solid #141414; box-shadow: 12px 12px 0 #141414; border-radius: 50%; }
  body .cover.poster .badge b { color: #FFD23F; text-shadow: 4px 4px 0 #141414; font-size: 62px; }
  body .cover.poster .badge span { color: #FFF4D6; }
  body .cover.poster .title { left: 66px; top: 188px; }
  body .cover.poster .y { color: #E5342B; font-size: 292px; text-shadow: 12px 12px 0 #141414; transform: skewX(-6deg); letter-spacing: -0.03em; }
  body .cover.poster .l1 { color: #141414; text-shadow: none; margin-top: 10px; font-size: 150px; letter-spacing: 0.01em; }
  body .cover.poster .l2 { color: #141414; text-shadow: none; font-size: 150px; }
  body .cover.poster .l2 em { color: #141414; font-style: normal; }
  body .cover.poster .l2 u { background: #E5342B; height: 22px; bottom: 0px; border-radius: 0; transform: skewX(-12deg); opacity: 1; }
  body .cover.poster .subwrap { bottom: 238px; }
  body .cover.poster .sub { background: #141414; color: #FFD23F; border: 4px solid #141414; border-radius: 8px; box-shadow: 12px 12px 0 #E5342B; font-size: 50px; }
  body .cover.poster .sub b { color: #FFD23F; }
  body .cover.poster .foot { color: #141414; text-shadow: none; }
  body .cover.poster .foot .name { background: #E5342B; color: #fff; border-radius: 4px; transform: skewX(-8deg); padding: 8px 28px; }
  body .cover.poster .tag { left: 74px; bottom: 146px; color: #141414; font-weight: 900; letter-spacing: 0.14em; }
"""

REQUIRED_COPY = ["--time", "--kicker", "--year", "--line1", "--line2", "--sub"]


def esc(s):
    return (s or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def find_edge():
    for c in EDGE_CANDIDATES:
        if Path(c).exists():
            return c
    w = shutil.which("msedge") or shutil.which("chrome")
    if w:
        return w
    return None


def main():
    ap = argparse.ArgumentParser(
        epilog="注意：--time/--kicker/--year/--line1/--line2/--sub 必填——不沿用上一期封面文案。")
    ap.add_argument("--project", required=True)
    ap.add_argument("--video", default="edit/rough_cut_v3.mp4")
    ap.add_argument("--time", type=float, required=True, help="取帧秒数（必填）")
    ap.add_argument("--kicker", required=True, help="顶部眉标（必填，如 毕昇云 · 2027 经营笔记）")
    ap.add_argument("--year", required=True, help="大年份数字（必填，如 2027）")
    ap.add_argument("--line1", required=True, help="主标第一行（必填）")
    ap.add_argument("--line2", required=True, help="主标第二行（必填，橙色带下划线）")
    ap.add_argument("--sub", required=True, help="底部胶囊副标（必填，用 · 分隔）")
    ap.add_argument("--tag", default="", help="左下角小字（可选；不给不渲染）")
    ap.add_argument("--layout", choices=["top", "bottom"], default="top",
                    help="封面构图：top=上字下人（默认）；bottom=上图下字")
    ap.add_argument("--theme", choices=["dark", "poster"], default="dark",
                    help="封面配色主题：dark=深色科技（默认）；poster=亮黄大字海报（bold_poster 用）")
    ap.add_argument("--name", default="高龙")
    ap.add_argument("--role", default="毕昇云图文广告品牌创始人")
    ap.add_argument("--badge-num", default="320+")
    ap.add_argument("--badge-text", default="家门店")
    ap.add_argument("--out", default="final/cover")
    ap.add_argument("--ffmpeg", default="ffmpeg")
    ap.add_argument("--edge", default="")
    import core
    a = ap.parse_args()
    brand=core.read(Path(a.project)/"brand.json",core.read(core.ROOT/"templates/brand.json"))
    if "--badge-num" not in sys.argv:a.badge_num=brand["badge_num"]
    if "--badge-text" not in sys.argv:a.badge_text=brand["badge_text"]
    if "--name" not in sys.argv:a.name=brand.get("speaker","高龙")
    if "--role" not in sys.argv:a.role=brand.get("role","毕昇云图文广告品牌创始人")

    # 文案不得为空白（argparse 只能查"有没有传"，空白串要自己拦）
    for k in ("kicker", "year", "line1", "line2", "sub"):
        if not str(getattr(a, k)).strip():
            ap.error(f"--{k} 不能为空白")
    if len(a.line1) > 7 or len(a.line2) > 7:
        print(f"warn: 主标过长（line1={len(a.line1)} line2={len(a.line2)} 字），146px 版式下建议 ≤7 字，否则可能出画", file=sys.stderr)

    proj = Path(a.project).resolve()
    video = (proj / a.video).resolve()
    out = (proj / a.out).resolve()
    if not video.exists():
        sys.exit(f"video not found: {video}")
    v=core.probe(video)["video"]
    core.require(0<=a.time<float(v["duration"]),"封面时间超出片长")
    core.require(not out.exists(),"封面已存在，请用 --out 指定新版本")
    out.mkdir(parents=True,exist_ok=False)

    # 同一项目上一次封面文案相同 → 只提醒，不拦（同一期重出图是正常操作）
    prev_json = out / "cover.json"
    if prev_json.exists():
        try:
            prev = json.loads(prev_json.read_text(encoding="utf-8"))
            pc = prev.get("copy") or {}
            if pc and (pc.get("line1"), pc.get("line2"), pc.get("year")) == (a.line1, a.line2, a.year):
                print("note: 本次封面文案与上次相同（同一期重出图可忽略；若是新一期请换文案）", file=sys.stderr)
        except Exception:
            pass

    frame = out / "frame.jpg"
    r = subprocess.run([a.ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-ss", str(a.time), "-i", str(video),
                        "-frames:v", "1", "-q:v", "2", str(frame)], capture_output=True, text=True)
    if r.returncode != 0 or not frame.exists():
        sys.exit("frame extract failed: " + r.stderr[-400:])
    tag_html = f'<div class="tag">{esc(a.tag)}</div>' if a.tag.strip() else ""
    html = (HTML.replace("__LAYOUT__", a.layout + (" poster" if a.theme == "poster" else ""))
            .replace("__KICKER__", esc(a.kicker)).replace("__YEAR__", esc(a.year))
            .replace("__LINE1__", esc(a.line1)).replace("__LINE2__", esc(a.line2))
            .replace("__SUB__", esc(a.sub)).replace("__NAME__", esc(a.name)).replace("__ROLE__", esc(a.role))
            .replace("__BADGE_NUM__", esc(a.badge_num)).replace("__BADGE_TEXT__", esc(a.badge_text))
            .replace("__TAG_HTML__", tag_html))
    if a.theme == "poster":
        html = html.replace("</style></head>", "</style><style>" + POSTER_CSS + "</style></head>")
    (out / "cover.html").write_text(html, encoding="utf-8")
    edge = a.edge or find_edge()
    if not edge:
        sys.exit("no Edge/Chrome found; open cover.html manually and screenshot at 1080x1920")
    png = out / "cover_1080x1920.png"
    prof = tempfile.mkdtemp(prefix="wb-cover-")
    cmd = [edge, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run",
           f"--user-data-dir={prof}", "--window-size=1080,1920", "--force-device-scale-factor=1",
           "--default-background-color=000000", "--virtual-time-budget=2500",
           f"--screenshot={png}", (out / "cover.html").as_uri()]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode or not png.exists():
        sys.exit("edge screenshot failed: " + (r.stderr or "")[-400:])
    jpg = out / "cover_1080x1920.jpg"
    subprocess.run([a.ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-i", str(png), "-q:v", "2", str(jpg)],check=True)
    # 3:4 crop for profile grids
    sq = out / "cover_1080x1440.jpg"
    subprocess.run([a.ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-i", str(png), "-vf", "crop=1080:1440:0:0", "-q:v", "2", str(sq)],check=True)
    meta = {"png": str(png), "jpg": str(jpg), "jpg_3x4": str(sq), "frame": str(frame), "time": a.time,
            "size": [1080, 1920], "layout": a.layout, "theme": a.theme, "html": str(out / "cover.html"),
            "copy": {"kicker": a.kicker, "year": a.year, "line1": a.line1, "line2": a.line2,
                     "sub": a.sub, "tag": a.tag, "name": a.name, "role": a.role,
                     "badge": f"{a.badge_num} {a.badge_text}".strip()}}
    (out / "cover.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    shutil.rmtree(prof,ignore_errors=True)
    print("MAKE_COVER_OK", png, f"[layout={a.layout} theme={a.theme}]")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
