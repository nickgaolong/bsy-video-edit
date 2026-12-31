"""Shared project paths, integrity checks and timeline rules."""
from pathlib import Path
import json, hashlib, math, os, re, subprocess, tempfile
ROOT=Path(__file__).resolve().parent.parent
# Prefer the active environment. The local Windows launcher also supports a separate OpenCV install.
import sys,importlib.util
_local=Path("D:/BSY-Video-Runtime-3.0/cv")
if os.name=="nt" and _local.is_dir() and importlib.util.find_spec("cv2") is None:
    sys.path.append(str(_local))
def save(p,obj):
    p=Path(p)
    p.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile('w',dir=p.parent,encoding='utf8',delete=False) as f:
        json.dump(obj,f,ensure_ascii=False,indent=2,allow_nan=False)
    os.replace(f.name,p)
def read(p,default=None):
    if default is not None and not Path(p).exists(): return default
    return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def sha(p):
    with open(p,'rb') as f:
        h=hashlib.sha256()
        for chunk in iter(lambda:f.read(1048576),b''): h.update(chunk)
    return h.hexdigest()
def require(ok,reason):
    if not ok: raise ValueError(reason)
def local(base,name):
    p=(base/name).resolve()
    require(p.is_relative_to(base.resolve()) and p!=base.resolve(),f'路径超出工程 {name}')
    return p
def safe_name(name):
    require(re.fullmatch(r'[^\\/:*?"<>|\x00-\x1f]+',name) and name.strip(' .')==name,'请输入单层文件名')
    return name
def probe(p):
    out=subprocess.check_output(['ffprobe','-v','error','-count_packets','-show_streams','-of','json',str(p)])
    return {s['codec_type']:s for s in json.loads(out)['streams'] if s['codec_type'] in ('video','audio')}
def cfg(p):
    return read(p/'preview/takeover.json',{'nodes':{}}),read(p/'preview/broll.json',{'items':[]}),read(p/'preview/punch.json',{'punch':[],'emphasis':[]})
def inputs(p):
    tk,br,pu=cfg(p)
    files=['MOTION_PLAN.json','edit/script-aligned.srt','edit/word-timeline.json','preview/takeover.json','preview/broll.json','preview/punch.json','preview/style.json','preview/index.html','preview/runtime/gsap.min.js','brand.json']
    files+=['preview/'+x['img'] for x in br['items']]
    return {f:sha(local(p,f)) if local(p,f).is_file() else None for f in sorted(set(files))}
def interval(x,d):
    a,b=x['start'],x['end']
    require(0<=a<b<=d+.04,f'无效时间 {a}–{b}，片长 {d}')
    return a,b
def overlaps(x,y):
    return min(x['end'],y['end'])-max(x['start'],y['start'])>.001
def validate(p,plan,caps):
    tk,br,pu=cfg(p)
    d=plan['timeline_duration']
    master=p/'edit/rough_cut_v3.mp4'
    v=probe(master)['video']
    require((v['width'],v['height'])==(720,1272) and v['avg_frame_rate']=='30/1','母版需 720×1272 恒定 30 帧')
    require(abs(int(v['nb_read_packets'])/30-d)<.05,'动效时间轴与母版不一致')
    require(caps,'缺字幕')
    nodes={x['node_id']:x for x in plan['nodes']}
    require(len(nodes)==len(plan['nodes']),'节点编号重复')
    require(set(tk['nodes'])<=nodes.keys(),'接管节点不存在 '+str(set(tk['nodes'])-nodes.keys()))
    for group in (caps,pu.get('punch',[]),br['items']):
        last=0
        for x in group:
            a,b=interval(x,d)
            require(a>=last-.001,'存在乱序或重叠时间段 '+str(a))
            last=b
    # 3.4.0: section-head 是贯穿整段的章节头（背景层），允许覆盖后续卡片；其余节点仍必须顺序不重叠
    last=0
    for x in plan['nodes']:
        a,b=interval(x,d)
        if x.get('recipe_id')=='section-head':
            require((x.get('preview_title') or '').strip(),'section-head 需要 preview_title')
            continue
        if x.get('recipe_id') in ('doc-mark','key-card','paper-strip'):
            require((x.get('preview_title') or '').strip(),x['recipe_id']+' 需要 preview_title')
        require(a>=last-.001,'存在乱序或重叠时间段 '+str(a))
        last=b
    warnings=[]
    axes=read(p/'edit/word-timeline.json',[])
    if isinstance(axes,dict): axes=axes.get('words',[])
    times=[w['startMs']/1000 for w in axes]
    for k,x in tk['nodes'].items():
        a,b=interval(nodes[k],d)
        layout=x.get('layout','rows')
        limits={'grid':(2,4),'rows':(2,5),'deck':(3,3),'poster':(2,3),'orbit':(3,5),'terminal':(2,3),'ladder':(2,3),'ring':(2,4),'float':(2,5)}
        require(layout in limits,'未知版式 '+layout)
        if 'decor' in x: require(x['decor'] in ('grid','dots','lines','none','auto'),'未知底纹 '+str(x['decor']))
        lo,hi=limits[layout]
        require(lo<=len(x['items'])<=hi and b-a>=3,f'{k} 条数或可读时间不足')
        prev=a-.11
        for item in x['items']:
            t=item['reveal']
            require(item['label'].strip() and item['label']!=x['title'],f'{k} 标题或条目错误')
            require(a+.3<=t<=b-.65 and t-prev>=.4,f'{k} 逐项时间无效或太密')
            require(any(abs(t-u)<=.08 for u in times),f'{k} {t}s 不在剪后词轴上')
            prev=t
    for x in pu.get('punch',[]):
        require(not any(overlaps(nodes[k],x) for k in tk['nodes']),'大字遮挡接管')
    for x in br['items']:
        img=local(p/'preview',x['img'])
        require(img.is_file() and img.suffix.lower() in ('.jpg','.png','.jpeg','.webp') and x.get('credit','').strip(),'请核实图片和署名 '+str(img))
        require(x['start']>=2.4 and not any(overlaps(x,n) for n in plan['nodes']+pu.get('punch',[])),'素材与开场、动效或大字冲突')
    for x in pu.get('emphasis',[]):
        require(0<=x['cap']<len(caps) and x['phrase'] and x['phrase'] in caps[x['cap']]['text'],'字幕标注未命中 '+str(x.get('phrase')))
        interval(x,d)
        require(overlaps(x,caps[x['cap']]),'标注未落在目标字幕')
        if any(overlaps(x,b) for b in br['items']): warnings.append('素材期间隐藏标注 '+x['phrase'])
    if sum(x['end']-x['start'] for x in br['items'])>d*.12: warnings.append('素材超过默认时长预算，请确认必要性')
    sp=p/'preview/style.json'
    if sp.is_file():
        from style import load_styles
        rec=read(sp)
        require(rec.get('style_id') in [x['id'] for x in load_styles()],'preview/style.json 风格无效')
        if (rec.get('pack') or {}).get('theme') != 'cream':
            cream_only={'section-head','check-chips','stamp-slam','doc-mark','key-card','paper-strip'}
            used=[str(x.get('node_id'))+':'+str(x.get('recipe_id')) for x in plan['nodes'] if x.get('recipe_id') in cream_only]
            if used:
                warnings.append('深色风格使用奶油向配方 '+','.join(used)+'：卡片会进入人脸比对区(y300-750)，render 的 footage_match 会拦；请改用顶部安全带配方，或换 cream_editorial（pip_match 口径）')
    ok,missing=brief_status(p)
    if not ok: warnings.append('内容判断未完成：preview/content_brief.json 五问缺 '+','.join(missing)+'（studio render 前必须填完）')
    return warnings

BRIEF_KEYS=(('audience','目标人群'),('pain','核心痛点'),('emotion','情绪'),('contrast','关键反差'),('reason_to_watch','观看理由'))
def brief_status(p):
    """Return (ok, missing_labels). Five answers in preview/content_brief.json must be non-empty."""
    f=Path(p)/'preview/content_brief.json'
    if not f.is_file(): return False,[x[1] for x in BRIEF_KEYS]
    try:
        d=read(f)
    except Exception:
        return False,['content_brief.json 无法解析']
    missing=[label for k,label in BRIEF_KEYS if not str(d.get(k,'')).strip()]
    return (not missing),missing

def brief_ok(p):
    return brief_status(p)[0]

def timeline_hash(p):
    return {f:sha(p/f) for f in ['MOTION_PLAN.json','preview/takeover.json','preview/broll.json','preview/punch.json','preview/style.json','edit/script-aligned.srt'] if (p/f).is_file()}
