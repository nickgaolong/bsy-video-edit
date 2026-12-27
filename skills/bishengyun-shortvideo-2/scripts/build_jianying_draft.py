#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成剪映草稿（明文 draft_content.json）· bishengyun-shortvideo-2 / V8

做三件事：
  1. 用 pyJianYingDraft 在 `--out-root/<name>/` 生成一份自包含的剪映草稿：
     素材复制进 `materials/`，draft_content.json 用绝对路径引用（剪映草稿的硬要求）。
     轨道（从下到上）：配乐 · 音效 · 主轨口播母版 · B-roll 画中画 · 字幕 · 标题卡(眉标/大字/副标)
  2. 写 draft_meta_info.json / 草稿封面（draft_cover.jpg）与 `draft_report.json`。
  3. `--register` 时复制到剪映草稿目录并在 root_meta_info.json 登记（先备份原文件）。

依赖：pyJianYingDraft（本机在 _work/venv_jy 里装的是 0.3.1）
  python build_jianying_draft.py --project <项目目录> [--register]

⚠️ 已知边界：
  - 本机剪映 12.1 的草稿 `draft_content.json / draft_meta_info.json` 是加密格式；明文草稿
    在 12.1 里能否直接打开取决于剪映版本（pyJianYingDraft 官方在 10.8 验证过明文草稿生成）。
    打不开时按 README 的三步重建（SRT + B-roll 图 + 音轨）即可，素材都随草稿带上了。
  - 不生成剪映会员/在线特效资源；punch 大字 / 手绘标注在成片里是烘焙效果，草稿里只放
    可编辑的「参考标题卡」。
"""
from __future__ import annotations

import argparse
from core import safe_name, require, local,save
import json
import os
import re
import shutil
import subprocess
import sys
import time
import uuid
from pathlib import Path

MARKER = ".wb_generated"


# --------------------------------------------------------------------------- utils
_BGM_TITLES = {"inspired": "Inspired", "realizer": "Realizer", "braindance": "Brain Dance",
               "risingtide_faster": "Rising Tide (faster)"}


def bgm_title(path):
    """从配乐文件名推曲名：bgm_<key>_kevinmacleod.mp3 -> Title（换曲时轨道标签/报告跟着变）"""
    import re as _re
    stem = Path(str(path)).stem
    m = _re.match(r"bgm_([a-z0-9_]+?)_kevinmacleod", stem)
    key = m.group(1) if m else stem
    return _BGM_TITLES.get(key, key.replace("_", " ").title())


def die(msg: str, code: int = 2):
    print(f"[FATAL] {msg}", file=sys.stderr)
    raise SystemExit(code)


def load_json(path: Path):
    with open(path, "r", encoding="utf-8-sig") as f:
        return json.load(f)


def ffprobe_duration(ffprobe: str, path: Path) -> float | None:
    try:
        r = subprocess.run(
            [ffprobe, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
            capture_output=True, text=True, timeout=40,
        )
        v = r.stdout.strip().splitlines()[0]
        return float(v)
    except Exception:
        return None


def parse_rgb(hex_color: str):
    h = hex_color.lstrip("#")
    if len(h) != 6:
        return (1.0, 1.0, 1.0)
    return tuple(round(int(h[i:i + 2], 16) / 255.0, 4) for i in (0, 2, 4))


def jy_path_str(p: Path) -> str:
    """剪映草稿里路径用 / 分隔的绝对路径（Windows 亦兼容）。"""
    return str(p.resolve()).replace("\\", "/")


def _tinfo(tname, tr) -> dict:
    try:
        tj = tr.export_json()
        tt, segs = tj.get("type", ""), len(tj.get("segments", []) or [])
    except Exception:  # noqa: BLE001
        tt, segs = "", len(getattr(tr, "segments", []) or [])
    return {"name": tname, "type": str(tt), "segments": segs}


# --------------------------------------------------------------------------- core
def build(args) -> dict:
    try:
        import pyJianYingDraft as draft
    except Exception as e:  # noqa: BLE001
        die(
            "导入 pyJianYingDraft 失败：%s\n"
            "请用装好该库的 Python 运行（本机：_work/venv_jy/Scripts/python.exe；"
            "新机器：uv pip install --python <venv> pyjianyingdraft --index-url https://pypi.org/simple）" % e
        )

    proj = Path(args.project).resolve()
    out_root = Path(args.out_root).resolve() if args.out_root else (proj / "final" / "剪映草稿")
    out_root.mkdir(parents=True, exist_ok=True)
    name = safe_name(args.name)
    draft_dir = out_root / name

    main_src = (proj / args.main).resolve()
    srt_src = (proj / args.srt).resolve()
    broll_cfg = (proj / args.broll).resolve()
    punch_cfg = (proj / args.punch).resolve()
    sfx_src = (proj / args.sfx_bus).resolve()
    bgm_src = (proj / args.bgm).resolve() if args.bgm else None
    bgm_track = "配乐·%s" % bgm_title(bgm_src) if bgm_src else "配乐"
    cover_src = (proj / args.cover).resolve() if args.cover else None

    for p, tag in [(main_src, "主轨母版"), (srt_src, "SRT 字幕"), (sfx_src, "音效总线"), (bgm_src, "配乐")]:
        if p is not None and not p.exists() and (tag!="音效总线" or args.sfx_bus!="final/audio/sfx_bus.wav"):
            die(f"{tag}不存在：{p}")
    require(not draft_dir.exists(),"草稿已存在，请换新名称")
    if broll_cfg.is_file():
        for it in load_json(broll_cfg)["items"]:
            require(local(proj/"preview",it["img"]).is_file(),"缺少图片 "+it["img"])

    dur = args.duration or ffprobe_duration(args.ffprobe, main_src)
    if not dur:
        die("无法获取主轨时长，请用 --duration 指定（秒）")
    dur = round(float(dur), 3)

    # ---- 1. 建草稿骨架（拒绝覆盖同名目录）
    folder = draft.DraftFolder(str(out_root))
    script = folder.create_draft(name, args.width, args.height, fps=args.fps, allow_replace=False)
    if not draft_dir.exists():
        die(f"create_draft 未生成草稿目录：{draft_dir}")

    # ---- 2. 素材复制进草稿 materials/
    mdir = draft_dir / "materials"
    mdir.mkdir(exist_ok=True)
    mats: dict[str, Path] = {}

    def copy_in(src: Path, new_name: str) -> Path:
        dst = mdir / new_name
        if dst.exists():
            dst.unlink()
        shutil.copy2(src, dst)
        return dst

    mats["main"] = copy_in(main_src, f"01_口播母版_{main_src.name}")
    if sfx_src.is_file(): mats["sfx"] = copy_in(sfx_src, f"03_音效总线_{sfx_src.name}")
    if bgm_src: mats["bgm"] = copy_in(bgm_src, f"04_配乐_{bgm_src.name}")

    broll_items = []
    if Path(broll_cfg).exists():
        broll_items = sorted(load_json(broll_cfg).get("items", []), key=lambda x: float(x["start"]))
    broll_mat_paths = []
    for i, it in enumerate(broll_items, 1):
        img = (proj / "preview" / it["img"]).resolve()
        if not img.exists():
            img = (proj / it["img"]).resolve()
        if not img.exists():
            print(f"[WARN] B-roll 图片缺失，跳过：{it['img']}")
            continue
        dst = copy_in(img, f"02_broll_{i:02d}_{img.name}")
        broll_mat_paths.append((it, dst))

    # ---- 3. 轨道（从下到上 / 后来居上）
    T = draft.TrackType
    script.append_tracks([
        draft.TrackSpec(T.audio, bgm_track),
        draft.TrackSpec(T.audio, "音效·逐条事件"),
        draft.TrackSpec(T.video, "主轨·口播母版"),
        draft.TrackSpec(T.video, "画中画·B-roll素材位"),
    ])

    # 主轨：口播母版（带原声）；时长以素材实际解码时长为准（mediainfo 毫秒取整，可能比 ffprobe 小 1ms）
    main_mat = draft.VideoMaterial(str(mats["main"]))
    dur = min(dur, main_mat.duration / 1_000_000.0)
    main_seg = draft.VideoSegment(main_mat, draft.trange_seconds(0, end=dur), volume=1.0)
    script.add_segment(main_seg, "主轨·口播母版")

    # B-roll：按时间窗整段盖住主轨（和成片一致）
    broll_segments = 0
    for it, dst in broll_mat_paths:
        s = float(it["start"])
        e = min(float(it["end"]), dur)
        if e - s < 0.2 or s >= dur:
            continue
        mat = draft.VideoMaterial(str(dst))
        # 铺满画布：按 cover 方式算缩放
        sw = args.width / float(mat.width or args.width)
        sh = args.height / float(mat.height or args.height)
        sc = max(sw, sh)
        cs = draft.ClipSettings(scale_x=round(sc, 4), scale_y=round(sc, 4)) if abs(sc - 1.0) > 1e-3 else None
        seg = draft.VideoSegment(mat, draft.trange_seconds(s, end=e), volume=0.0, clip_settings=cs)
        try:
            seg.add_fade("0.12s", "0.12s")
        except Exception:  # noqa: BLE001
            pass
        script.add_segment(seg, "画中画·B-roll素材位")
        broll_segments += 1

    # 配乐：volume = 10^(dB/20)，淡入/淡出与混音一致
    bgm_vol = round(10 ** (args.bgm_gain_db / 20.0), 4)
    if bgm_src:
        bgm_seg = draft.AudioSegment(str(mats["bgm"]), draft.trange_seconds(0, end=min(dur, args.max_bgm_s)),
                                     volume=bgm_vol)
        try:
            bgm_seg.add_fade(int(args.bgm_fade_in * 1_000_000), int(args.bgm_fade_out * 1_000_000))
        except Exception:  # noqa: BLE001
            pass
        script.add_segment(bgm_seg, bgm_track)
    
    # 音效：整条总线作为 1 个片段（93 个事件已在总线里混好；事件清单见 preview/sfx.json）
    if "sfx" in mats:
        sfx_seg = draft.AudioSegment(str(mats["sfx"]), draft.trange_seconds(0, end=dur), volume=float(args.sfx_volume))
        script.add_segment(sfx_seg, "音效·逐条事件")
    
    # ---- 4. 字幕（样式参考片段 + import_srt）
    cap_ref = draft.TextSegment(
        "字幕样式",
        draft.trange_seconds(0, duration=1.0),
        style=draft.TextStyle(size=args.caption_size, bold=True, color=(1.0, 1.0, 1.0), align=1,
                              auto_wrapping=True, max_line_width=0.84),
        border=draft.TextBorder(alpha=1.0, color=(0.04, 0.06, 0.11), width=28.0),
        clip_settings=draft.ClipSettings(transform_y=args.caption_y),
    )
    n_caps_before = len(script.tracks)
    script.import_srt(str(srt_src), "字幕·口播", style_reference=cap_ref,
                      clip_settings=draft.ClipSettings(transform_y=args.caption_y))
    cap_track = script.tracks.get("字幕·口播")
    n_caps = len(cap_track.segments) if cap_track is not None else 0

    # ---- 5. 标题卡（参考文字，三轨：眉标 / 大字 / 副标）
    punch_items = []
    if punch_cfg.exists():
        punch_items = load_json(punch_cfg).get("punch", [])
    punch_segments = 0
    if punch_items:
        script.append_tracks([
            draft.TrackSpec(T.text, "标题卡·眉标(参考)"),
            draft.TrackSpec(T.text, "标题卡·大字(参考)"),
            draft.TrackSpec(T.text, "标题卡·副标(参考)"),
        ])
        for it in punch_items:
            s = float(it["start"])
            e = min(float(it["end"]), dur)
            if e - s < 0.2:
                continue
            tr = draft.trange_seconds(s, end=e)
            big_px = float(it.get("size") or 120)
            kicker = str(it.get("kicker") or "").strip()
            text = str(it.get("text") or "").strip()
            sub = str(it.get("sub") or "").strip()
            if it.get("type") == "question" and not text.endswith("？") and not text.endswith("?"):
                text = text + "？"
            if kicker:
                script.add_segment(draft.TextSegment(
                    kicker, tr,
                    style=draft.TextStyle(size=args.kicker_size, bold=True, color=(0.43, 0.76, 1.0), align=1),
                    clip_settings=draft.ClipSettings(transform_y=args.kicker_y),
                ), "标题卡·眉标(参考)")
            script.add_segment(draft.TextSegment(
                text, tr,
                style=draft.TextStyle(size=max(8.0, min(30.0, round(args.caption_size * big_px / 42.0, 2))),
                                      bold=True, color=(1.0, 0.98, 0.94), align=1),
                clip_settings=draft.ClipSettings(transform_y=args.big_y),
            ), "标题卡·大字(参考)")
            if sub:
                script.add_segment(draft.TextSegment(
                    sub, tr,
                    style=draft.TextStyle(size=args.sub_size, bold=True, color=(1.0, 0.72, 0.35), align=1),
                    clip_settings=draft.ClipSettings(transform_y=args.sub_y),
                ), "标题卡·副标(参考)")
            punch_segments += 1

    # ---- 6. 保存
    script.save()
    # 标记文件（register 时仅识别本工具生成的草稿，禁止同名覆盖）
    (draft_dir / MARKER).write_text("generated by bishengyun-shortvideo-2/build_jianying_draft.py\n", encoding="utf-8")

    # 封面
    cover_dst = None
    if cover_src and cover_src.exists():
        cover_dst = draft_dir / "draft_cover.jpg"
        shutil.copy2(cover_src, cover_dst)

    # ---- 7. draft_meta_info.json
    draft_id = str(uuid.uuid4()).upper()
    now_us = int(time.time() * 1_000_000)
    mat_bytes = sum(p.stat().st_size for p in mdir.rglob("*") if p.is_file())
    meta_path = draft_dir / "draft_meta_info.json"
    try:
        meta = load_json(meta_path)
    except Exception:  # noqa: BLE001
        meta = {}
    meta.update({
        "draft_id": draft_id,
        "draft_name": name,
        "draft_fold_path": jy_path_str(draft_dir),
        "draft_root_path": jy_path_str(out_root),
        "draft_cover": jy_path_str(cover_dst) if cover_dst else "",
        "draft_timeline_materials_size": mat_bytes,
        "tm_draft_create": now_us,
        "tm_draft_modified": now_us,
        "tm_duration": int(round(dur * 1_000_000)),
    })
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")

    # ---- 8. 报告
    report = {
        "schema": "bishengyun-jianying-draft-v1",
        "name": name,
        "draft_dir": str(draft_dir),
        "draft_id": draft_id,
        "canvas": {"width": args.width, "height": args.height, "fps": args.fps},
        "duration_s": dur,
        "tracks": [_tinfo(tname, tr) for tname, tr in script.tracks.items()],
        "counts": {
            "main": 1, "broll": broll_segments, "captions": n_caps, "punch_cards": punch_segments,
            "sfx_segments": int("sfx" in mats), "bgm_segments": int(bool(bgm_src)),
        },
        "audio": {"bgm_volume": bgm_vol, "bgm_gain_db": args.bgm_gain_db,
                  "fade_in_s": args.bgm_fade_in, "fade_out_s": args.bgm_fade_out,
                  "sfx_volume": args.sfx_volume,
                  "note": "配乐未做侧链闪避（成片混音里用 sidechaincompress 压过）；在剪映里可用音量关键帧手动画。"},
        "materials_bytes": mat_bytes,
        "registered": None,
    }
    save(draft_dir/"draft_report.json",report)
    (out_root / "draft_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    return report


# --------------------------------------------------------------------------- register
def _rebase_text_file(p: Path, old: str, new: str):
    try:
        txt = p.read_text(encoding="utf-8")
    except Exception:  # noqa: BLE001
        return
    if old in txt:
        p.write_text(txt.replace(old, new), encoding="utf-8")


def register(args, report: dict) -> dict:
    """把草稿复制到剪映草稿目录，并在 root_meta_info.json 登记（原文件先备份）。"""
    src_dir = Path(report["draft_dir"]).resolve()
    jy_drafts = Path(args.jianying_drafts).resolve()
    if not jy_drafts.is_dir():
        die(f"剪映草稿目录不存在：{jy_drafts}")
    root_meta_path = Path(args.root_meta).resolve()
    if not root_meta_path.exists():
        die(f"找不到剪映草稿索引：{root_meta_path}")

    dst_dir=jy_drafts/safe_name(report["name"])
    require(not dst_dir.exists() and src_dir!=dst_dir,"已有同名草稿，请另存新版本")
    require((src_dir/MARKER).is_file(),"只登记本工具生成的工程")
    store0=load_json(root_meta_path).get("all_draft_store",[])
    require(not any(e.get("draft_name")==report["name"] or e.get("draft_id")==report["draft_id"] for e in store0),"已有登记记录，停止写入")
    shutil.copytree(src_dir, dst_dir)
    old_s, new_s = str(src_dir).replace("\\", "/"), str(dst_dir).replace("\\", "/")
    old_w, new_w = str(src_dir), str(dst_dir)
    for fn in ("draft_content.json", "draft_meta_info.json"):
        fp = dst_dir / fn
        _rebase_text_file(fp, old_s, new_s)
        _rebase_text_file(fp, old_s.replace("/", "\\\\"), new_s.replace("/", "\\\\"))

    # 备份索引
    ts = str(time.time_ns())
    bak = root_meta_path.with_name(f"root_meta_info.json.bak_{ts}")
    shutil.copy2(root_meta_path, bak)

    root_meta = load_json(root_meta_path)
    store = root_meta.get("all_draft_store", [])
    tmpl = dict(store[0]) if store else {}
    entry = {
        "cloud_draft_cover": False,
        "cloud_draft_sync": False,
        "draft_cloud_last_action_download": False,
        "draft_cloud_purchase_info": "",
        "draft_cloud_template_id": "",
        "draft_cloud_tutorial_info": "",
        "draft_cloud_videocut_purchase_info": "",
        "draft_cover": f"{new_s}/draft_cover.jpg" if (dst_dir / "draft_cover.jpg").exists() else "",
        "draft_fold_path": new_s,
        "draft_id": report["draft_id"],
        "draft_is_ai_shorts": False,
        "draft_is_cloud_temp_draft": False,
        "draft_is_infinite_canvas_draft": False,
        "draft_is_invisible": False,
        "draft_is_pippit_draft": False,
        "draft_is_web_article_video": False,
        "draft_json_file": f"{new_s}/draft_content.json",
        "draft_name": report["name"],
        "draft_new_version": "",
        "draft_root_path": str(jy_drafts),
        "draft_timeline_materials_size": report["materials_bytes"],
        "draft_type": "",
        "draft_web_article_video_enter_from": "",
        "pippit_avatar_url": "",
        "pippit_extra_info": "",
        "pippit_id": "",
        "pippit_user_name": "",
        "streaming_edit_draft_ready": True,
        "tm_draft_cloud_completed": "",
        "tm_draft_cloud_entry_id": -1,
        "tm_draft_cloud_modified": 0,
        "tm_draft_cloud_parent_entry_id": -1,
        "tm_draft_cloud_space_id": -1,
        "tm_draft_cloud_user_id": -1,
        "tm_draft_create": int(time.time() * 1_000_000),
        "tm_draft_modified": int(time.time() * 1_000_000),
        "tm_draft_removed": 0,
        "tm_duration": int(round(report["duration_s"] * 1_000_000)),
    }
    for k in tmpl:  # 保留模板里有、上面没覆盖的字段
        entry.setdefault(k, tmpl[k])
    require(not any(e.get("draft_id")==entry["draft_id"] or e.get("draft_name")==entry["draft_name"] for e in store),"草稿索引已变化，请重新检查")
    store.append(entry)
    root_meta["all_draft_store"] = store
    root_meta["draft_ids"] = len(store)
    if not root_meta.get("root_path"):
        root_meta["root_path"] = str(jy_drafts).replace("\\", "/")
    save(root_meta_path,root_meta)
    return {"draft_dir": str(dst_dir), "root_meta_backup": str(bak), "entries": len(store)}


# --------------------------------------------------------------------------- cli
def main(argv=None):
    ap = argparse.ArgumentParser(description="生成剪映草稿（明文）+ 可选注册到剪映草稿目录")
    ap.add_argument("--project", required=True, help="项目目录（含 edit/ preview/ assets/ final/）")
    ap.add_argument("--out-root", default=None, help="草稿输出根目录（默认 <project>/final/剪映草稿）")
    ap.add_argument("--name", required=True, help="草稿名（文件夹名）")
    ap.add_argument("--width", type=int, default=720)
    ap.add_argument("--height", type=int, default=1272)
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--duration", type=float, default=0.0, help="秒；缺省用 ffprobe 读主轨时长")
    ap.add_argument("--ffprobe", default="ffprobe")
    ap.add_argument("--main", default="edit/rough_cut_v3.mp4", help="主轨素材（相对 project）")
    ap.add_argument("--srt", default="edit/script-aligned.srt")
    ap.add_argument("--broll", default="preview/broll.json")
    ap.add_argument("--punch", default="preview/punch.json")
    ap.add_argument("--sfx-bus", default="final/audio/sfx_bus.wav")
    ap.add_argument("--sfx-volume", type=float, default=1.0)
    ap.add_argument("--bgm", default="")
    ap.add_argument("--bgm-gain-db", type=float, default=-19.0)
    ap.add_argument("--bgm-fade-in", type=float, default=1.5)
    ap.add_argument("--bgm-fade-out", type=float, default=3.0)
    ap.add_argument("--max-bgm-s", type=float, default=600.0)
    ap.add_argument("--cover", default="final/cover/cover_1080x1920.jpg")
    ap.add_argument("--caption-size", dest="caption_size", type=float, default=8.4)
    ap.add_argument("--caption-y", dest="caption_y", type=float, default=-0.78)
    ap.add_argument("--kicker-size", type=float, default=6.8)
    ap.add_argument("--sub-size", type=float, default=8.0)
    ap.add_argument("--kicker-y", type=float, default=0.92)
    ap.add_argument("--big-y", type=float, default=0.74)
    ap.add_argument("--sub-y", type=float, default=0.60)
    ap.add_argument("--register", action="store_true", help="复制到剪映草稿目录并登记 root_meta_info.json")
    ap.add_argument("--register-only", action="store_true", dest="register_only",
                    help="不重建草稿，只把已生成的 <out-root>/draft_report.json 注册到剪映（仅需标准库）")
    ap.add_argument("--jianying-drafts", default=r"D:/JianyingPro Drafts")
    ap.add_argument("--root-meta", default=r"C:/Users/Administrator/AppData/Local/JianyingPro/User Data/Projects/com.lveditor.draft/root_meta_info.json")
    args = ap.parse_args(argv)

    if args.register_only:
        out_root = Path(args.out_root).resolve() if args.out_root else (Path(args.project).resolve() / "final" / "剪映草稿")
        rp = out_root / safe_name(args.name) / "draft_report.json"
        if not rp.exists():
            die(f"找不到 {rp}，请先不带 --register-only 跑一次生成草稿")
        report = json.loads(rp.read_text(encoding="utf-8"))
        require(report["name"]==args.name,"请核对草稿名称")
        require(Path(report['draft_dir']).resolve()==rp.parent.resolve(),"迁移后请在新位置重新生成草稿")
        reg = register(args, report)
        report["registered"] = reg
        save(out_root/'draft_report.json',report)
        save(rp,report)
        save(Path(report["draft_dir"])/"draft_report.json",report)
        print("REGISTERED", json.dumps(reg, ensure_ascii=False))
        return 0

    report = build(args)
    if args.register:
        require(report["name"]==args.name,"请核对草稿名称")
        reg = register(args, report)
        report["registered"] = reg
        rp = Path(report["draft_dir"]).resolve().parent / "draft_report.json"
        save(rp,report)
        save(Path(report["draft_dir"])/"draft_report.json",report)

    print("JIANYING_DRAFT_OK")
    print(json.dumps({k: report[k] for k in ("name", "draft_dir", "duration_s", "counts", "materials_bytes")},
                     ensure_ascii=False))
    if report.get("registered"):
        print("REGISTERED", json.dumps(report["registered"], ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
