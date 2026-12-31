"""One entrypoint for local planning, style, preview, audio, verified rendering and packaging."""
from core import *
from build_official_preview import build,parse_srt
import argparse,sys,shutil,threading,time
from serve_range import Handler,ThreadingHTTPServer

def snapshot(p):
    build_info=read(p/'preview/build.json')
    require(inputs(p)==build_info['inputs'],'预览已过期，请重新构建')
    master=p/'edit/rough_cut_v3.mp4'
    audio=p/'final/audio/audio_mix.m4a'
    if audio.exists():
        report=read(audio.with_name('audio_report.json'))
        require(report.get('status')=='PASS' and report.get('sha256')==sha(audio) and report.get('master_sha256')==sha(master),'音轨未通过校验或已过期')
        require(report.get('timeline')==timeline_hash(p),'时间表已更新，请重做混音')
    return dict(version=build_info['version'],inputs=build_info['inputs'],master=sha(master),audio=sha(audio) if audio.exists() else None)

def brief_gate(p):
    ok,missing=brief_status(p)
    require(ok,'请先填写 preview/content_brief.json 五问，缺：'+','.join(missing))

def resolve_bgm(p, a):
    """Pick BGM: --no-bgm > --bgm path/name > style pack suggestion (from skill assets/audio)."""
    if a.no_bgm: return None, 0.0
    pack={}
    try:
        from style import load_pack
        pack=load_pack(p)
    except Exception: pass
    sug=(pack.get('bgm') or {})
    gain=a.bgm_gain_db if a.bgm_gain_db is not None else float(sug.get('gain_db',-19))
    if a.bgm:
        for cand in (Path(a.bgm) if Path(a.bgm).is_absolute() else p/a.bgm, ROOT/'assets/audio'/Path(a.bgm).name, ROOT/a.bgm):
            if Path(cand).is_file(): return Path(cand).resolve(), gain
        raise ValueError('找不到配乐文件 '+str(a.bgm))
    name=sug.get('suggest')
    if name and (ROOT/'assets/audio'/name).is_file(): return (ROOT/'assets/audio'/name), gain
    return None, gain

def audio(p,a):
    """Plan SFX (style-driven) -> synthesize sfx_bus.wav -> mix with voice (+ optional BGM)."""
    from build_sfx_plan import build as build_plan
    plan=build_plan(p)
    save(p/'preview/sfx.json',plan)
    adir=p/'final/audio'; adir.mkdir(parents=True,exist_ok=True)
    names=('audio_mix.m4a','audio_report.json','sfx_verify.json','sfx_bus.wav','sfx_bus_report.json')
    existing=[adir/n for n in names if (adir/n).exists()]
    if existing:
        require(a.replace,'已存在音轨文件；请先另存旧版，或加 --replace（移到 final/audio/_bak_<ts>/）')
        bak=adir/('_bak_'+time.strftime('%Y%m%d_%H%M%S'))
        bak.mkdir(parents=True,exist_ok=True)
        for f in existing: shutil.move(str(f),str(bak/f.name))
        print('[backup] 旧音轨已移到',bak)
    subprocess.run([sys.executable,str(ROOT/'scripts/sfx_synth.py'),'--project',str(p),
                    '--out','final/audio/sfx_bus.wav','--report','final/audio/sfx_bus_report.json'],check=True)
    bgm,gain=resolve_bgm(p,a)
    args=[sys.executable,str(ROOT/'scripts/make_audio.py'),'--project',str(p),'--sfx-bus','final/audio/sfx_bus.wav','--bgm-gain-db',str(gain),
          '--voice-master',getattr(a,'voice_master','soft'),'--target-lufs',str(getattr(a,'target_lufs',-16.0))]
    if bgm: args+=['--bgm',str(bgm)]
    subprocess.run(args,check=True)
    print('audio      : style=%s events=%s bgm=%s gain=%s'%(plan.get('style_id'),plan.get('count'),bgm.name if bgm else 'none',gain))

def audit_gate(p,a=None,raise_on_fail=True):
    """3.8.0: 口播审计（能量人声 vs 字幕）—— 漏识别/重复句/错位在这里拦。"""
    from asr_audit import audit as audit_run, summary as audit_summary
    rec=audit_run(p/'edit/rough_cut_v3.mp4', p/'edit/script-aligned.srt', p/'edit/word-timeline.json',
                  p/'edit/lines.txt', json_out=p/'qa/asr_audit.json')
    print('audit      : '+audit_summary(rec))
    for x in rec['issues']:
        print('  [%s] %-19s %6.2f–%6.2fs  %s'%(x['severity'],x['type'],x.get('start',0.0),x.get('end',0.0),x.get('detail','')))
    if rec['status']!='PASS' and raise_on_fail and not getattr(a,'allow_audit_issues',False):
        bad=[x for x in rec['issues'] if x['severity']=='error']
        require(False,'口播审计未通过（'+'；'.join('%s %.2f–%.2fs'%(x['type'],x.get('start',0.0),x.get('end',0.0)) for x in bad[:4])
                +'）。先改字幕/粗剪（漏听可重跑 transcribe，重复句剪掉），确认无误再加 --allow-audit-issues')
    return rec

def render(p,a):
    brief_gate(p)
    snap=snapshot(p)
    audit_gate(p,a)
    if (p/'preview/takeover.json').exists() and read(p/'preview/takeover.json')['nodes']:
        import cv2
        require(Path(cv2.data.haarcascades+'haarcascade_frontalface_default.xml').is_file(),'请安装 OpenCV 4.x 的正脸模型')
    if a.reviewed:
        save(p/'qa/review.json',snap)
    require(read(p/'qa/review.json',{})==snap,'请先核对当前预览，确认后使用 --reviewed')
    ver=safe_name(a.name)
    final=p/'final'/(ver+'.mp4')
    master=p/'edit/rough_cut_v3.mp4'
    server=listen(p,0)
    try:
        threading.Thread(target=server.serve_forever,daemon=True).start()
        args=[sys.executable,str(ROOT/'scripts/render_parallel.py'),'--url',f'http://127.0.0.1:{server.server_port}/preview/index.html?hi=1','--build-id',snap['version'],'--workers',str(a.workers),'--master',str(master),'--out',str(final)]
        for config in ('takeover','broll'):
            path=p/'preview'/(config+'.json')
            if path.is_file():args.extend(['--'+config+'-config',str(path)])
        if snap['audio']: args.extend(['--audio',str(p/'final/audio/audio_mix.m4a')])
        if a.skip_disk_check: args.append('--skip-disk-check')
        subprocess.run(args,check=True)
    finally:
        server.shutdown()
        server.server_close()
    require(snapshot(p)==snap,'渲染中工程已改变')
    save(p/'final'/(ver+'_seg')/'approved.json',snap)


def cut_noise(p, a):
    """3.8.1: 剪除复核确认的咳嗽/清嗓/口误区间（母版秒），重排字幕与词轴。"""
    from tighten import tighten, parse_protect, remap_time
    import json as _json
    master=p/'edit/rough_cut_v3.mp4'
    drop=parse_protect(a.ranges)
    require(drop,'请用 --ranges "15.42-15.59,..." 给出要剪掉的区间（母版秒）')
    srt=p/'edit/script-aligned.srt'; tsrt=p/'edit/_cut_noise.srt'; tmp=p/'edit/_cut_noise.mp4'
    for f in (tsrt,tmp):
        if f.exists(): f.unlink()
    rec=tighten(master,tmp,srt=srt,srt_out=tsrt,max_pause=0.0,keep=0.0,drop=drop)
    if not rec['removed']:
        print('cut-noise  : 没有可剪区间（超出时长？）'); return
    shutil.move(str(tmp),str(master)); shutil.move(str(tsrt),str(srt))
    wt=p/'edit/word-timeline.json'
    nwords=None
    if wt.is_file():
        wd=_json.loads(wt.read_text(encoding='utf-8'))
        rows=wd['words'] if isinstance(wd,dict) else wd
        out=[]
        for w in rows:
            x,y=round(1000*remap_time(w['startMs']/1000,rec['kept'])),round(1000*remap_time(w['endMs']/1000,rec['kept']))
            if y>x: out.append(dict(w,startMs=x,endMs=y))
        wt.write_text(_json.dumps({'words':out},ensure_ascii=False,indent=2),encoding='utf-8'); nwords=len(out)
    prep=read(p/'edit/prep.json',{})
    cuts=prep.setdefault('noise_cuts',[])
    cuts.extend([[round(float(a),3),round(float(b),3)] for a,b in drop])
    prep['noise_cut_at']=time.strftime('%Y-%m-%d %H:%M:%S'); save(p/'edit/prep.json',prep)
    save(p/'qa/noise_cuts.json',dict(version='bishengyun-noise-cuts-v1',ranges=cuts,
         before_s=rec['before_s'],after_s=rec['after_s'],removed=rec['removed'],words=nwords))
    print(f"cut-noise  : {rec['before_s']:.2f}s → {rec['after_s']:.2f}s（剪掉 {rec['saved_s']:.2f}s，{len(drop)} 处）"
          + (f"，词轴重排 {nwords} 字" if nwords else ""))
    print('下一步     : studio.py build → audio --replace → render --reviewed（预览与已核对快照已失效）')

def noise_gate(p, media=None, sheet=True, quiet=False):
    """3.8.1: 咳嗽/清嗓候选清单（声学口径，含复核联系表）。只报告不剪 —— 声学候选里混着 x/sh/j 声母，
    必须看 qa/noise_sheet.jpg 连续帧（手捂嘴/闭眼/低头）复核，确认后用 studio cut-noise --ranges 剪。"""
    from noise_events import detect, describe, make_sheet
    import transcribe as t
    media=media or (p/'edit/rough_cut_v3.mp4')
    x=t.audio(media)
    rec=detect(x)
    rec['version']='bishengyun-noise-events-v1'; rec['media']=str(media)
    save(p/'qa/noise_events.json',rec)
    ev=sorted(rec['events'],key=lambda e:e['start'])
    if not quiet:
        print(f"noise      : 咳嗽/清嗓候选 {len(ev)} 处（声学口径，需复核）")
        for e in ev[:8]:
            print('  '+describe(e))
        if len(ev)>8: print(f'  …其余 {len(ev)-8} 处见 qa/noise_events.json')
    if sheet and ev:
        sp=make_sheet(media,ev,p/'qa/noise_sheet.jpg')
        if sp and not quiet: print('             复核联系表 qa/noise_sheet.jpg（每处前/中/后 3 帧；手捂嘴=咳嗽）')
    return rec

def listen(p,port):
    Handler.root=str(p)
    Handler.quiet=True
    return ThreadingHTTPServer(('127.0.0.1',port),Handler)

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('action',choices=['init','plan','build','preview','audio','render','export','gaps','avcheck','audit','transcribe','cut-noise','noise'])
    ap.add_argument('--project',type=Path,default=Path('.'))
    ap.add_argument('--source',type=Path)
    ap.add_argument('--srt',type=Path)
    ap.add_argument('--words',type=Path)
    ap.add_argument('--style',default=None,help='手动指定风格 id（默认按历史轮换，见 style.py --list）')
    ap.add_argument('--history',action='append',default=[],help='历史工程目录或父目录，用于挑选与上期不同的风格')
    ap.add_argument('--bgm',default=None,help='配乐文件（工程内相对路径 / 绝对路径 / 技能 assets/audio 文件名）')
    ap.add_argument('--no-bgm',action='store_true',help='不混配乐，只保留人声+音效')
    ap.add_argument('--bgm-gain-db',type=float,default=None)
    ap.add_argument('--replace',action='store_true',help='audio：把旧音轨移到 final/audio/_bak_<ts>/ 后重做')
    ap.add_argument('--reviewed',action='store_true')
    ap.add_argument('--skip-disk-check',action='store_true',help='render：跳过 1GB 磁盘下限预检（磁盘紧张但确认空间够时用）')
    ap.add_argument('--beauty',type=float,default=0.55,help='init：人脸美颜强度（默认 0.55，0=关闭）')
    ap.add_argument('--no-approx-words',action='store_true',help='init：没有 --words 时也不要生成近似词轴（默认会生成，用于接管 reveal）')
    ap.add_argument('--max-pause',type=float,default=None,help='init：超过该秒数的停顿压短（不填按 --gap-policy：tight 0.38 / natural 1.0 / off 不压）')
    ap.add_argument('--keep-pause',type=float,default=None,help='init：压缩后保留的停顿秒数（tight 0.28 / natural 0.42）')
    ap.add_argument('--gap-policy',choices=['tight','natural','off'],default='tight',
                    help='init：停顿策略；tight=凡 >0.38s 压到 0.28s（旧默认）；natural=只压 ≥1.0s 的到 0.42s，自然停顿与包袱气口保留（koubou 规则）；off=不压')
    ap.add_argument('--protect',default=None,help='init：保护这些时间段不压停顿（源视频秒，如 "12.3,45.6-47.0"）')
    ap.add_argument('--voice-master',choices=['soft','off'],default='soft',help='audio：人声母带链（soft=EQ+两级压缩+去齿音，默认；off=原声）')
    ap.add_argument('--target-lufs',type=float,default=-16.0,help='audio：成片混音响度目标（默认 -16；0=不做线性归一）')
    ap.add_argument('--workers',default=4,type=int)
    ap.add_argument('--allow-audit-issues',action='store_true',help='render：口播审计有 error 也放行（默认拦截：漏识别语音/重复字幕）')
    ap.add_argument('--ranges',default=None,help='cut-noise：要剪掉的区间（母版秒），如 "15.42-15.59,32.10-32.28"')
    ap.add_argument('--asr-model',default='auto',help='transcribe：faster-whisper 模型目录（默认 auto 自动挑本机最大的多语种模型）')
    ap.add_argument('--glossary',default=None,help='transcribe：术语/台词文件（默认取工程 edit/lines.txt）')
    ap.add_argument('--port',default=0,type=int)
    ap.add_argument('--name',default='毕昇云_v31')
    ap.add_argument('--zip',type=Path)
    a=ap.parse_args()
    p=a.project.resolve()
    if a.action=='init':
        require(a.source and a.source.is_file() and a.srt and a.srt.is_file(),'需要 --source 与匹配的 --srt')
        require(not any((p/f).exists() for f in ('MOTION_PLAN.json','CONTENT_LOGIC.json','preview/punch.json','preview/takeover.json','preview/broll.json')),"已有计划，请用 build 或新建工程")
        require(parse_srt(a.srt),"未读取到字幕")
        if a.words:require(a.words.is_file(),"找不到词轴")
        dest=p/'edit/rough_cut_v3.mp4'
        require(not dest.exists() and not (p/'edit/script-aligned.srt').exists(),'请使用新工程')
        for d in ['edit','preview','qa','final','assets']: (p/d).mkdir(parents=True,exist_ok=True)
        v=probe(a.source)['video']
        require('audio' in probe(a.source),'请提供含原声的母版')
        src,srt,prep=a.source,a.srt,{}
        words=p/'edit/word-timeline.json'
        if a.words and a.words.resolve()!=words and words.exists(): require(False,'已存在词轴')
        # ---- 3.2.0: 压缩长停顿（默认开；--max-pause 0 / --gap-policy off 关闭），并重排 SRT/词轴 ----
        mp,kp={'tight':(0.38,0.28),'natural':(1.0,0.42),'off':(0.0,0.0)}[a.gap_policy]
        if a.max_pause is not None: mp=a.max_pause
        if a.keep_pause is not None: kp=a.keep_pause
        if mp and mp>0:
            from tighten import tighten, parse_protect
            tm=p/'edit/_prep_tight.mp4'; ts=p/'edit/_prep_tight.srt'
            pro=parse_protect(a.protect)
            trec=tighten(src,tm,srt=srt,srt_out=ts,max_pause=mp,keep=kp,protect=pro)
            prep['tighten']={k:trec[k] for k in ('before_s','after_s','saved_s','max_pause_s','keep_s','cues','protected_skipped')}
            prep['tighten']['policy']=a.gap_policy; prep['tighten']['protect']=pro
            print(f"tighten    : {trec['before_s']:.2f}s → {trec['after_s']:.2f}s（压掉 {trec['saved_s']:.2f}s，{len(trec['removed'])} 处，策略 {a.gap_policy}）"
                  + (f"，保护跳过 {trec.get('protected_skipped',0)} 处" if trec.get('protected_skipped') else ""))
            if trec['removed']:
                src,srt=tm,ts
                if a.words:
                    from tighten import remap_time
                    import json as _json
                    wd=_json.loads(a.words.read_text(encoding='utf-8'))
                    rows=wd['words'] if isinstance(wd,dict) else wd
                    out=[]
                    for w in rows:
                        x,y=round(1000*remap_time(w['startMs']/1000,trec['kept'])),round(1000*remap_time(w['endMs']/1000,trec['kept']))
                        if y>x: out.append(dict(w,startMs=x,endMs=y))
                    words.parent.mkdir(parents=True,exist_ok=True)
                    words.write_text(_json.dumps({'words':out},ensure_ascii=False,indent=2),encoding='utf-8')
                    prep['tighten']['words']=len(out)
            else:
                tm.unlink(missing_ok=True); ts.unlink(missing_ok=True)
        # ---- 3.2.0: 人脸美颜（默认开 0.55；--beauty 0 关闭） ----
        if a.beauty and a.beauty>0:
            try:
                from beauty import beauty as run_beauty
                bm=p/'edit/_prep_beauty.mp4'
                brec=run_beauty(src,bm,a.beauty,16)
                prep['beauty']={k:brec[k] for k in ('strength','frames','face_frames','face_ratio')}
                old=src; src=bm
                if old.name.startswith('_prep_tight'): old.unlink(missing_ok=True)
                print(f"beauty     : strength={a.beauty} face_ratio={brec['face_ratio']} frames={brec['frames']}")
            except Exception as exc:
                print(f"[warn] 美颜跳过：{exc}")
        if (v['width'],v['height'],v['avg_frame_rate'],v['r_frame_rate'],v['codec_name'])==(720,1272,'30/1','30/1','h264') and src.suffix.lower()=='.mp4' and not v.get('side_data_list'):
            shutil.copy2(src,dest)
        else:
            subprocess.run(['ffmpeg','-v','error','-n','-i',str(src),'-map','0:v:0','-map','0:a:0','-vf','fps=30,scale=720:1272:force_original_aspect_ratio=decrease,pad=720:1272:(ow-iw)/2:(oh-ih)/2,setsar=1','-c:v','libx264','-pix_fmt','yuv420p','-crf','17','-c:a','aac','-b:a','192k',str(dest)],check=True)
        if src.name.startswith('_prep_'): src.unlink(missing_ok=True)
        shutil.copyfile(srt,p/'edit/script-aligned.srt')
        if srt.name.startswith('_prep_'): srt.unlink(missing_ok=True)
        if a.words and a.words.resolve()!=words and not words.exists():
            shutil.copyfile(a.words,words)
        if not words.exists() and not a.no_approx_words:
            from approx_words import write_approx_words
            _wi=write_approx_words(p/'edit/script-aligned.srt',words)
            print(f"words      : 近似词轴 {_wi['chars']} 字（按字幕字符宽度比例，synthetic，仅供接管 reveal/句尾判断）")
        if prep:
            prep['at']=time.strftime('%Y-%m-%d %H:%M:%S'); save(p/'edit/prep.json',prep)
        if not (p/'brand.json').exists():shutil.copyfile(ROOT/'templates/brand.json',p/'brand.json')
        try:
            from gaps import run as gaps_run
            _wt=p/'edit/word-timeline.json'
            grec=gaps_run(dest,_wt if _wt.is_file() else None,1.0,p/'qa/gaps.json',quiet=True)
            _long=max([g['dur'] for g in grec['gaps']],default=0.0)
            print(f"gaps       : ≥1s 空档 {grec['count']} 处（最长 {_long:.2f}s；口径 {grec['method']}，明细 qa/gaps.json）"
                  + (f"；其中 {grec['speech_like_count']} 处空档里有人声，疑似漏识别/没剪掉的重复句" if grec.get('speech_like_count') else ""))
        except Exception as exc:
            print(f"[warn] 空档报告跳过：{exc}")
        try:
            from asr_audit import audit as audit_run, summary as audit_summary
            _wt=p/'edit/word-timeline.json'
            _rec=audit_run(dest,p/'edit/script-aligned.srt',_wt if _wt.is_file() else None,
                           p/'edit/lines.txt',json_out=p/'qa/asr_audit.json')
            print('audit      : '+audit_summary(_rec))
            for x in _rec['issues'][:6]:
                print(f"  [{x['severity']}] {x['type']:<19} {x.get('start',0.0):6.2f}–{x.get('end',0.0):6.2f}s  {x.get('detail','')}")
        except Exception as exc:
            print(f"[warn] 口播审计跳过：{exc}")
        try:
            noise_gate(p)
        except Exception as exc:
            print(f"[warn] 杂声候选跳过：{exc}")
    if a.action in ('init','plan'):
        from planner import plan
        rec=plan(p,style_id=a.style,history=a.history)
        print(f'style      : {rec["style_id"]} ({rec["name"]}) by {rec["chosen_by"]} — {rec["reason"]}')
    if a.action in ('init','plan','build','preview'):
        build(p)
    if a.action=='preview':
        import webbrowser
        ok,missing=brief_status(p)
        if not ok: print('[warn] content_brief 五问未填完（'+','.join(missing)+'）：可以看预览，但 render 会被拒绝',flush=True)
        with listen(p,a.port) as srv:
            url=f'http://127.0.0.1:{srv.server_port}/preview/index.html'
            if (p/'final/audio/audio_mix.m4a').exists():
                snapshot(p)
                temp=p/'preview'/'mix_preview.mp4'
                require(not temp.exists(),"临时预览文件已存在")
                subprocess.run(['ffmpeg','-v','error','-n','-i',str(p/'edit/rough_cut_v3.mp4'),'-i',str(p/'final/audio/audio_mix.m4a'),'-map','0:v:0','-map','1:a:0','-c','copy',str(temp)],check=True)
                import atexit
                atexit.register(temp.unlink,missing_ok=True)
                url+='?media=mix_preview.mp4'
            print(url,flush=True)
            webbrowser.open(url)
            srv.serve_forever()
    if a.action=='audio':audio(p,a)
    if a.action=='render':render(p,a)
    if a.action=='gaps':
        from gaps import run as gaps_run
        _wt=p/'edit/word-timeline.json'
        gaps_run(p/'edit/rough_cut_v3.mp4',_wt if _wt.is_file() else None,1.0,p/'qa/gaps.json')
    if a.action=='cut-noise':cut_noise(p,a)
    if a.action=='noise':noise_gate(p)
    if a.action=='audit':
        rec=audit_gate(p,a,raise_on_fail=False)
        if rec['status']!='PASS': sys.exit(2)
    if a.action=='transcribe':
        require(a.source and a.source.is_file(),'transcribe 需要 --source 原片')
        cmd=[sys.executable,str(ROOT/'scripts/transcribe.py'),str(p),str(a.source),'--model',a.asr_model]
        if a.glossary: cmd+=['--glossary',a.glossary]
        subprocess.run(cmd,check=True)
    if a.action=='avcheck':
        ver=safe_name(a.name)
        final=p/'final'/(ver+'.mp4')
        subprocess.run([sys.executable,str(ROOT/'scripts/avcheck.py'),'--out',str(final),
                        '--master',str(p/'edit/rough_cut_v3.mp4'),'--json',str(p/'qa/avcheck.json')],check=True)
    if a.action=='export':
        ver=safe_name(a.name)
        subprocess.run([sys.executable,str(ROOT/'scripts/export_project.py'),'--project',str(p),'--final','final/'+ver+'.mp4','--out-zip',str(a.zip or p/'final'/(ver+'_工程.zip'))],check=True)

if __name__=='__main__':
    try:main()
    except (ValueError,KeyError,OSError,subprocess.CalledProcessError) as exc:sys.exit('未完成 '+str(exc))
