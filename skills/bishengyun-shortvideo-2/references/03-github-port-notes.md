# 运行资源与原版移植记录

网页运行时来自本机既有工程的 GSAP 3.12.7，保留文件头及许可说明。识图模型与标签来自 ONNX Model Zoo，文件地址和校验值见 scripts/vision.py。以下为旧版作者的来源记录，保留用于追溯，不作为本版执行步骤或新增许可结论。

# GitHub 动效参考与移植台账（2026-12-24 检索）

只列可商用许可（MIT）且在 HTML + GSAP 路线上可直接借思路的仓库；**不执行 clone / npm install**，一律"读源码 → 用本项目的零滤镜确定性写法重写"。

## 一、已核实并移植的仓库

### 1. `2boysfromtown/hyperframes-motion`（MIT）
- 地址：https://github.com/2boysfromtown/hyperframes-motion
- 定位：After Effects 风格的纯 HTML + GSAP 动效包（3D 相机、10 个动态文字 helper、4 个 1080×1920 模板；自带 `window.__timelines` 兼容 HyperFrames）。
- 关键源码（已下载到 `WorkBuddy/2026-12-24-14-15-12/_research/hyperframes-motion/` 供比对）：
  - `skills/hyperframes-motion/js/text-animations.js`：`splitTextChars` / `splitTextWords` / `typewriter` / `scrambleText` / `maskReveal` / `waveText` / `textOnPath` / `countUp` / `gradientText` / `staggerReveal`
  - `skills/hyperframes-motion/css/motion-effects.css`：`.camera-dolly-in` `.camera-pan-left` `.lens-flare` `.light-leak` `.glow-text` `.chromatic` `.noise-overlay` `.vignette` `.particles` `.glitch` `.shimmer` `.pulse` `.elastic-pop` 等
- **本项目移植了**：
  | 来源思路 | 移植落点 | 改写原因 |
  |---|---|---|
  | `splitTextChars` 逐字拆分 + 错峰 | `splitChars()` + hero 标题 `.k-char` stagger（yPercent 80 + rotateX −50） | 原文用 `opacity`，这里改 `autoAlpha` 避免残影；字数多时控制 stagger 0.04–0.055 |
  | `scrambleText` 乱码解码 | `scrambleTextAt()` + `updateCaption(t)` 调用（focus 标题） | 原 helper 用 GSAP `onUpdate` 回调，在 paused timeline `seek()` 下不会触发 → 改成纯时间函数，保证逐帧可复现（本项目曾因此踩过数字滚动恒为 0 的坑） |
  | `.shimmer` 扫光 | 圆章/标题色散 + 卡片扫光条 | 不用 CSS animation（不可 seek），改为 timeline 关键帧 |
  | `.chromatic` 色散 | 标题 `text-shadow: −2px 0 青 / +2px 0 橙` | 原版用多重 `filter`/伪元素叠加，这里用零滤镜 text-shadow，兼顾 19fps 渲染预算 |
  | `.lens-flare` / `.light-leak` | 接管板 `tk-gA/tkB` 径向渐变辉光 + `tk-scan` 扫描线 | 去掉 `filter: blur()`；纯 radial-gradient 渐变 |
  | `.elastic-pop` / `.pulse` | 卡片/印章/VS 章的 `back.out`、`power4.out` 回弹与停留呼吸 | 按中文口播节奏压缩到 0.3–0.5s |
- **未移植（按需再取）**：3D 相机 dolly/orbit（口播固定机位无意义；屏幕演示段已有推近层）、`textOnPath`、`waveText`（适合大标题片头，不适合 720 宽口播小卡）。

### 2. `iart-ai/kinetic-typography-skills`（MIT）
- 地址：https://github.com/iart-ai/kinetic-typography-skills
- 可借：字符/词/行级 stagger、split-text reveal、可变字重过渡、歌词/标题卡模式。
- 本项目只吸收"字级 stagger + mask 上移"思路（hero / 接管标题 / 印章文案），未引入 Framer Motion / Remotion 分支。

### 3. `i-amraj/gsap-reveals`（MIT）
- 地址：https://github.com/i-amraj/gsap-reveals
- 28 个展示模块，其中与本项目相关的有：`10_kinetic_typography_split`（3D 遮罩逐字）、`12_text_scramble_matrix`（矩阵解码）、`07_flip_grid_transition`（卡片翻转入场）、`17_svg_path_drawing_scroll`（路径描边）。
- 本项目吸收：接管卡片"占位→揭示"的 flip/pop 节奏、解码字符集；SVG 路径描边留给以后"流程图连线"升级。

## 二、其它检索到但未采用的
- `phantomtonyt/motion-design-skills`（MIT）：HyperFrames 上的 kinetic typography 技能，主打 1080×1920 大字 slam；对 720 宽口播卡字号不友好，仅记录为片头/金句卡备选。
- `aaronbronow/stock-media`：零依赖多源素材 CLI（Openverse/Wikimedia/Freesound/Pexels…），思路用于本技能 `asset_fetch.py` 的"多源 + 许可白名单 + CREDITS 台账"。

## 三、移植检查清单
1. 许可：只碰 MIT / Apache-2.0 / CC0；记录仓库、文件、日期（本文件即台账）。
2. 无网络依赖：GSAP 用项目内 `preview/runtime/gsap.min.js`，不引 CDN。
3. 可 seek：任何文字/数字变化都写成 `f(t)`，不依赖 `onUpdate`、`setTimeout`、CSS animation。
4. 性能：禁止 `filter: blur` / `backdrop-filter`；动画只碰 `transform` / `opacity` / 颜色 / `clip-path`；复用 DOM 池。
5. 抽帧验证：移植后至少抽 3 帧（入场中、停留、退出）确认文字不截断、不压人脸、不压字幕。

## 四、V8 追加移植（2026-12-24 深夜）

| 仓库 | 许可 / 星标 | 取用的文件 | 移植落点 | 改写 |
|---|---|---|---|---|
| `rough-stuff/rough-notation` | MIT / 9.8k★ | `src/render.ts`（sketch 手绘路径：直线二次贝塞尔 + 椭圆两圈） | `build_official_preview.py` 的 `sketchLine(x1,y1,x2,y2,seed,amp)` / `sketchEllipse(cx,cy,rx,ry,seed,over)` → `#emphSvg` 的 underline / circle / box / highlight | 原版用 2 个 `path` + 随机 roughness + 描线动画；这里固定 seed（坐标哈希）→ 纯确定性路径，`pathLength=1` + `strokeDasharray '1 1'` + dashoffset 1→0，由 `updateEmph(t)` 按进度算（可 seek、可帧注入复现） |
| `animate-css/animate.css` | MIT | `source/attention_seekers/{tada,rubberBand,jello,heartBeat,bounce}.css`、`bouncing_entrances/zoomIn.css`（注意目录是下划线命名） | `RB_KEYS`（rubberBand 0/30/40/50/60/70/80/90/100%）、`JELLO_KEYS`（skewX 0/−12.5/6.25/−3.125/1.56）、`TADA_KEYS`（预留未用）→ `keyLerp(keys,p)` | CSS keyframes 不能 seek → 改成帧表按窗口内进度 `u` 插值；大字用 rubberBand、问号用 jello，`easeOutBack` 负责入场弹性 |
| `iart-ai/motion-skills` | MIT / 3.6k★ | 只读 `js-animation` 等文档 | 仅参考节奏与参数，不引代码（它是 canvas 绘制管线） | — |

- 取文件位置：`D:/BSY-Video/05_运行时/_work/research/{animate.css,motion-skills}`、`C:/Users/Administrator/AppData/Local/Temp/rn/{rough-notation.ts,render.ts,LICENSE}`（源码只作核对，不随工程包分发；许可写入 `assets/CREDITS.md`）。
- 许可核验：三者根目录均有 MIT LICENSE 文件，已读原文确认；`animate.css` 主目录是 `source/` 不是 `source/attention-seekers/`（后者 404）。

## 五、V8.3 追加参考（2026-12-25，接管板新样式）

只查思路、**未 clone / 未装包**；全部用本项目的零滤镜、纯 `t` 关键帧写法重写。`raw.githubusercontent.com/codrops/3DStackMotion/main/js/main.js` 抓取 404（仅凭搜索摘要记台账）。

| 仓库 | 许可 | 可借的点 | 本项目落点 |
|---|---|---|---|
| `codrops/3DStackMotion` | MIT（Codrops 惯例） | 卡片 3D 叠堆：后牌错位缩小旋转露出顶边，翻牌时前翻到最上层 | takeover `layout:"deck"`（`.dk-stage` perspective 1200 + `.dk-card` rotateY 74→0 back.out + 后牌 y−16/张） |
| `nexu-io/motion-anything` | Apache-2.0 | `typewriter-multi` 逐行打字 + `shiny-text` 扫光 | `layout:"terminal"`（逐行 ▸ + 逐字 stagger 0.045 + `.term-hi` 高亮扫过 + `.dk-sheen`/`.ps-sheen` 扫光） |
| `codrops/Theodore` | MIT（Codrops 惯例） | 大字海报式排版、行级错位入场 | `layout:"poster"`（`.ps-line` 左右交替滑入 540/字数 自适应字号） |
| `codrops/OnScrollTypographyAnimations` | MIT（Codrops 惯例） | 描边字 → 实心字的进度替换 | poster `.ps-outline`（`-webkit-text-stroke`）叠 `.ps-fill`，`clipPath inset(0 100%→0)` 擦除式揭示 |
| `codrops/LineTypeEffect` | MIT（Codrops 惯例） | 线框/细线字型质感 | poster 下划线 `.ps-underline` 琥珀渐变 `scaleX`；deck 卡片顶/底等宽编号行 |
| `metathesage` gist（29 种 kinetic type） | 仅参考未取码 | reduced / rotate / stack 等字效分类 | 选型对照（deck=stack, orbit=rotate 轨道, poster=reduced 大字） |

移植规则同 §三：不引依赖、不要 `onUpdate`/CSS animation、不用 `filter: blur`/`backdrop-filter`；色散用 `text-shadow`，扫光用位移渐变层 + `autoAlpha`；改完必抽入场中/停留/退出三帧 + 用 DOM 包围盒核 `scrollWidth<=clientWidth`（orbit 切字就是这么抓到的）。
