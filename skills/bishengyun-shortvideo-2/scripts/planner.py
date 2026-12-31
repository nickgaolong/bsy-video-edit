"""Conservative, style-aware first pass. Never invents words, timestamps, claims or unreviewed footage.

    python planner.py --project <proj>   (normally called by studio.py init/plan)

Inputs: edit/rough_cut_v3.mp4, edit/script-aligned.srt, optional edit/word-timeline.json, optional
assets/index.json (approved images only), preview/style.json or templates/styles.json.
Outputs: preview/style.json, CONTENT_LOGIC.json, MOTION_PLAN.json, preview/{takeover,broll,punch}.json,
and a content_brief.json template when missing.

Per-episode differentiation is structural: style pack decides opening form (bigtext/question/card),
recipe palette per semantic (with round-robin alternation inside an episode), takeover layout map and
cadence, fx density, b-roll budget/duration — while build_sfx_plan.py uses the same pack for its sound palette.
"""
from __future__ import annotations

import re
import shutil
from pathlib import Path

from core import *  # noqa: F401,F403  (ROOT, read, save, require, probe, sha, local)
from build_official_preview import parse_srt
import style as style_mod

ORD = '一二三四五'
COUNT = re.compile(r'([二两三四五2-5])大?(?:类|种|个方向|个步骤|个问题|个原因|个方面|点)')
TOPICS = {'返工': '返工|重印|改稿|改了.*次', '报价': '报价|比价|询价', '打印': '打印|印刷|复印|喷绘',
          '设计': '设计|排版|矢量|修图', '交付': '交付|交货|送货', '门店': '门头|门店|招牌',
          '装订': '装订|胶装', '收款': '收款|回款|到账'}
RESULT_RE = re.compile(r'^(所以|总之|记住|最后|结论|说到底)|就是一句话|核心就(是|一句话)')
POSITIVE_RE = re.compile(r'原生支持|支持.{0,6}了|发布了|上线了|新功能|好消息|省了|免费|降低了|降价|普及')
PAIN_RE = re.compile(r'返工|改稿|拖欠|亏损|不赚钱|客流少|没利润|比价|压价|没办法|但是.{0,18}(贵|高|亏|难|麻烦)|成本.{0,4}(高|贵)|费用.{0,4}(高|贵)|比较.{0,3}(高|贵)|太贵|太亏|折腾|吃亏|踩坑|风险')
HOOK_RE = re.compile(r'好消息|坏消息|大更新|新功能|降价了?|涨价了?|免费了?|省钱了?|太亏了|别急着?|注意了?|听我说|总结一下')
QUESTION_RE = re.compile(r'[？?]')
CN_DIGIT = {'一': 1, '二': 2, '两': 2, '三': 3, '四': 4, '五': 5, '六': 6, '七': 7, '八': 8, '九': 9, '十': 10, '百': 100, '千': 1000, '万': 10000}
AMOUNT_RE = re.compile(r'([0-9]{1,5})\s*(块钱|块|毛钱|毛|元|万|亿|家|张|人|天|年|次|%|％)')  # digits + any unit (spaces allowed)
CN_AMOUNT_RE = re.compile(r'([一二两三四五六七八九十百千万])(块钱|块|毛钱|元|万|亿|%|％)')  # Chinese numeral only for money/percent
AMOUNT_EXCLUDE = re.compile(r'不|没|不到|大约|左右|超过|至少|最多|大概|可能|去年|以前|几|多少|[至~～]|\d[.,，]\d')


def clean(t: str) -> str:
    return re.sub(r'[，。！？!?,、：:；;\s"\u201c\u201d]', '', t or '').strip()


def pick_recipe(pack: dict, key: str, used: dict) -> str:
    options = pack.get('recipes', {}).get(key) or ['impact-pop']
    r = options[used.get(key, 0) % len(options)]
    used[key] = used.get(key, 0) + 1
    return r


def detect_board(caps, i, words, layouts=None):
    """Return (last_caption_index, takeover_config) only when the enumeration is really spoken out."""
    start = caps[i]['start']
    m = COUNT.search(caps[i]['text'])
    if not m or not words:
        return None
    symbol = m[1].replace('两', '二')
    n = int(symbol) if symbol.isdigit() else ORD.index(symbol) + 1
    items = []
    for j in range(i, min(i + 2 * n + 2, len(caps))):
        c = caps[j]
        if c['end'] - start > 24:
            break
        if re.search('只讲|先聊一个|只说|只看', c['text']):
            return None
        matches = list(re.finditer(r'第([一二三四五1-5])(?:类|个|种|步|点)?[，、： :是]*([^，。；、！？\s]+?)(?=[，。；、！？\s]|第[一二三四五1-5]|$)', c['text']))
        for mat in matches:
            if mat[1] not in (ORD[len(items)], str(len(items) + 1)):
                return None
            label = mat[2]
            if len(label) > 9 or len(label) < 2:
                return None
            seq = [w for w in words if c['start'] - .07 <= w['startMs'] / 1000 < c['end']]
            flat = ''.join(w['text'] for w in seq)
            idx = flat.find(label)
            if idx < 0:
                return None
            position = [w['startMs'] / 1000 for w in seq for _ in w['text']][idx]
            if position - start < .35 or (items and position - items[-1]['reveal'] < .8):
                return None
            items.append(dict(label=label, reveal=position))
            if len(items) == n:
                if c['end'] - start < 3 or c['end'] - position < .8 or len({x['label'] for x in items}) != n:
                    return None
                table = layouts or {2: 'poster', 3: 'deck', 4: 'grid', 5: 'rows'}
                layout = table.get(n) or table.get(str(n)) or {2: 'poster', 3: 'deck', 4: 'grid', 5: 'rows'}[n]
                if max(len(x['label']) for x in items) > 6:
                    layout = 'rows'
                return j, dict(title=m[0], kicker='毕昇云 · 分项讲解', code='BSY / LIST', back_num=f'{n:02}',
                               layout=layout, items=items, footer='')
    return None


SEQ_RE = re.compile(r'怎[么样]([^，。；！？、\s]{1,12}?)的')
SEQ_TRIM = re.compile(r'人家|可以|能够|马上|立马|一定|全都?')
SEQ_PRE = re.compile(r'^(?:你|我|他|她|咱|咱们|第二天|晚上|白天|然后|接着|还有|再|先|要|得|就|把|去|来)+')


def detect_sequence(caps, i, words, layouts=None):
    """Non-ordinal sequential enumeration: a chain of "怎么…的 / 如何…的" steps across consecutive captions.

    Example (ep1): "你把你晚上怎么进场的 / 门头怎么拆的啊？ / 怎么还原现场的 / 第二天怎么保证人家可以营业的 /
    这些过程，你把它给拍下来" -> labels 进场 / 拆门头 / 还原现场 / 保证营业.
    Only labels built from spoken words are used; requires a word axis (real or approx) for reveal times.
    """
    if not words:
        return None
    start = caps[i]['start']
    items = []
    j = i
    while j < len(caps) and j < i + 5:
        c = caps[j]
        if c['end'] - start > 24 or (items and c['start'] - caps[j - 1]['end'] > 0.9):
            break
        t = c['text'].strip()
        m = SEQ_RE.search(t)
        if not m:
            break
        verb = m.group(1)
        core = SEQ_TRIM.sub('', verb)
        if len(core) < 2:
            # single-character verb: attach the noun spoken right before "怎么" (门头怎么拆的 -> 拆门头)
            pre = SEQ_PRE.sub('', t[:m.start()]).strip('，。！？!?、： ')
            noun = pre[-2:] if len(pre) >= 2 else ''
            label = (core + noun) if noun else core
        else:
            label = core
        if not (2 <= len(label) <= 7):
            return None
        seq = [w for w in words if c['start'] - .02 <= w['startMs'] / 1000 < c['end'] and str(w.get('text', '')).strip()]
        flat = ''.join(str(w['text']) for w in seq)
        times = [w['startMs'] / 1000 for w in seq]
        idx = flat.find(core[0])
        if idx < 0 or idx >= len(times):
            return None
        position = times[idx]
        if position - start < .35 or (items and position - items[-1]['reveal'] < .45):
            return None
        items.append(dict(label=label, reveal=round(position, 3)))
        j += 1
    n = len(items)
    if n < 3:
        return None
    # optional trailing clause that names the list ("这些过程，你把它给拍下来")
    end_idx = j - 1
    trailing = ''
    if j < len(caps):
        c = caps[j]
        tt = c['text'].strip()
        if (c['start'] - caps[j - 1]['end'] <= 0.9 and c['end'] - start <= 24 and not SEQ_RE.search(tt)
                and len(clean(tt)) <= 14):
            trailing = clean(tt)
            end_idx = j
    if caps[end_idx]['end'] - start < 3:
        return None
    if items[-1]['reveal'] > caps[end_idx]['end'] - .65:
        return None
    if len({x['label'] for x in items}) != n:
        return None
    if not trailing:
        trailing = re.sub(r'^(?:这些|这个|那些|这|那)', '', clean(caps[end_idx]['text']))[:10]
    title = re.sub(r'^(?:这些|这个|那些|这|那)|你把它|把它|你们|你|就|给|都|也|先', '', trailing).strip()[:8]
    if len(title) < 2:
        title = '分项讲解'
    table = layouts or {2: 'poster', 3: 'deck', 4: 'grid', 5: 'rows'}
    layout = table.get(n) or table.get(str(n)) or {2: 'poster', 3: 'deck', 4: 'grid', 5: 'rows'}[n]
    if max(len(x['label']) for x in items) > 6:
        layout = 'rows'
    return end_idx, dict(title=title, kicker='毕昇云 · 分项讲解', code='BSY / LIST', back_num=f'{n:02}',
                         layout=layout, items=items, footer='')


def _hook_near(caps, max_len=8, question=False, limit=4):
    for c in caps[:limit]:
        # opening punch must not put words on screen long before they are spoken
        if not question and c['start'] > 0.8:
            continue
        if question and c['start'] > 2.6:
            continue
        t = clean(c['text'])
        if not 2 <= len(t) <= max_len:
            continue
        if question:
            if QUESTION_RE.search(c['text']):
                return c, t
        elif not QUESTION_RE.search(c['text']) and not re.match(r'^第[一二三四五1-5]|^(首先|然后|最后|另外)', t):
            return c, t
    # fallback: an explicit hook word inside the first two captions (a substring of what was actually said)
    for c in caps[:2]:
        if not question and c['start'] > 0.8:
            continue
        if question and c['start'] > 2.6:
            continue
        m = HOOK_RE.search(c['text'])
        if m:
            return c, m.group(0)
    return None


def _span(x):
    return dict(start=float(x['start']), end=float(x['end']))


def _has_overlap(a, b):
    return min(a['end'], b['end']) - max(a['start'], b['start']) > 0.001


def plan(p, style_id=None, history=None):
    p = Path(p).resolve()
    rec = style_mod.choose(p, history=history, requested=style_id)
    pack = rec['pack']
    caps = parse_srt(p / 'edit/script-aligned.srt')
    words = read(p / 'edit/word-timeline.json', [])
    if isinstance(words, dict):
        words = words.get('words', [])
    duration = int(probe(p / 'edit/rough_cut_v3.mp4')['video']['nb_read_packets']) / 30
    for f in ['MOTION_PLAN.json', 'preview/punch.json', 'preview/broll.json', 'preview/takeover.json', 'CONTENT_LOGIC.json']:
        require(not (p / f).exists(), '已存在方案，请保留人工修改并使用 build 或新建项目')
    index = read(p / 'assets/index.json', {'assets': []})
    pool = [x for x in index['assets'] if x.get('review') == 'approved' and x['kind'] == 'image' and x.get('credit')]
    pool.sort(key=lambda x: x.get('source') != 'local')
    # 3.8.1 自有素材（产品截图/门店实拍/案例图）：优先于图库；命中 manifest 关键词就用，做成截图卡不裁界面
    own_items = []
    try:
        from own_assets import install as _own_install, match as _own_match
        own_items = _own_install(p)
    except Exception as _exc:
        print('[warn] 自有素材接入跳过：%s' % _exc)

    broll_cfg = pack.get('broll') or {}
    budget = float(broll_cfg.get('budget', 0.12))
    broll_sec = float(broll_cfg.get('seconds', 2.4))
    tk_cfg = pack.get('takeover') or {}
    tk_layouts = tk_cfg.get('layouts') or {2: 'poster', 3: 'deck', 4: 'grid', 5: 'rows'}
    tk_gap = float(tk_cfg.get('min_gap_s', 12))
    opening = pack.get('opening') or {'mode': 'bigtext', 'kicker': '毕昇云'}
    closing = pack.get('closing') or {'mode': 'none', 'kicker': ''}
    used = {}
    used_amounts = set()

    notes, nodes, tk, shots, punch = [], [], {}, [], []
    used_sha = set()
    last = -20.0
    end_board = -20.0
    spent = 0.0
    skip = -1
    opening_card_end = 0.0

    # ---- opening card style: a real hero card at 0s instead of an opening punch ----
    if opening.get('mode') == 'card' and caps and caps[0]['start'] <= 0.6 and duration >= 2.5:
        end = min(2.2, duration)
        node = dict(node_id='motion-001', start=0.0, end=end, recipe_id='impact-pop', semantic_tag='conclusion',
                    preview_title=clean(caps[0]['text'])[:8] or '先说结论', preview_body='')
        nodes.append(node)
        notes.append(dict(start=0.0, end=end, quote=caps[0]['text'], topic='', choice='开场卡片',
                          reason='风格卡选择以卡片开场（无开场大字）', node_id=node['node_id']))
        opening_card_end = end
        last = end

    for i, c in enumerate(caps):
        if i <= skip:
            continue
        s, e, t = c['start'], c['end'], c['text']
        strip = t.strip('，。！？!?, \n')
        core = clean(t)
        topic = next((k for k, v in TOPICS.items() if re.search(v, t)), '')
        amount_m = None
        if not AMOUNT_EXCLUDE.search(strip):
            m = AMOUNT_RE.search(strip) or CN_AMOUNT_RE.search(strip)
            if m and (m.group(1).isdigit() or m.group(1) in CN_DIGIT):
                val = int(m.group(1)) if m.group(1).isdigit() else CN_DIGIT[m.group(1)]
                unit = {'块钱': '元', '块': '元', '毛钱': '毛'}.get(m.group(2), m.group(2))
                amount_m = (val, unit)
        row = dict(start=s, end=e, quote=t, topic=topic, choice='真人', reason='保留说话节奏和表情')
        notes.append(row)
        nid = f'motion-{len(nodes) + 1:03d}'
        board = detect_board(caps, i, words, layouts=tk_layouts) or detect_sequence(caps, i, words, layouts=tk_layouts)
        if board and s >= opening_card_end + 0.8 and s - end_board >= tk_gap and len(tk) < max(1, int(duration / 45) + 1):
            skip, config = board
            end_board = caps[skip]['end']
            nodes.append(dict(node_id=nid, start=s, end=end_board, recipe_id='stagger-list', semantic_tag='list',
                              preview_title=config['title']))
            tk[nid] = config
            row.update(choice='分项讲解', reason='完整列举，逐项有词级时间', end=end_board, items=config['items'], node_id=nid)
            last = end_board
            continue
        if e - s < 1.4 or s - last < 1.3 or re.search('我自己|我当时|说实话|我也经历', t):
            continue
        if own_items and s >= 2.4 and e - s >= 1.2 and s - last >= 1.3 and spent + broll_sec <= duration * budget:
            oit, hits = _own_match(t, own_items)
            if oit and oit['sha256'] not in used_sha:
                img = 'assets/own/' + oit['file']
                src = local(p / 'assets/own', oit['file'])
                target = local(p / 'preview', img)
                target.parent.mkdir(parents=True, exist_ok=True)
                if not target.exists():
                    shutil.copy2(src, target)
                shots.append(dict(id='br-' + str(i), start=s, end=min(s + broll_sec, duration), img=img, mode='card',
                                  cat='自有素材', credit=oit['credit'], title=oit['title'], desc=oit['desc'], note=t))
                row.update(choice='自有素材截图卡', reason='口播命中自有素材关键词：' + '/'.join(hits[:3]), img=img)
                used_sha.add(oit['sha256'])
                spent += broll_sec
                last = s + broll_sec
                continue
        if topic and s >= 2.4 and e - s >= 1.4 and spent + broll_sec <= duration * budget:
            for x in pool:
                if topic not in x.get('approved_tags', []) or x['sha256'] in used_sha:
                    continue
                source = local(p / 'assets', x['path'])
                require(sha(source) == x['sha256'], '素材审核后发生变化')
                img = 'assets/selected/' + x['sha256'] + source.suffix
                target = local(p / 'preview', img)
                target.parent.mkdir(parents=True, exist_ok=True)
                if not target.exists():
                    shutil.copy2(source, target)
                shots.append(dict(id='br-' + str(i), start=s, end=min(s + broll_sec, duration), img=img, cat=topic,
                                  credit=x['credit'], note=t))
                row.update(choice='实拍素材', reason='已审核画面与口播主题一致', img=img)
                used_sha.add(x['sha256'])
                spent += broll_sec
                last = s + broll_sec
                break
            if row['choice'] == '实拍素材':
                continue
        # question → first one may become a full-screen question punch; the rest become focus cards
        if QUESTION_RE.search(t) and 2 <= len(core) <= 14:
            if pack.get('question_mode', 'punch') == 'punch' and not punch and s >= 2.45:
                punch.append(dict(id='question-' + str(i), type='question', start=s, end=e, kicker='开门见山',
                                  text=strip, sub='', size=min(112, 640 // len(core))))
                row.update(choice='问题强调', reason='原话明确提问', node_id=None)
                continue   # a punch is not a card node; it must not push the next card away
            recipe = pick_recipe(pack, 'question', used)
            nodes.append(dict(node_id=nid, start=s, end=e, recipe_id=recipe, semantic_tag='question',
                              preview_title=strip, preview_body=''))
            row.update(choice='问题卡片', reason='原话明确提问（风格卡用卡片/已用过一次大字）', node_id=nid)
            last = e
            continue
        if amount_m and len(core) <= 22 and amount_m[0] not in used_amounts:
            recipe = pick_recipe(pack, 'number', used)
            node = dict(node_id=nid, start=s, end=e, recipe_id=recipe, semantic_tag='number',
                        preview_title='经营数字' if recipe == 'counter-roll' else strip,
                        preview_body=strip if recipe == 'counter-roll' else '')
            if recipe == 'counter-roll':
                node.update(preview_target_number=int(amount_m[0]), preview_unit=amount_m[1])
            nodes.append(node)
            used_amounts.add(amount_m[0])
            row.update(choice='数字强调', reason='原句包含明确数量', node_id=nid)
            last = e
            continue
        if len(core) <= 12 and RESULT_RE.search(core):
            recipe = pick_recipe(pack, 'result', used)
            nodes.append(dict(node_id=nid, start=s, end=e, recipe_id=recipe, semantic_tag='result',
                              preview_title=strip, preview_body=''))
            row.update(choice='结论强调', reason='收束/结论句（风格卡配方：' + recipe + '）', node_id=nid)
            last = e
            continue
        if len(core) <= 14 and POSITIVE_RE.search(core) and not COUNT.search(t):
            recipe = pick_recipe(pack, 'result', used)
            nodes.append(dict(node_id=nid, start=s, end=e, recipe_id=recipe, semantic_tag='result',
                              preview_title=strip, preview_body=''))
            row.update(choice='利好强调', reason='原句含明确利好/变化（风格卡配方：' + recipe + '）', node_id=nid)
            last = e
            continue
        if COUNT.search(t) and len(strip) <= 12:
            recipe = pick_recipe(pack, 'list', used)
            nodes.append(dict(node_id=nid, start=s, end=e, recipe_id=recipe, semantic_tag='list',
                              preview_title=strip, preview_body=''))
            row.update(choice='分类提示', reason='只报分类未逐项展开：卡片提示不切全屏', node_id=nid)
            last = e
            continue
        if PAIN_RE.search(t) and len(core) <= 14:
            recipe = pick_recipe(pack, 'warning', used)
            nodes.append(dict(node_id=nid, start=s, end=e, recipe_id=recipe,
                              semantic_tag='warning', preview_title=strip, preview_body=''))
            row.update(choice='短句强调', reason='痛点短句（风格卡配方：' + recipe + '）', node_id=nid)
            last = e

    # ---- opening punch (bigtext / early question) ----
    if opening.get('mode') != 'card' and caps and duration >= 1.2:
        early_tk = [n for n in nodes if n['node_id'] in tk and n['start'] < 2.45]
        if not early_tk:
            type_, text_ = 'bigtext', ''
            if opening.get('mode') == 'question':
                q = _hook_near(caps, 8, question=True, limit=4)
                if q:
                    type_, text_ = 'question', q[1]
            if not text_:
                h = _hook_near(caps, 10, question=False, limit=4)
                if h:
                    text_ = h[1]
            if text_:
                end = round(min(2.34, duration), 3)
                full = clean(caps[0]['text'])
                punch.append(dict(id='punch-00', type=type_, start=0.0, end=end,
                                  kicker=opening.get('kicker', '毕昇云'), text=text_,
                                  sub='' if (type_ == 'question' or len(full) <= 8) else full,
                                  size=min(156, 590 // max(1, len(text_)))))
                notes.append(dict(start=0.0, end=end, quote=caps[0]['text'], topic='', choice='开场大字',
                                  reason=f'风格卡开场方式 {opening.get("mode")}：{type_}「{text_}」', node_id='punch-00'))

    # ---- closing punch (only when style asks and a clean short last sentence exists) ----
    closing_start = None
    if closing.get('mode') == 'bigtext' and caps and duration >= 8:
        tk_windows = [dict(start=float(n['start']), end=float(n['end'])) for n in nodes if n['node_id'] in tk]
        for c in reversed(caps[-8:]):
            t = clean(c['text'])
            if not 2 <= len(t) <= 10 or QUESTION_RE.search(c['text']) or c['start'] < duration * 0.55:
                continue
            span = dict(start=round(c['start'], 3), end=round(min(c['end'], c['start'] + 2.2, duration), 3))
            if span['end'] - span['start'] < 1.0:
                continue
            if any(s.get('closing') for s in punch):
                break
            if any(_has_overlap(span, w) for w in tk_windows) or any(_has_overlap(span, x) for x in shots):
                continue
            if any(_has_overlap(span, _span(x)) for x in punch):
                continue
            closing_start = span['start']
            punch.append(dict(id='punch-close', type='bigtext', start=span['start'], end=span['end'],
                              kicker=closing.get('kicker', '毕昇云'), text=t, sub='',
                              size=min(156, 590 // max(1, len(t))), closing=True))
            notes.append(dict(start=span['start'], end=span['end'], quote=c['text'], topic='', choice='收尾大字',
                              reason=f'风格卡收尾：bigtext「{t}」', node_id='punch-close'))
            break

    # closing is the last beat: no card may start at/after it or overlap it
    if closing_start is not None:
        drop = {n['node_id'] for n in nodes if float(n['start']) >= closing_start - 0.05}
        if drop:
            nodes = [n for n in nodes if n['node_id'] not in drop]
            tk = {k: v for k, v in tk.items() if k not in drop}
    punch.sort(key=lambda x: float(x['start']))
    shots.sort(key=lambda x: float(x['start']))
    tk_ids = set(tk)
    stride = max(1, int(pack.get('fx_stride', 3)))
    fx_nodes = [n['node_id'] for i, n in enumerate(nodes) if i % stride == 0 and n['node_id'] not in tk_ids]
    if not fx_nodes and nodes and nodes[0]['node_id'] not in tk_ids:
        fx_nodes = [nodes[0]['node_id']]

    save(p / 'CONTENT_LOGIC.json', dict(audience='图文广告门店经营者', style_id=rec['style_id'],
                                        decisions=notes, budget=duration * budget, spent=spent))
    save(p / 'MOTION_PLAN.json', dict(timeline_duration=duration, nodes=nodes, camera_moves=[], fx_nodes=fx_nodes))
    save(p / 'preview/takeover.json', dict(nodes=tk))
    save(p / 'preview/broll.json', dict(items=shots))
    save(p / 'preview/punch.json', dict(punch=punch, emphasis=[]))

    brief = p / 'preview/content_brief.json'
    if not brief.exists():
        topics = sorted({n['topic'] for n in notes if n.get('topic')})
        save(brief, {
            "version": "1", "episode": p.name, "auto": True,
            "audience": "图文广告门店经营者", "pain": "", "emotion": "", "contrast": "", "reason_to_watch": "",
            "auto_hints": {"topics": topics, "note": "planner 生成的模板：把五问改成这条视频的具体答案；studio render 前必须填完"},
            "sentences": [],
        })
    return rec
