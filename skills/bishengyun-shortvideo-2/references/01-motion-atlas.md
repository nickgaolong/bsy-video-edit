# 顶部版式与动效图集（V3）

坐标以 720×1272 竖屏为基准（1080×1920 等比 ×1.5）。普通节点只占顶部安全带 y=28..278，不压人脸（人脸从 y≈290 起）。

## 一、8 种顶部版式

| 版式 | 触发配方 | 结构 | 入场 / 强调 | 退出 |
|---|---|---|---|---|
| `hero` | impact-pop | 语义胶囊 → 蓝→橙斜切缎带（46px 900 标题，逐字 yPercent 80 + rotateX 弹入）→ 深色副标题胶囊 | 缎带 scale .55→1 回弹 0.46s；停留 >1.5s 时呼吸放大 1.04 | 缎带放大淡出，副标题上移 |
| `warn` | warning-shake | 顶部斜纹警戒带 + `!` 圆标 + 30px 标题 + 琥珀标签组 | 左滑 skew 入场；边框闪黄；标签组 stagger 0.12 弹入；x ±8 抖动 | 左右 glitch 两下后上移淡出 |
| `versus` | compare-split / before-after | 标题行 + 左右独立面板（浅灰 vs 蓝渐变，clip-path 切角）+ 橙色描边 VS 圆章 | 左面板从 −56、右面板从 +56 回弹滑入；VS 章 rotate −100→−8 弹出；停留 >1.4s 时 VS 脉动 | 两板向两侧散开，VS 缩小 |
| `number` | counter-roll | 无卡片：语义胶囊 + 标题 + 96px 橙金数字（左右交替对齐）+ 单位 + 说明胶囊 + 底部渐变线 | 数字 scale .35 回弹旋转入场；说明上浮；数值由 `updateCaption(t)` 按时间缓动；>1.8s 时数字呼吸 | 数字上移缩小，余项淡出 |
| `flow` | connector-flow / timeline | 标题 + 等宽编号流程块（白底蓝号；因果语义换深琥珀底）+ 箭头 + 底部渐变线 | 块从 0.55 逐个弹入 stagger .16；箭头放大；随后按序高亮反白闪动 | 块逐个上移淡出 |
| `list` | stagger-list / split-reveal | 标题 + 独立清单行（白底、蓝左边、✓ 圆标；≥5 条加 `.dense` 压缩行高） | 行从 −48 依次滑入 stagger .1；✓ 旋转弹出；最后一条 ✓ 脉动 | 行向右淡出 |
| `focus` | focus-frame | 深色取景面板（扫描线纹理底 + 细蓝边）+ 四角 24px 蓝括号 + 标题**乱码解码** + 关键词组 | 面板 scale .94 入场；括号缩放归位；扫描光带自上而下 1–2 遍；括号闪橙；标题在 `updateCaption(t)` 中逐字从 `01<>/#%` 解出 | 面板缩小淡出 |
| `stamp` | approval-stamp | 橙框印章（顶行"毕昇云 · 结论" + 38px 主句）+ 扩散光环 + 说明胶囊 | 印章 rotate −22→−5、scale 2.3→1（power4.out）砸落；光环扩散；轻微回弹；>1.6s 时摆动 | 印章上移淡出 |

## 二、科技感 HUD 层（常驻，接管时隐藏）

- `#hudFrame`：顶部带四角 26px × 2px 蓝色括号，left/top 14px，width 692 / height 266。
- `#hudTop`：左上 `BSY // 2027 经营笔记`，右上 `SYNC` + 呼吸蓝点（11px Consolas，字距 .14em）。
- `#fxLayer`：原有光晕、48px 网格、组间扫光、粒子/光环池； 接管时降到 opacity 0，退出后恢复。
- 标题色散：`text-shadow: -2px 0 rgba(110,193,255,.55), 2px 0 rgba(255,138,43,.45), 0 6px 22px rgba(0,0,0,.6)`（零滤镜实现色散感）。
- 切角：警示条/对比板/接管卡用 `clip-path: polygon(...)` 切右上 14–18px，比圆角更"科技"。

## 三、确定性动效工具（可拷贝到任意 GSAP 预览页）

```js
// 逐字拆分：给 title 内每个字包一层 inline-block span.k-char
function splitChars(el){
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
// 乱码解码：必须由 updateCaption(t) 每帧调用，不能在 GSAP onUpdate 里做（seek 会跳过）
function scrambleTextAt(text, t, s, dur, seed){
  const chars = Array.from(text || '');
  const p = Math.max(0, Math.min(1, (t - s) / dur));
  if (p >= 1) return text;
  const G = '01<>/#%+=_ABCDEFXZ';
  const n = chars.length, resolved = p * (n + 2), tick = Math.floor(t * 16);
  let out = '';
  for (let i = 0; i < n; i++){
    const ch = chars[i];
    if (ch === ' ' || ch === '\u3000'){ out += ch; continue; }
    if (i < Math.floor(resolved)){ out += ch; continue; }
    if (i > resolved + 1.5){ out += '\u3000'; continue; }
    out += G[(i * 131 + seed * 977 + tick * 37) % G.length];
  }
  return out;
}
```

## 四、动画节奏模板

- 入场总时长 ≤ 0.5s；主元素回弹用 `back.out(1.7~1.9)`；砸落/盖章用 `power4.out`。
- 节点内二次强调（呼吸/脉动）只在 `d > 1.4~1.8s` 时加，短节点不加。
- 退出 `exitAt = max(s + 0.55, e − 0.32)`，退出时长 0.2–0.3s，避免压到下一节点。
- 所有节点之间间隙 ≥ 0.2s 时不重叠；若下一节点紧接着（如接管→印章），上一节点退出必须提前到 `e − 0.58`。
