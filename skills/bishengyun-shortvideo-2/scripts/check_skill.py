"""Check the release plus runtime contracts without touching an existing project."""
from core import *
import sys,shutil,argparse,json
def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--integration',action='store_true',help='另用临时测试图验证黑屏及冻结拦截')
    ap.add_argument('--json',action='store_true')
    a=ap.parse_args()
    tests=[]
    def check(test,msg):
        require(test,msg)
        tests.append(msg)
    files=['SKILL.md','运行.bat','requirements.txt','NOTICE-hyperframes.md','NOTICE-opus-motion.md','runtime/gsap.min.js','templates/brand.json','templates/format.v5.json','templates/takeover.template.json','templates/styles.json','templates/content_brief.template.json','references/07-style-variation.md','references/08-source-guard-beauty.md','references/09-cream-editorial.md','references/10-opus-motions.md','models/mobilenetv2-12.onnx','models/synset.txt']
    files+=['scripts/'+n+'.py' for n in 'asset_fetch asset_scan build_jianying_draft build_official_preview build_sfx_plan check_episode_diff check_skill core export_project ip_guard make_audio make_cover planner quality render_parallel rough serve_range stock studio transcribe vision style sfx_synth tighten beauty approx_words gaps subs_align avcheck sfxkit asr_audit noise_events own_assets'.split()]
    check(all((ROOT/f).is_file() for f in files),'文件清单')
    check('3.8.4' in (ROOT/'SKILL.md').read_text(encoding='utf8') and read(ROOT/'templates/format.v5.json')['skill_version']=='3.8.4','版本一致')
    for f in ROOT.glob('templates/*.json'):read(f)
    check(read(ROOT/'templates/brand.json')['badge_num']=='320+','品牌资料与模板')
    scripts=ROOT/'scripts'
    for f in scripts.glob('*.py'):
        compile(f.read_text(encoding='utf8'),str(f),'exec')
        if 'ArgumentParser(' in f.read_text(encoding='utf8'):
            subprocess.run([sys.executable,'-B',str(f),'--help'],capture_output=True,check=True,timeout=20)
    check(True,'Python 语法与命令参数')
    subprocess.run(['node','--check',str(scripts/'render_segments.mjs')],check=True)
    check(subprocess.check_output(['node','-p','typeof WebSocket']).strip()==b'function','Node 与 WebSocket')
    check(all(shutil.which(k) for k in ('ffmpeg','ffprobe')),'FFmpeg')
    from make_cover import find_edge
    check(find_edge() or os.environ.get('BSY_BROWSER'),'浏览器')
    from vision import Vision
    model=Vision()
    check(len(model.labels)==1000,'本地识图模型')
    import cv2
    check(not cv2.CascadeClassifier(cv2.data.haarcascades+'haarcascade_frontalface_default.xml').empty(),'人脸模型')
    from planner import detect_board
    caps=[dict(text=t,start=i*2,end=i*2+1.9) for i,t in enumerate(['四大类','第一类门店','第二类学校','第三类企业','第四类个人'])]
    words=[dict(text=c['text'],startMs=c['start']*1000) for c in caps]
    check(detect_board(caps,0,words)[1]['layout']=='grid' and not detect_board(caps[:2],0,words) and not detect_board(caps,0,[]),'完整与不完整列举分流')
    merged=[caps[0],dict(text="第一类门店，第二类学校，第三类企业，第四类个人",start=2,end=10)]
    check(len(detect_board(merged,0,words)[1]['items'])==4,'一句话连续列举四项')
    # ---- 3.1.0: style packs ----
    from style import load_styles, by_id, choose as choose_style
    styles=load_styles()
    check(len(styles)>=6 and len({s['id'] for s in styles})==len(styles),'风格包 ≥6 且 id 唯一')
    limits={'grid':(2,4),'rows':(2,5),'deck':(3,3),'orbit':(3,5),'terminal':(2,3),'poster':(2,3)}
    ok_layouts=True
    for s in styles:
        for n in (2,3,4,5):
            lay=s['takeover']['layouts'].get(str(n)) or s['takeover']['layouts'].get(n)
            if not (lay in limits and limits[lay][0]<=n<=limits[lay][1]): ok_layouts=False
    check(ok_layouts,'风格包接管版式在合法条数内')
    from check_episode_diff import compare as cmp_fp,features,fingerprint,DIFF_DIMS
    from core import safe_name,brief_status,brief_ok
    from planner import plan as auto_plan
    for val in ("..","D:/draft","a/b"):
        try:safe_name(val)
        except ValueError:pass
        else:raise AssertionError("目录名称未拦截")
    check(True,"拒绝多层草稿名称")
    check(cmp_fp({'opening':'真人'},{})['status']=='基线不足','空白历史')
    from build_sfx_plan import build
    from render_parallel import _load_plan_windows,footage_match
    from quality import black_runs,compare_pip
    from export_project import export
    with tempfile.TemporaryDirectory() as tmp:
        p=Path(tmp)
        save(p/'MOTION_PLAN.json',dict(timeline_duration=65,nodes=[dict(node_id='motion-001',recipe_id='impact-pop',start=0,end=4)]))
        save(p/'preview/punch.json',dict(punch=[dict(id='punch-00',type='bigtext',start=0,end=2.34)]))
        ev=build(p)['events']
        check(len(ev)==1 and ev[0]['kind']=='slam','开头不误触收尾或隐藏卡片')
        save(p/'preview/takeover.json',{'nodes':{'invalid':{}}})
        try:_load_plan_windows(p/'preview/takeover.json',30)
        except ValueError:check(True,'错误节点被拒绝')
        else:raise AssertionError('未拦截错误节点')
        target=p/'old.zip'
        target.write_bytes(b'keep')
        try:export(p,p/'missing.mp4',target)
        except ValueError:check(target.read_bytes()==b'keep','同名文件保留')
        else:raise AssertionError('允许覆盖')

        # ---- style rotation (never the same as the previous episode) ----
        for name in ('ep01','ep02','ep03','ep04'):
            (p/name/'preview').mkdir(parents=True)
        r1=choose_style(p/'ep01',history=[])
        r2=choose_style(p/'ep02',history=[p/'ep01'])
        r3=choose_style(p/'ep03',history=[p/'ep02',p/'ep01'])
        check(r2['style_id']!=r1['style_id'] and r3['style_id']!=r2['style_id'],'相邻两期风格自动错开')
        r4=choose_style(p/'ep04',history=[p/'ep01'],requested=r1['style_id'])
        check(r4['style_id']==r1['style_id'] and r4['chosen_by']=='manual','可手动指定风格')
        try:choose_style(p/'ep04',requested='no_such_style')
        except ValueError:pass
        else:raise AssertionError('未知风格未拦截')

        # ---- planner uses style: different styles -> different motion/layout output ----
        srt="1\n00:00:00,000 --> 00:00:02,400\n省下接口费\n\n2\n00:00:03,000 --> 00:00:04,600\n返工太亏了\n\n3\n00:00:05,000 --> 00:00:06,600\n这是三个方向\n\n4\n00:00:06,800 --> 00:00:10,200\n第一类门店，第二类工厂，第三类学校\n\n5\n00:00:11,600 --> 00:00:13,200\n报价3万太贵了\n\n6\n00:00:14,600 --> 00:00:16,200\n所以别再乱花钱了\n\n7\n00:00:17,600 --> 00:00:19,200\n改稿太折腾了\n\n8\n00:00:20,600 --> 00:00:22,200\n返工还要再印\n"
        words=[]
        board_chars="第一类门店第二类工厂第三类学校"
        board_ms=[6800,6850,6900,7200,7250, 7700,7750,7800,8200,8250, 8700,8750,8800,9200,9250]
        for ch,ms in zip(board_chars,board_ms):words.append(dict(text=ch,startMs=ms))
        for cap_txt,st in (("省下接口费",0),("返工太亏了",3000),("这是三个方向",5000),("报价3万太贵了",11600),("所以别再乱花钱了",14600),("改稿太折腾了",17600),("返工还要再印",20600)):
            for k,ch in enumerate(cap_txt):words.append(dict(text=ch,startMs=st+k*25))
        def mkplan(name, sid):
            q=p/name
            for d in ('edit','preview'):(q/d).mkdir(parents=True,exist_ok=True)
            (q/'edit/script-aligned.srt').write_text(srt,encoding='utf8')
            save(q/'edit/word-timeline.json',dict(words=words))
            (q/'edit/rough_cut_v3.mp4').write_bytes(b'')  # probe is stubbed below
            return q
        import planner as planner_mod
        real_probe=planner_mod.probe
        planner_mod.probe=lambda _path:{'video':{'nb_read_packets':'720'}}
        try:
            qa=mkplan('plana','tech_pulse'); qb=mkplan('planb','clean_minimal')
            rec_a=planner_mod.plan(qa,style_id='tech_pulse'); rec_b=planner_mod.plan(qb,style_id='clean_minimal')
        finally:
            planner_mod.probe=real_probe
        pa_plan=read(qa/'MOTION_PLAN.json'); pb_plan=read(qb/'MOTION_PLAN.json')
        pa_tk=read(qa/'preview/takeover.json'); pb_tk=read(qb/'preview/takeover.json')
        pa_pu=read(qa/'preview/punch.json'); pb_pu=read(qb/'preview/punch.json')
        check(rec_a['style_id']=='tech_pulse' and rec_b['style_id']=='clean_minimal','planner 记录风格')
        la=[v['layout'] for v in pa_tk['nodes'].values()]; lb=[v['layout'] for v in pb_tk['nodes'].values()]
        check(la and lb and la!=lb,'不同风格的接管版式不同（3 项 tech=deck / clean=orbit）')
        check(sorted(pa_plan.get('fx_nodes',[]))!=sorted(pb_plan.get('fx_nodes',[])) and pa_plan.get('fx_nodes') and pb_plan.get('fx_nodes'),'不同风格的网格动效密度不同')
        check(pb_plan['nodes'][0]['recipe_id']=='impact-pop' and pb_plan['nodes'][0]['start']==0.0 and not any(x['start']<2.4 for x in pb_pu['punch']),'card 开场风格：0s 卡片、无开场大字')
        check(any(x.get('closing') for x in pa_pu['punch']) != any(x.get('closing') for x in pb_pu['punch']),'收尾大字按风格：tech 有 / clean 无')
        check(pa_pu['punch'] and pa_pu['punch'][0]['id']=='punch-00','bigtext 开场风格自动生成 punch-00')

        # ---- sfx plan / synth: per-style palette, budget, closing timbre, determinism ----
        def mk_audio_proj(name, sid):
            q=p/name
            for d in ('edit','preview','final/audio'):(q/d).mkdir(parents=True,exist_ok=True)
            (q/'edit/script-aligned.srt').write_text(srt,encoding='utf8')
            save(q/'MOTION_PLAN.json',dict(timeline_duration=16,nodes=[
                dict(node_id='motion-001',start=0.2,end=4.4,recipe_id='impact-pop',semantic_tag='conclusion',preview_title='开场',preview_body='甲|乙'),
                dict(node_id='motion-002',start=5.0,end=9.0,recipe_id='stagger-list',semantic_tag='list',preview_title='清单',preview_body='甲|乙|丙|丁'),
                dict(node_id='motion-003',start=11.0,end=15.0,recipe_id='approval-stamp',semantic_tag='result',preview_title='结论',preview_body='')]))
            save(q/'preview/takeover.json',{'nodes':{}}); save(q/'preview/broll.json',{'items':[]})
            save(q/'preview/punch.json',{'punch':[dict(id='punch-close',type='bigtext',start=14.0,end=15.8,kicker='k',text='记住',sub='',size=156,closing=True)],'emphasis':[]})
            pack=by_id(sid); save(q/'preview/style.json',{'schema':'bishengyun-style-v1','style_id':sid,'name':pack['name'],'pack':pack})
            return q
        sa=mk_audio_proj('audio_a','tech_pulse'); sb=mk_audio_proj('audio_b','clean_minimal')
        plan_a=build(sa); save(sa/'preview/sfx.json',plan_a)
        plan_b=build(sb); save(sb/'preview/sfx.json',plan_b)
        ka={e['kind'] for e in plan_a['events']}; kb={e['kind'] for e in plan_b['events']}
        check(ka!=kb and 'soft_tick' in kb and plan_a['sfx_style']['tick_pitch']!=plan_b['sfx_style']['tick_pitch'],'不同风格音效组合与音高不同')
        def inside(plan):
            ts=sorted(e['t'] for e in plan['events']); gap=plan['budget']['min_gap_s']
            if any(ts[i+1]-ts[i]<gap-1e-6 for i in range(len(ts)-1)):return False
            for t in ts:
                if sum(1 for q in ts if t<=q<t+0.5)>3 or sum(1 for q in ts if t<=q<t+1.0)>6:return False
            return True
        check(inside(plan_a) and inside(plan_b) and plan_a['dropped'] is not None,'音效预算：风格最小间隔/0.5s≤3/1s≤6')
        check(any(e['kind']=='success' and e['label'].endswith(':end-chord') for e in plan_a['events'])
              and not any(e['kind']=='success' for e in plan_b['events'])
              and any(e['kind']=='ding' and e['label'].endswith(':end-chord') for e in plan_b['events']),'收尾和弦按风格：success vs ding')
        from sfx_synth import synthesize
        ra=synthesize(sa,sa/'final/audio/sfx_bus.wav',sa/'final/audio/sfx_bus_report.json')
        check((sa/'final/audio/sfx_bus.wav').is_file() and ra['ok']==ra['events']>0,'音效总线合成且逐条电平达标')
        r2=synthesize(sa,sa/'final/audio/sfx_bus2.wav',sa/'final/audio/sfx_bus_report2.json')
        check(r2['sha256']==ra['sha256'] and abs(r2['duration_s']-16.0)<0.01,'合成确定性且时长对齐母版')
        rb=synthesize(sb,sb/'final/audio/sfx_bus.wav',sb/'final/audio/sfx_bus_report.json')
        check(rb['ok']==rb['events']>0 and rb['sha256']!=ra['sha256'],'另一风格音效成品不同')

        # ---- content brief gate ----
        from studio import brief_gate
        bp=p/'brief'; (bp/'preview').mkdir(parents=True)
        ok0,miss=brief_status(bp)
        check(not ok0 and len(miss)==5,'缺 content_brief 五问不通过')
        save(bp/'preview/content_brief.json',dict(audience='店主',pain='',emotion='',contrast='',reason_to_watch=''))
        try:brief_gate(bp)
        except ValueError:check(True,'五问未填完 studio 拒绝渲染')
        else:raise AssertionError('brief 未拦')
        save(bp/'preview/content_brief.json',{k:'x' for k in ('audience','pain','emotion','contrast','reason_to_watch')})
        check(brief_ok(bp),'五问齐全通过'); brief_gate(bp)

        # ---- fingerprint gate ----
        fpA=fingerprint(sa)
        check(len([k for k in DIFF_DIMS if k in fpA])==10 and 'style_id' in fpA,'内容指纹 10 维齐全')
        fa={'opening':'punch:bigtext','layouts':['impact-pop','stagger-list','approval-stamp'],'photos':[],'fp':fpA}
        fpB={k:('X'+str(v)) for k,v in fpA.items()}; fpB['style_id']='clean_minimal'
        fb={'opening':'punch:question','layouts':['focus-frame'],'photos':[],'fp':fpB}
        c=cmp_fp(fa,fb)
        check(c['status']=='PASS' and len(c['diffs'])>=5,'内容指纹 ≥5 维不同 + 换风格才通过')
        fpC=dict(fpB); fpC['style_id']=fpA['style_id']
        c2=cmp_fp(fa,{'opening':'punch:bigtext','layouts':['focus-frame'],'photos':[],'fp':fpC})
        check(c2['status']=='FAIL' and c2['style_same'],'同风格被拦截')
        fpD=dict(fpA); fpD['style_id']='clean_minimal'
        c3=cmp_fp(fa,{'opening':'punch:bigtext','layouts':[],'photos':[],'fp':fpD})
        check(c3['status']=='FAIL' and len(c3['diffs'])==0,'只换风格不改内容被拦截')

        # ---- 3.3.0: HyperFrames marker-highlight emphasis ----
        _bp = (ROOT / "scripts/build_official_preview.py").read_text(encoding="utf-8")
        check(all(k in _bp for k in ("MARKER_STYLES", "highlight:", "circle:", "underline:", "scribble:", "preserveAspectRatio", "getTotalLength()", "NOTICE-hyperframes")), "marker-highlight：4 种笔触与确定性 dash 绘制已进预览模板")
        check(read(ROOT / "templates/format.v5.json").get("emphasis_marker", {}).get("styles") == ["highlight", "circle", "underline", "scribble", "callout"], "marker-highlight：format 契约含 emphasis_marker 5 种样式（含 callout）")

        # ---- 3.4.0: cream_editorial pack + content-first style judging + new recipes ----
        _ids = [x["id"] for x in load_styles()]
        check("cream_editorial" in _ids and len(_ids) == 6 and all((x.get("content_fit") or {}).get("keywords") for x in styles), "第 6 套风格 cream_editorial + 六套 content_fit 齐全")
        _cream = by_id("cream_editorial")
        check(_cream.get("theme") == "cream" and _cream["recipes"]["warning"] == ["stamp-slam"] and _cream["recipes"]["list"] == ["check-chips"] and (_cream.get("pip") or {}).get("shape") == "rounded", "cream 风格包：theme/新配方/圆角 PIP")
        from style import recommend as _rec, srt_text as _srt_text
        _r1 = _rec("我跟大家说，现在教你全自动AI剪辑的基本就是割韭菜，因为你但凡真买了真用了，就会发现全是买家秀和卖家秀，为啥AI做不了自动化剪辑")
        check(_r1[0]["style_id"] == "cream_editorial" and "买家秀" in _r1[0]["hits"] and _r1[0]["raw"] > 3, "内容判断：观点吐槽/买家秀卖家秀 → cream_editorial 居首")
        _r2 = _rec("今天我们聊 AI 工具的效率提升：新模型上线后，自动化工作流可以批量生成提示词和接口文档")
        check(_r2[0]["style_id"] == "tech_pulse", "内容判断：AI 工具效率 → tech_pulse 居首")
        _r3 = _rec("2027 年 1 月 11 号和 12 号开年大课报名开始，线下课倒计时，名额有限")
        check(_r3[0]["style_id"] == "bold_poster", "内容判断：开年大课报名 → bold_poster 居首")
        _cj = p / "judge"; (_cj / "edit").mkdir(parents=True, exist_ok=True); (_cj / "preview").mkdir(parents=True, exist_ok=True)
        (_cj / "edit/script-aligned.srt").write_text("1\n00:00:00,000 --> 00:00:02,000\n先说结论：别急着报班，这个工具我实测买了用了三个月，全是套路\n", encoding="utf-8")
        _ra = choose_style(_cj, history=[])
        check(_ra["style_id"] == "cream_editorial" and _ra["chosen_by"] == "content" and _ra["recommend"] and "实测" in _ra["reason"], "choose：按内容选 cream 并记录命中词与 recommend 排行")
        _prev = p / "judge_prev"; (_prev / "preview").mkdir(parents=True, exist_ok=True)
        save(_prev / "preview/style.json", {"schema": "bishengyun-style-v1", "style_id": "cream_editorial", "name": "奶油编辑"})
        _cj2 = p / "judge2"; (_cj2 / "edit").mkdir(parents=True, exist_ok=True); (_cj2 / "preview").mkdir(parents=True, exist_ok=True)
        (_cj2 / "edit/script-aligned.srt").write_text((_cj / "edit/script-aligned.srt").read_text(encoding="utf-8"), encoding="utf-8")
        _rb = choose_style(_cj2, history=[_prev])
        check(_rb["style_id"] != "cream_editorial" and _rb["chosen_by"] == "content" and _rb["style_id"] in ("sharp_contrast", "tech_pulse") and _rb["previous_style"] == "cream_editorial", "choose：最高分是上一期时不连用（取次优内容风格）")
        _no = p / "judge_none"; (_no / "preview").mkdir(parents=True, exist_ok=True)
        _rc = choose_style(_no, history=[])
        check(_rc["chosen_by"] == "auto" and _rc["style_id"] in _ids, "choose：无口播信号退回散列/轮换（auto）")
        _bp = (ROOT / "scripts/build_official_preview.py").read_text(encoding="utf-8")
        check(all(k in _bp for k in ("t-cream", "section-head", "check-chips", "stamp-slam", "PIP_ROUND", "creamFrame", "callout", "sc-card", "sl-wav")), "预览模板：奶油主题 + 3 个新配方 + callout + 圆角 PIP 全程模式")
        _fmt = read(ROOT / "templates/format.v5.json")
        check(_fmt.get("theme_cream", {}).get("pack") == "cream_editorial 奶油编辑" and "content-first" in _fmt["style"]["rotation"], "format 契约：theme_cream 与内容选风格")
        _rp = (ROOT / "scripts/render_parallel.py").read_text(encoding="utf-8")
        check("def pip_match(" in _rp and "rounded-pip" in _rp and "PIP_ROUND" not in _rp, "渲染闸门：圆角 PIP 模式走 pip_match + 全程 pip_alive")
        _ql = (ROOT / "scripts/quality.py").read_text(encoding="utf-8")
        check("rounded=pip.get('mode')=='rounded'" in _ql, "compare_pip 支持圆角取景")

        # ---- 3.5.0: opus-motion-library (MIT) technique ports ----
        check(all(k in _bp for k in ("doc-mark", "key-card", "paper-strip", "v-doc", "v-keys", "v-strip", "dm-hl", "kc-box", "st-seal",
                                     "br-sheen", "NOTICE-opus-motion", "sketchEllipse(50, 50", "tl.set(hl, { scaleX: 0")),
              "opus 移植：3 个新配方 + B-roll 光扫 + 非退化 transform 写法已进预览模板")
        check("scaleX(0) rotate(" not in _bp, "opus 移植：CSS 里不再写退化初始矩阵 scaleX(0) rotate()")
        _sp = (ROOT / "scripts/build_sfx_plan.py").read_text(encoding="utf-8")
        check(all(k in _sp for k in ('return "doc"', 'return "keys"', 'return "strip"', "T_DOC_HL", "T_KEYS_KW0", "T_STRIP_SEAL",
                                     '"doc": ["whoosh", "marker", "stomp"]')), "opus 移植：音效计划含 doc/keys/strip 事件与默认组合")
        _cr = by_id("cream_editorial")
        check((_cr.get("pip") or {}).get("bottom") == 208 and _cr["sfx"].get("doc") == ["whoosh", "marker", "stomp"] and _cr["sfx"].get("strip") == ["whoosh", "pop", "stomp"],
              "奶油包：圆角 PIP 底距 208（让位双行字幕）+ 新配方音效")
        _fmt5 = read(ROOT / "templates/format.v5.json")
        _lr = {x["id"]: x for x in _fmt5.get("layout_recipes", [])}
        check(all(k in _lr for k in ("doc-mark", "key-card", "paper-strip")) and _fmt5["version"] in ("5.11", "5.12", "5.13", "5.14", "5.15", "5.16", "5.17", "5.18")
              and any("opus-motion-library" in x.get("repo", "") for x in _fmt5.get("motion_sources", [])),
              "format 契约：3 个新配方 + opus 来源 + 5.11/5.12")
        _rp2 = (ROOT / "scripts/render_parallel.py").read_text(encoding="utf-8")
        check("skip_ranges" in _rp2 and "settle_s=1.15" in _rp2 and "pip_match" in _rp2, "渲染闸门：pip_match 跳过 PIP 收缩段与 B-roll 段")
        check((ROOT / "NOTICE-opus-motion.md").is_file() and "Govindu Sasanka" in (ROOT / "NOTICE-opus-motion.md").read_text(encoding="utf8"), "NOTICE-opus-motion.md 保留 MIT 版权声明")
        # ---- 3.5.1: dark-theme guard + episode-diff prev loader fix ----
        _core = (ROOT / "scripts/core.py").read_text(encoding="utf-8")
        check("深色风格使用奶油向配方" in _core and "'doc-mark','key-card','paper-strip'" in _core, "深色风格误用奶油向配方时 core.validate 给出 footage_match 风险警告")
        _diff = (ROOT / "scripts/check_episode_diff.py").read_text(encoding="utf-8")
        check('feat.setdefault("fp"' in _diff, "check_episode_diff：从目录读上期 episode_diff.json 时合并顶层 fp（不再永远基线不足）")
        check(read(ROOT / "templates/format.v5.json")["version"] in ("5.12", "5.13", "5.14", "5.15", "5.16", "5.17", "5.18") and "gate_note" in read(ROOT / "templates/format.v5.json")["theme_cream"], "format 契约：cream 配方闸门口径说明 + 5.12/5.13")

        # ---- 3.2.0: ip_guard / tighten / beauty ----
        import numpy as _np
        from ip_guard import classify as _ipc, f0_stats as _f0s
        _t = _np.arange(int(16000 * 1.6)) / 16000.0
        _male = (_np.sin(2 * _np.pi * 130 * _t) * 0.35).astype(_np.float32)
        _female = (_np.sin(2 * _np.pi * 235 * _t) * 0.35).astype(_np.float32)
        _mf0, _ff0 = _f0s(_male)["f0"], _f0s(_female)["f0"]
        check(_ipc(_mf0)[0] == "ip" and _ipc(_ff0)[0] == "other", "ip_guard：130Hz 判 IP / 235Hz 判领读")
        check(_ipc(130.0, "你把刚才的话再说一遍。")[0] == "prompt" and _ipc(_ff0, "下一句怎么说就是结个尾")[0] == "prompt", "ip_guard：提示语优先于音高判 prompt")
        _sg = p / "src_guard"
        _sg.mkdir(parents=True, exist_ok=True)
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=c=gray:s=320x568:r=30:d=6",
                        "-f", "lavfi", "-i", "sine=frequency=440:duration=6",
                        "-af", "volume=0:enable='between(t,1.2,3.0)+between(t,4.0,4.8)'",
                        "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", "-shortest", str(_sg / "g.mp4")], check=True)
        (_sg / "g.srt").write_text("1\n00:00:00,200 --> 00:00:01,100\n前句\n\n2\n00:00:03,200 --> 00:00:03,900\n后句\n", encoding="utf-8")
        from tighten import tighten as _tighten
        _tr = _tighten(_sg / "g.mp4", _sg / "g_t.mp4", srt=_sg / "g.srt", srt_out=_sg / "g_t.srt", max_pause=0.38, keep=0.28)
        from build_official_preview import parse_srt as _psrt
        _cues = _psrt(_sg / "g_t.srt")
        check(_tr["after_s"] < _tr["before_s"] - 1.0 and len(_tr["removed"]) >= 2 and len(_cues) == 2 and _cues[1]["start"] < 3.0, "tighten：长停顿压短且 SRT 重排")
        from beauty import beauty as _beauty
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=320x568:r=30:d=1.2", "-an",
                        "-c:v", "libx264", "-preset", "ultrafast", str(_sg / "b.mp4")], check=True)
        _br = _beauty(_sg / "b.mp4", _sg / "b_out.mp4", 0.55, 16, _sg / "b_cmp.jpg")
        check(_br["frames"] == 36 and (_sg / "b_out.mp4").is_file() and (_sg / "b_cmp.jpg").is_file(), "beauty：输出帧数一致且写出对比图")
        from approx_words import write_approx_words as _waw
        from planner import detect_sequence as _dseq
        _sq = p / "seq"
        _sq.mkdir(parents=True, exist_ok=True)
        (_sq / "s.srt").write_text("1\n00:00:20,770 --> 00:00:22,670\n你把你晚上怎么进场的\n\n2\n00:00:22,670 --> 00:00:23,460\n门头怎么拆的啊？\n\n3\n00:00:23,460 --> 00:00:24,360\n怎么还原现场的\n\n4\n00:00:24,360 --> 00:00:26,360\n第二天怎么保证人家可以营业的\n\n5\n00:00:26,360 --> 00:00:28,380\n这些过程，你把它给拍下来\n", encoding="utf-8")
        _wi = _waw(_sq / "s.srt", _sq / "w.json")
        _wd = read(_sq / "w.json")
        _ws = _wd["words"]
        check(_wd.get("synthetic") is True and len(_ws) > 30 and all(_ws[i]["startMs"] <= _ws[i + 1]["startMs"] for i in range(len(_ws) - 1)) and abs(_ws[0]["startMs"] - 20770) <= 5 and abs(_ws[-1]["endMs"] - 28380) <= 5, "近似词轴：单调、synthetic 标记、起止对齐字幕")
        _c5 = _psrt(_sq / "s.srt")
        _r5 = _dseq(_c5, 0, _ws, layouts={"2": "poster", "3": "deck", "4": "grid", "5": "rows"})
        check(bool(_r5) and _r5[1]["layout"] == "grid" and [x["label"] for x in _r5[1]["items"]] == ["进场", "拆门头", "还原现场", "保证营业"] and _r5[1]["items"][-1]["reveal"] < 26.4, "顺序列举接管：怎么…的 四步自动识别（进场/拆门头/还原现场/保证营业）")
        check(_dseq(_c5, 0, []) is None and _dseq(_c5[:2], 0, _ws) is None, "顺序列举：无词轴或不足 3 项不算接管")
        from studio import main as _studio_main
        import inspect as _inspect
        _sa = _inspect.getsource(_studio_main)
        check("--beauty" in _sa and "--max-pause" in _sa and (_sg / "b_out.mp4").is_file(), "studio init 集成美颜/压停顿参数")

        # ---- 3.6.0: koubou-video-edit lessons (gaps / protect / subs_align / hot words / voice master / avcheck) ----
        _g2 = p / "gaps_src"
        _g2.mkdir(parents=True, exist_ok=True)
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=c=gray:s=320x568:r=30:d=4.0",
                        "-f", "lavfi", "-i", "sine=frequency=300:duration=4.0",
                        "-af", "volume=volume='if(between(t,1.2,3.0),if(between(t,2.10,2.25),0.5,0),1)':eval=frame",
                        "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", "-shortest", str(_g2 / "g.mp4")], check=True)
        (_g2 / "g.srt").write_text(chr(10).join(["1", "00:00:00,200 --> 00:00:01,100", "前句", "", "2", "00:00:03,200 --> 00:00:03,900", "后句", ""]), encoding="utf-8")
        _waw(_g2 / "g.srt", _g2 / "w.json")
        from gaps import run as _gaps_run
        _gr = _gaps_run(_g2 / "g.mp4", _g2 / "w.json", 1.0, _g2 / "gaps.json", quiet=True)
        _gfirst = _gr["gaps"][0] if _gr["gaps"] else {}
        check(_gr["method"] == "words+energy" and _gr["count"] >= 1 and abs(_gfirst.get("dur", 0) - 2.1) < 0.25 and 0.1 <= _gfirst.get("noise_s", 0) <= 0.7 and _gfirst.get("max_burst_s", 0) >= 0.08,
              "gaps：按说字找空档，空档里 0.15s 短响算作夹层杂声")
        from tighten import parse_protect as _pp
        _pr = _tighten(_g2 / "g.mp4", _g2 / "g_p.mp4", srt=_g2 / "g.srt", srt_out=_g2 / "g_p.srt", max_pause=0.6, keep=0.42, protect=_pp("2.1"))
        _pn = _tighten(_g2 / "g.mp4", _g2 / "g_n.mp4", srt=_g2 / "g.srt", srt_out=_g2 / "g_n.srt", max_pause=0.6, keep=0.42)
        check(_pr["protected_skipped"] == 1 and len(_pr["removed"]) == 1 and len(_pn["removed"]) == 2 and _pr["after_s"] > _pn["after_s"] + 0.3,
              "tighten：--protect 保护的时间段不压停顿（同素材不保护时两段都压）")
        from subs_align import align as _salign, load_words as _swords
        _rows, _srep = _salign(["前句", "后句"], _swords(_g2 / "w.json"), max_line_chars=15)
        check(len(_rows) == 2 and _srep["matched_ratio"] > 0.99 and abs(_rows[0]["start"] - 0.16) < 0.1 and _rows[1]["start"] > 3.0,
              "subs_align：定稿台词按字符级对齐回词轴时间")
        _r2, _rep2 = _salign(["前句后句这一行故意写得非常非常长超过十五个字"], _swords(_g2 / "w.json"), max_line_chars=15)
        check(any("超过 15 字" in n for n in _rep2["notes"]), "subs_align：超长行给出可读性提醒")
        _bp2 = (ROOT / "scripts/build_official_preview.py").read_text(encoding="utf-8")
        check("cap-hot" in _bp2 and "hot_words" in _bp2 and "#caption .cap-hot" in _bp2 and "热词未在字幕里出现" in _bp2,
              "热词点黄：字幕 hot_words 高亮 + 未命中告警")
        _ma = (ROOT / "scripts/make_audio.py").read_text(encoding="utf-8")
        check("MASTER_SOFT" in _ma and "deesser" in _ma and "target_lufs" in _ma and "voice-music margin" in _ma and "level=0" in _ma,
              "make_audio：人声母带链（EQ/两级压缩/去齿音）+ 响度目标 + 人声-配乐差值门禁")
        from avcheck import check as _avcheck
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=c=gray:s=160x284:r=30:d=3.2",
                        "-f", "lavfi", "-i", "anoisesrc=d=3.2:c=pink:a=0.25:r=44100",
                        "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", "-shortest", str(_g2 / "n.mp4")], check=True)
        _av = _avcheck(_g2 / "n.mp4", _g2 / "n.mp4", 30.0)
        _avok = _av.get("ok") and len(_av.get("sync", {}).get("windows", [])) >= 2 and all(abs(w["lag_ms"]) <= 1.0 for w in _av["sync"]["windows"])
        check(bool(_avok) and not _av["decode_errors"], "avcheck：粉噪片互相关 0 偏移、无解码报错（纯音周期信号有歧义，只测非周期音频）")
        _st2 = (ROOT / "scripts/studio.py").read_text(encoding="utf-8")
        check("gap-policy" in _st2 and "protect" in _st2 and "'gaps'" in _st2 and "'avcheck'" in _st2 and "voice-master" in _st2 and "qa/gaps.json" in _st2,
              "studio：gap-policy / protect / gaps / avcheck / voice-master 已接入")
        check((ROOT / "NOTICE-koubou.md").is_file() and "lishanglong90" in (ROOT / "NOTICE-koubou.md").read_text(encoding="utf8"),
              "NOTICE-koubou.md 记录 MIT 借鉴来源")

        # ---- 3.7.0: sfx-kit CC0 sample library + when/where/how rules ----
        from sfxkit import (available as _sav, KINDS as _SK, resolve as _sres, index as _sidx,
                            wav_path as _swav, OLD_L150 as _sold, SID_L150 as _sl150, gain_for as _sgain)
        check(_sav() and len(_sidx()) >= 40, "sfx-kit：48 个 CC0 音效已打包（index.json + wav + LICENSE）")
        _ids = set(_sidx().keys()); _bad = []
        for _k, _spec in _SK.items():
            _vals = [_spec] if isinstance(_spec, str) else list(_spec.values())
            for _v in _vals:
                _sid = _v.replace("{i}", "1") if "{i}" in _v else _v
                if _sid not in _ids or not _swav(_sid).is_file():
                    _bad.append(_sid)
        check(not _bad and all(_x in _sl150 for _x in _ids) and all(_x in _sold for _x in _SK),
              "sfx-kit：每个 kind×档位映射都能落到已打包 WAV，响度校准表覆盖全部音效")
        _r1, _r3 = _sres("tick", 0, "soft"), _sres("tick", 2, "soft")
        check(_r1["sid"] == "tone-step-1" and _r3["sid"] == "tone-step-3", "sfx-kit：列表/接管条目按 idx 升调（tone-step-1..5）")
        _cs, _ch = _sres("whoosh", 0, "soft"), _sres("whoosh", 0, "hard")
        _cc = _sres("whoosh", 0, "medium", overrides={"whoosh": "foley-paper-slide"})
        check(_cs["sid"] == "whoosh-medium-soft" and _ch["sid"] == "whoosh-medium-hard" and _cc["sid"] == "foley-paper-slide" and _cs["sync_at"] > 0.15,
              "sfx-kit：档位选音 / 风格覆盖 / sync 落点")
        _cu = _sres("countup", 0, "medium", dur=0.9)
        check(_cu["sid"] == "data-countup-medium" and 1.2 < _cu["rate"] <= 1.4 and _sgain("slam", "cinematic-slam-big", "hard") < _sgain("slam", "boom-hit-soft", "soft"),
              "sfx-kit：countup 按动作时长变速（0.9s→rate≈1.35）+ 响度校准随档位/文件变化")
        _ep, _bp = by_id("cream_editorial"), by_id("bold_poster")
        check(_ep["sfx"]["tier"] == "soft" and _bp["sfx"]["tier"] == "hard" and _ep["sfx"]["kit_overrides"].get("whoosh") == "foley-paper-slide"
              and _bp["sfx"]["kit_overrides"].get("success") == "celebration-popper" and by_id("tech_pulse")["sfx"]["tier"] == "medium",
              "风格包：soft/medium/hard 档位 + 奶油纸感覆盖 / bold 收尾礼花")
        _kq = p / "kit_aud"
        for _d in ("edit", "preview", "final/audio"):
            (_kq / _d).mkdir(parents=True, exist_ok=True)
        (_kq / "edit/script-aligned.srt").write_text(chr(10).join([
            "1", "00:00:00,300 --> 00:00:03,800", "每月多干两万五", "", "2", "00:00:05,100 --> 00:00:08,800", "甲乙丙", ""]), encoding="utf-8")
        save(_kq / "MOTION_PLAN.json", dict(timeline_duration=12, nodes=[
            dict(node_id="motion-001", start=0.2, end=3.8, recipe_id="counter-roll", semantic_tag="number",
                 preview_title="每月得多干", preview_body="按 40% 毛利", preview_target_number=25000, preview_unit="元"),
            dict(node_id="motion-002", start=5.0, end=8.8, recipe_id="stagger-list", semantic_tag="list",
                 preview_title="三件事", preview_body="甲|乙|丙")]))
        save(_kq / "preview/takeover.json", {"nodes": {"motion-002": {"title": "三件事", "kicker": "k", "code": "c", "back_num": "01",
             "layout": "rows", "items": [{"label": "甲", "reveal": 5.5}, {"label": "乙", "reveal": 6.1}, {"label": "丙", "reveal": 6.7}], "footer": ""}}})
        save(_kq / "preview/broll.json", {"items": []})
        save(_kq / "preview/punch.json", {"punch": [dict(id="punch-close", type="bigtext", start=10.5, end=11.9, kicker="k", text="记住", sub="", size=120, closing=True)],
             "emphasis": [dict(cap=1, idx=1, phrase="甲乙", style="highlight", start=5.2, dur=0.5, end=5.7)]})
        save(_kq / "preview/style.json", {"schema": "bishengyun-style-v1", "style_id": "tech_pulse", "name": "科技脉冲", "pack": by_id("tech_pulse")})
        _kp = build(_kq)
        save(_kq / "preview/sfx.json", _kp)
        _ev = _kp["events"]
        check(_kp["schema"] == "bishengyun-sfx-plan-v3" and _kp["kit"]["resolved"] == len(_ev) and all(e.get("sid") for e in _ev)
              and any(e["kind"] == "countup" and e["sid"] == "data-countup-medium" and 1.2 < e["rate"] <= 1.4 and "t_play" in e for e in _ev)
              and any(e["kind"] == "number-land" and e["sid"] == "data-number-land" for e in _ev),
              "音效计划：countup/number-land 新语义 + 每条带 sid/t_play/rate")
        _riser = [e for e in _ev if e["kind"] == "riser"]
        check(bool(_riser) and _riser[0]["t_play"] < _riser[0]["t"] - 0.3, "音效落点：riser 按 sync 提前起（到达点=接管 whoosh）")
        _duck = [e for e in _ev if e.get("duck_db")]
        check(bool(_duck) and all(-4.0 <= e["duck_db"] <= -1.0 for e in _duck) and any(e.get("in_speech") is False for e in _ev),
              "音效让位：压到人声上的事件带 duck_db（封顶 -4 dB），不在说话处的为 0")
        _rk = synthesize(_kq, _kq / "final/audio/sfx_bus.wav", _kq / "final/audio/sfx_bus_report.json")
        check(_rk["engine"] == "kit" and _rk["ok"] == _rk["events"] > 0 and all(r.get("sid") for r in _rk["rows"]) and _rk["min_diff_db"] >= -2.0,
              "sfx-kit 引擎：采样总线逐条电平达标（engine=kit）")
        check((ROOT / "NOTICE-sfx-kit.md").is_file() and "wyzowl" in (ROOT / "NOTICE-sfx-kit.md").read_text(encoding="utf8").lower(),
              "NOTICE-sfx-kit.md 记录 CC0 来源")
        # ---- 3.7.1: loudness iteration + caption wrap protection ----
        _ma2 = (ROOT / "scripts/make_audio.py").read_text(encoding="utf-8")
        check("for _pass in range(4)" in _ma2 and "abs(err)<=0.4" in _ma2 and "gain=round(max(-12.0,min(18.0,gain+err)),2)" in _ma2,
              "make_audio：响度归一改限幅后迭代收敛（硬档音效峰值高时不再被一次性钳死在 -21 LUFS）")
        check(all(w in _bp2 for w in ("'解决','像样','文字'", "'版的问题'", "两点到至]")) and "const NUM = /[0-9" in _bp2,
              "字幕折行：PROTECT 补 解决/像样/文字 等词、到/至 计入数字保护（不再把 80%到90% 或 文字 劈开）")

        # ---- 3.8.0: asr_audit (speech vs captions) + transcribe v2 + takeover decor rotation ----
        from asr_audit import audit as _audit, duplicate_captions as _dups, uncovered as _unc
        _g3 = p / "audit_src"
        _g3.mkdir(parents=True, exist_ok=True)
        # 前 0.4–1.8s 有一句「人声」(300Hz 正弦) 但字幕从 2.0s 才开始 → 必须报 unrecognized_speech
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=gray:s=160x284:r=30:d=4.0",
                        "-f", "lavfi", "-i", "sine=frequency=300:duration=4.0",
                        "-af", "volume=volume='if(between(t,0.4,1.8),0.6,if(between(t,2.1,3.4),0.6,0))':eval=frame",
                        "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", "-shortest", str(_g3 / "a.mp4")], check=True)
        (_g3 / "a.srt").write_text(chr(10).join(["1", "00:00:02,000 --> 00:00:03,500", "后句", ""]), encoding="utf-8")
        _ar = _audit(_g3 / "a.mp4", _g3 / "a.srt", None, None, json_out=_g3 / "audit.json")
        check(_ar["status"] == "FAIL" and _ar["unrecognized_speech"] and _ar["unrecognized_speech"][0]["start"] < 1.0
              and _ar["unrecognized_speech"][0]["dur"] >= 0.6,
              "asr_audit：有连续人声但没字幕覆盖 → unrecognized_speech（第 3 期第一句重复就是这么漏的）")
        (_g3 / "b.srt").write_text(chr(10).join(["1", "00:00:00,200 --> 00:00:01,100", "为什么同样是AI设计做出来的图", "",
                                                "2", "00:00:02,000 --> 00:00:03,500", "为什么同样是AI设计做出来的图", ""]), encoding="utf-8")
        _dups2 = _dups([{"start": 0.2, "end": 1.1, "text": "为什么同样是AI设计做出来的图"}, {"start": 2.0, "end": 3.5, "text": "为什么同样是AI设计做出来的图"}])
        check(bool(_dups2) and _dups2[0]["similarity"] >= 0.99, "asr_audit：相邻字幕重复 → duplicate_caption")
        _bp3 = (ROOT / "scripts/build_official_preview.py").read_text(encoding="utf-8")
        check("tk-dots" in _bp3 and "tk-lines" in _bp3 and "decor_cycle" in _bp3 and "_tkIdx === 0" in _bp3 and "layout === 'ladder'" in _bp3,
              "接管底纹轮换（网格/点阵/斜线/留白）+ 顶部扫描线只给第一张 + ladder 新布局")
        check("hero-sheen" in _bp3 and "vs-ring" in _bp3 and "num-glow" in _bp3 and "flow-run" in _bp3, "动效加层：hero 光带/星芒、versus 冲击波、number 暖光+跑点、flow 光点")
        _tr = (ROOT / "scripts/transcribe.py").read_text(encoding="utf-8")
        check("resolve_model" in _tr and "hotwords" in _tr and "dedupe_loops" in _tr and "def uncovered" in _tr and "still_unheard" in _tr and "condition_on_previous_text=False" in _tr,
              "transcribe v2：模型 auto / hotwords 术语 / 去复读 / 能量漏听 rescue")
        _core2 = (ROOT / "scripts/core.py").read_text(encoding="utf-8")
        check("'ladder':(2,3)" in _core2 and "未知底纹" in _core2, "core.validate：ladder 版式 + decor 白名单")
        _st3 = (ROOT / "scripts/studio.py").read_text(encoding="utf-8")
        check("audit_gate" in _st3 and "allow-audit-issues" in _st3 and "'audit'" in _st3 and "'transcribe'" in _st3 and "asr_audit.json" in _st3,
              "studio：render 前口播审计硬门 + audit/transcribe 动作")
        _fmt6 = read(ROOT / "templates/format.v5.json")
        check(_fmt6["version"] in ("5.17", "5.18") and "ladder" in _fmt6["takeover"]["layouts"] and "asr_audit" in _fmt6 and "ring" in _fmt6["takeover"]["layouts"] and "float" in _fmt6["takeover"]["layouts"] and "noise_events" in _fmt6, "format 契约 5.17：ring/float / noise_events / broll card")

        # ---- 3.8.1: 咳嗽候选 + cut-noise + 自有素材 + 截图卡 + ring/float 布局 ----
        import numpy as _np
        from noise_events import detect as _ndetect, cut_ranges as _ncut
        _sr = 16000
        _t = _np.arange(_sr * 3, dtype="float32") / _sr
        _sig = (0.05 * _np.sin(2 * _np.pi * 220 * _t)).astype("float32")
        _rng = _np.random.default_rng(7)
        _a, _b = int(1.0 * _sr), int(1.22 * _sr)
        _sig[_a:_b] += (0.35 * _rng.standard_normal(_b - _a)).astype("float32")
        _ne = _ndetect(_sig, _sr)
        check(any(e["kind"] == "cough" and abs(e["start"] - 1.0) < 0.12 and abs(e["dur"] - 0.22) < 0.12 for e in _ne["events"]),
              "noise_events：白噪爆发(0.22s)夹在低音里 → 判为咳嗽候选")
        _ne0 = _ndetect((0.05 * _np.sin(2 * _np.pi * 220 * _t)).astype("float32"), _sr)
        check(not _ne0["events"], "noise_events：纯人声正弦不误报")
        _cr = _ncut([{"start": 1.0, "end": 1.22}])
        check(len(_cr) == 1 and _cr[0][0] <= 1.0 and _cr[0][1] >= 1.22, "noise_events：候选扩边成剪除区间")
        from tighten import plan_cuts as _pcs
        _kept, _rem = _pcs(10.0, [(4.0, 4.8)], max_pause=0.38, keep=0.28, drop=[(2.0, 2.4)])
        check(any(abs(a - 2.0) < 0.01 and abs(b - 2.4) < 0.01 for a, b in _rem) and all(not (a < 2.3 and b > 2.1) for a, b in _kept),
              "tighten：drop 区间整段剪除（并在 kept 里剔除）")
        _k0, _r0 = _pcs(10.0, [(4.0, 6.0)], max_pause=0.0, keep=0.0, drop=[(2.0, 2.4)])
        check(len(_r0) == 1 and abs(_r0[0][0] - 2.0) < 0.01, "tighten：max_pause=0 只剪 drop、不动停顿（cut-noise 走这条路）")
        from own_assets import match as _omatch
        _oi = [dict(file="a.png", title="t", keywords=["效果图", "构思"]), dict(file="b.png", title="t2", keywords=["OCR"])]
        _ob, _oh = _omatch("你连构思一张这样的像样的效果图", _oi)
        check(_ob and _ob["file"] == "a.png" and len(_oh) == 2, "own_assets：字幕命中关键词最多的自有素材优先")
        _bp4 = (ROOT / "scripts/build_official_preview.py").read_text(encoding="utf-8")
        check("layout === 'ring'" in _bp4 and "animateRing" in _bp4 and "layout === 'float'" in _bp4 and "animateFloat" in _bp4,
              "接管新布局：ring（文字环绕词卡绕徽章）+ float（词卡错落漂浮）")
        check("mode-card" in _bp4 and "brCardImg" in _bp4 and "br-card-cap" in _bp4, "B-roll 截图卡：自有素材不裁界面，居中卡片+标题说明+光扫")
        _core3 = (ROOT / "scripts/core.py").read_text(encoding="utf-8")
        check("'ring':(2,4)" in _core3 and "'float':(2,5)" in _core3, "core.validate：ring 2-4 / float 2-5")
        _st4 = (ROOT / "scripts/studio.py").read_text(encoding="utf-8")
        check("cut-noise" in _st4 and "def cut_noise" in _st4 and "def noise_gate" in _st4 and "'noise'" in _st4 and "noise_sheet.jpg" in _st4,
              "studio：cut-noise 剪复核区间（重排 SRT/词轴）+ noise 候选与联系表")
        _pl4 = (ROOT / "scripts/planner.py").read_text(encoding="utf-8")
        check("own_items" in _pl4 and "mode='card'" in _pl4 and "_own_match" in _pl4, "planner：自有素材优先于图库，写成 mode=card 截图卡")

        # ---- 3.8.2: 剪口淡入淡出（硬剪不再爆音）----
        _tg2 = (ROOT / "scripts/tighten.py").read_text(encoding="utf-8")
        check("afade=t=in:st=0" in _tg2 and "afade=t=out:st=" in _tg2, "tighten：每段剪口 8ms 淡入淡出（afade）")
        check(read(ROOT / "templates/format.v5.json")["skill_version"] == "3.8.4" and read(ROOT / "templates/format.v5.json")["version"] == "5.18",
              "format：skill_version 3.8.4 / 契约 5.18")
        _pv3 = (ROOT / "scripts/build_official_preview.py").read_text(encoding="utf-8")
        check("body.t-cream #broll.mode-card .br-no { color: #1E1F22" in _pv3 and "body.t-cream #broll.mode-card .br-cat" in _pv3 and "body.t-cream #broll.mode-card .br-bar" in _pv3,
              "奶油主题：自有素材截图卡头部（序号/来源/标签/顶条）深字红标")
        _rp3 = (ROOT / "scripts/render_parallel.py").read_text(encoding="utf-8")
        check("rx, ry = (sx1 - sx0) / float(dw)" in _rp3 and "ins * rx" in _rp3 and "ins * ry" in _rp3,
              "pip_match：内缩按源/成片同比例换算（圆角 PIP 校验不误判）")

        # ---- 3.8.4: poster theme for bold_poster (亮黄海报) ----
        _bd = next(x for x in read(ROOT / "templates/styles.json")["styles"] if x["id"] == "bold_poster")
        check(_bd.get("theme") == "poster" and _bd["recipes"]["number"] == ["counter-roll"] and _bd["takeover"]["layouts"]["2"] == "poster",
              "bold_poster 风格包：theme=poster（亮黄海报）+ 配方/布局不变")
        check("body.t-poster #stage" in _pv3 and "body.t-poster .v-takeover .tk-bg::after" in _pv3 and "body.t-poster .v-takeover .tk-foot:empty" in _pv3
              and "const POSTER = STYLE.theme === 'poster'" in _pv3 and "document.body.classList.add('t-poster')" in _pv3
              and "POSTER ? 0.55 : 0.32" in _pv3 and "body.t-poster .v-versus .vs-panel.right" in _pv3,
              "预览：body.t-poster 海报主题 + POSTER/LIGHT 分支（接管/标注/已读项亮度）")
        _mc4 = (ROOT / "scripts/make_cover.py").read_text(encoding="utf-8")
        check('"--theme"' in _mc4 and "POSTER_CSS" in _mc4 and '"poster"' in _mc4 and "palette" in read(ROOT / "templates/format.v5.json")["theme_poster"],
              "make_cover：--theme poster 海报封面 + format theme_poster 契约")
        if a.integration:
            src=p/'src.mp4'
            dst=p/'dst.mp4'
            worker=p/'test.mjs'
            subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','testsrc2=s=720x1272:r=30:d=16,scroll=horizontal=0.01','-an','-c:v','libx264','-preset','ultrafast',str(src)],check=True)
            worker.write_text("""import {execFileSync} from 'node:child_process';
const a=process.argv;execFileSync('ffmpeg',['-v','error','-i',a[a.indexOf('--master')+1],'-vf',"drawbox=x=0:y=0:w=iw:h=ih:color=black:t=fill:enable='between(t,6,7.99)'",'-an','-c:v','libx264','-preset','ultrafast',a[a.indexOf('--out')+1]]);""",encoding='utf8')
            r=subprocess.run([sys.executable,str(scripts/'render_parallel.py'),'--script',str(worker),'--master',str(src),'--out',str(dst),'--workers','1','--no-audio','--match-mad','2','--skip-disk-check'],capture_output=True)
            rr=read(p/'dst_seg/render_report.json')
            check(r.returncode!=0 and rr['status']=='FAIL' and rr['black_runs'] and rr['footage_match']['still_runs'] and rr['footage_match']['mad_thresh']==2,'16秒中插入2秒黑屏，强制拦截')
            bad=compare_pip(src,src,dict(start_frame=0,end_frame=90),dict(cx=360,cy=520,r=300))
            check(not bad['source_ok'],'无人物滚动图不得冒充讲者')
    print(json.dumps(dict(ok=True,count=len(tests),tests=tests),ensure_ascii=False,indent=2))
if __name__=='__main__':main()
