"""Validate actual outputs, then publish a new portable archive, never overwrite."""
from core import *
from studio import snapshot
import argparse, shutil, zipfile, sys, time


def verify(p, final):
    require(final.parent == p / 'final' and final.suffix.lower() == '.mp4', '只导出工程 final 下的成片')
    folder = final.parent / (final.stem + '_seg')
    rep = read(folder / 'render_report.json')
    require(rep.get('status') == 'PASS' and not rep.get('issues'), '缺少通过的正式质检报告')
    review = read(folder / 'approved.json')
    require(review == snapshot(p) and rep['build_id'] == review['version'], '工程与本次渲染不匹配')
    require(sha(final) == rep['final_sha256'] and rep['master_sha256'] == review['master'], '母版或成片已经变化')
    require(rep['audio_sha256'] == (review['audio'] or review['master']), '成片音源与预览不符')
    streams = probe(final)
    n = int(streams['video']['nb_read_packets'])
    packets = int(streams['audio']['nb_read_packets'])
    require(n == rep['total_frames'] == rep['final_frames'] == rep['footage_match']['frames'], '成片帧数错误')
    require(packets == rep['audio_source_packets'], '成片音轨包数错误')
    tk, br, pu = cfg(p)
    require(set(tk['nodes']) == {w['node_id'] for w in rep.get('takeover_pip', []) if w.get('ok')}, '接管检查不完整')
    require(len(br['items']) == len(rep.get('broll_windows', [])), '素材窗口未检查')
    return dict(version='3.8.1', file=final.name, style_id=read(p / 'preview/style.json', {}).get('style_id', ''),
                frames=n, duration_s=float(streams['video']['duration']),
                audio_packets=packets, final_sha256=sha(final), master_sha256=review['master'],
                footage_match_rate=rep['footage_match']['match_rate'], takeover=rep.get('takeover_pip', []),
                motion_nodes=len(read(p / 'MOTION_PLAN.json')['nodes']), punch_n=len(pu.get('punch', [])),
                emph_n=len(pu.get('emphasis', [])), broll=br['items'], status='PASS')


def export(p, final, out, name=None):
    require(out.suffix.lower() == '.zip' and not out.exists(), '请使用新 ZIP 名称，已有文件不会覆盖')
    info = verify(p, final)
    name = safe_name(name or out.stem)
    out.parent.mkdir(exist_ok=True, parents=True)
    tmp = Path(tempfile.mkdtemp(dir=out.parent, prefix='bsy-'))
    try:
        base = Path(tmp) / name
        eng = base / '02_工程'

        def add(src, dst):
            dst.parent.mkdir(exist_ok=True, parents=True)
            shutil.copy2(src, dst)

        add(final, base / '01_成片' / final.name)
        for f in ['MOTION_PLAN.json', 'brand.json', 'CONTENT_LOGIC.json', 'DESIGN.md', 'edit/rough_cut_v3.mp4',
                  'edit/script-aligned.srt', 'edit/word-timeline.json', 'edit/rough_cut_v3_edl.json',
                  'edit/rough-cut-edl.json', 'preview/index.html', 'preview/build.json', 'preview/takeover.json',
                  'preview/broll.json', 'preview/punch.json', 'preview/sfx.json', 'preview/style.json',
                  'preview/content_brief.json', 'edit/prep.json', 'qa/ip_guard.json', 'qa/episode_diff.json', 'qa/episode_history.json', 'qa/review.json', 'qa/asr_audit.json', 'qa/gaps.json', 'edit/asr_report.json', 'qa/noise_events.json', 'qa/noise_cuts.json', 'qa/noise_sheet.jpg',
                  'assets/CREDITS.md']:
            if (p / f).is_file():
                add(p / f, eng / f)
        for x in info['broll']:
            add(local(p / 'preview', x['img']), local(eng / 'preview', x['img']))
        for f in ('render_report.json', 'approved.json'):
            add(final.parent / (final.stem + '_seg') / f, eng / 'qa' / f)
        for sub in ['scripts', 'templates', 'runtime', 'models', 'references', 'assets/sfxkit']:
            shutil.copytree(ROOT / sub, eng / sub, ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
        for f in ['requirements.txt', 'SKILL.md', '运行.bat', 'NOTICE-hyperframes.md', 'NOTICE-opus-motion.md', 'NOTICE-koubou.md', 'NOTICE-sfx-kit.md']:
            if (ROOT / f).is_file():
                add(ROOT / f, eng / f)
        add(ROOT / 'runtime/gsap.min.js', eng / 'preview/runtime/gsap.min.js')
        for f in ('audio_mix.m4a', 'sfx_bus.wav', 'sfx_bus_report.json', 'audio_report.json', 'sfx_verify.json'):
            if (p / 'final/audio' / f).is_file():
                add(p / 'final/audio' / f, eng / 'final/audio' / f)
        for f in ('frame.jpg', 'cover_1080x1920.jpg', 'cover_1080x1920.png', 'cover_1080x1440.jpg', 'cover.html', 'cover.json'):
            if (p / 'final/cover' / f).is_file():
                add(p / 'final/cover' / f, base / '04_封面' / f)
        draft = read(p / 'final/剪映草稿/draft_report.json', {})
        if draft:
            key = safe_name(draft['name'])
            src = p / 'final/剪映草稿' / key
            require((src / 'draft_content.json').is_file() and (src / '.wb_generated').is_file(), '草稿目录不完整')
            shutil.copytree(src, base / '05_剪映草稿' / key)
            info['draft'] = dict(name=key, registered_on_source=bool(draft.get('registered')))
        if not (eng / 'assets/CREDITS.md').exists() and info['broll']:
            (eng / 'assets').mkdir(exist_ok=True)
            (eng / 'assets/CREDITS.md').write_text("\n".join(x['credit'] for x in info['broll']), encoding='utf8')
        save(eng / 'project.json', info)
        require(snapshot(eng) == snapshot(p), '归档前后工程数据不符')
        require(sha(base / '01_成片' / final.name) == info['final_sha256'], '成片复制校验失败')
        text = f"""# 毕昇云 · {final.stem}

成片共 {info['frames']} 帧，音轨 {info['audio_packets']} 包。已通过渲染检查。可修改部分在 02_工程，包含剪后母版、时间轴、预览页面和重建工具。

在 02_工程 运行 运行.bat preview 或 python scripts/studio.py preview。修改 MOTION_PLAN.json、字幕或 preview 下的配置后重新预览。若使用独立混音，先更新混音或另存并移走旧 audio_mix.m4a 恢复原声。确认本版后运行 运行.bat render --reviewed --name 新版名称。具体步骤见 SKILL.md。

混音及音效总线如有均位于 02_工程/final/audio。可选封面位于 04_封面。剪映参考草稿只提供基础轨道，复杂动画以网页工程为准。换机时应从 02_工程 重新生成草稿，不依赖旧绝对路径。未自动登记到本机剪映。"""
        for label, command in [('start_preview', 'preview'), ('rebuild', 'build')]:
            bat = '@echo off\nchcp 65001 >nul\ncd /d "%~dp0"\ncall "运行.bat" ' + command + ' --project "%cd%"\n'
            if label == 'rebuild':
                bat += 'if errorlevel 1 exit /b 1\necho 已重建预览，确认后请运行 运行.bat render --reviewed --name 新版本名\npause\n'
            (eng / (label + '.bat')).write_text(bat, encoding='utf8')
        if (eng / 'final/audio').exists():
            shutil.copytree(eng / 'final/audio', base / '03_音轨')
        (base / '工程说明.md').write_text(text, encoding='utf8')
        target = Path(tmp) / 'release.zip'
        with zipfile.ZipFile(target, 'x', zipfile.ZIP_DEFLATED, compresslevel=4) as z:
            for file in sorted(base.rglob('*')):
                if file.is_file():
                    z.write(file, file.relative_to(tmp).as_posix(),
                            compress_type=zipfile.ZIP_STORED if file.suffix in ('.mp4', '.jpg', '.m4a') else zipfile.ZIP_DEFLATED)
        with zipfile.ZipFile(target) as z:
            require(z.testzip() is None, '压缩包校验失败')
        with target.open('rb') as src, out.open('xb') as dst:
            shutil.copyfileobj(src, dst)
        print('EXPORT_PROJECT_OK', out)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    for k in ['project', 'final', 'out-zip']:
        ap.add_argument('--' + k, type=Path, required=True)
    ap.add_argument('--name')
    a = ap.parse_args()
    try:
        export(a.project.resolve(), (a.project / a.final).resolve(), a.out_zip.resolve(), a.name)
    except (ValueError, KeyError, OSError) as exc:
        sys.exit('未导出 ' + str(exc))
