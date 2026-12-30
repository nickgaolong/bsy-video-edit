# 12 · sfx-kit 采样音效库：什么时候用什么声、怎么落点、怎么让位（3.7.0）

> 来源：https://github.com/wyzowl/sfx-kit （Wyzowl，v1.0.0，**CC0 1.0 无版权**：320 个原创 WAV / 48 kHz / 24-bit / 共 64 MB；每个音带 `use_for` / `avoid_for` / `tags` / `sync.at` / `sync.meets` / `fits_seconds` / `level.lufs` / `under_voiceover_db` / `adapt.rate` / `tuning` / `pairs_with`）。
> 我们**只打包了 48 个**（`assets/sfxkit/sounds/<category>/<id>.wav` + `index.json` + `LICENSE`，6.0 MB，sha256 与上游逐个核对一致），覆盖本技能全部 kind 映射；完整 320 个见上游。归属见 `NOTICE-sfx-kit.md`。
> 3.6.0 以前音效是 `sfx_synth.py` 用 stdlib 现合成 17 种音色；3.7.0 起**默认改播 sfx-kit 真采样**（`--engine auto`），缺库或 `--engine synth` 时回落旧合成音（行为不变）。

## 一、从 GUIDE.md 学到的四条规矩（本技能全部照做）

| 规矩 | kit 的说法 | 我们怎么落实 |
|---|---|---|
| **落点** `start = 该响的瞬间 − sync.at` | 每个音有固定 sync 点：hits/pops/clicks `instant`（瞬时）、typing/writing/countup `action-start`（跟动作一起起）、whoosh/swish `move-peak`（动作最快那一下）、riser/reverse/zip-in `arrival`（铺垫到达点）、zip-out/faller `release`（放走那一刻） | `sfxkit.annotate()` 把 `t_play = t(或 t+offset) − sync.at` 写进事件；`sfx_synth` 按 `t_play` 放。riser 的到达点 = 接管 whoosh 那一下（`t + 0.5`）。`t_play<0` 时裁掉音头 `trim_s` |
| **强度档** soft / medium / hard | 同族里轻的适合安静/企业/口播主导视频，重的适合有劲的剪辑 | 每个风格包 `sfx.tier`：`tech_pulse=medium`、`warm_story=soft`、`sharp_contrast=hard`、`clean_minimal=soft`、`bold_poster=hard`、`cream_editorial=soft`。`sfxkit.KINDS[kind][tier]` 取音 |
| **让位** `under_voiceover_db`（−1 ~ −8 dB） | 声音主体压到人声上时往下让；bass 重的声音（cinematic/boom，`avoid_for` 以 "On top of speech" 开头）甚至建议别压人声 | `build_sfx_plan` 读 `edit/script-aligned.srt` 判事件是否压在人声上（`in_speech`）→ 写 `duck_db`；`sfx_synth` 乘 `10^(duck/20)`。**我们封顶 −4 dB**（口播几乎全程说话，砸字/盖章就在人声上，全量 −8 会听不见；原始 kit 值记在 `kit_duck_db`） |
| **贴合动作长度** `rate = span_seconds ÷ 动作时长`（在 `adapt.rate` 内） | 跟动作走的声音（typing/countup/writing）可按长度变速，pitch 跟着变 | `countup`：计数动作只有 0.90s，`data-countup-medium` span 1.214 → `rate=1.349`（kit 上限 1.2，超出一点；tick 类非调音，已记 rate）。`wobble`→`move-spring` 同理 |

其它照抄的细节：kit 是「一个响度标尺」（medium 类最响 150 ms ≈ −20.5 LUFS），tuned 音都在 C 大调五声音阶（tone-step 阶梯、tone-ding）彼此不打架；`cancel` 和 `parts` 本次未用到（我们的 kind 都是单段音）。

## 二、什么画面配什么声（kind 表，3.7.0 定稿）

「原」= 3.6.0 旧合成音色；「kit（soft/medium/hard）」= 现在按风格档位选的音；校准后**同 kind 同档位响度与旧音一致**（见第四节）。

| kind | 什么画面 / 哪个配方 | 原来的音 | kit soft / medium / hard | 选它的理由（kit `use_for`） |
|---|---|---|---|---|
| `tick` | 列表/接管条目/流程节点逐个出现（按 idx 升调） | 五声阶 pop 阶梯 | `tone-step-{1..5}`（三档同一族，按 idx 循环） | GUIDE「Items appear one by one → tone-step-1..5, rising in order」 |
| `soft_tick` | 暖调/极简/奶油的列表行、流程高亮、接管 footer | 软 pop 阶梯 | 同 `tone-step-{1..5}`（但校准电平比 tick 低 5.8 dB，听着更轻） | 同上；原 click-hover 太短（10ms）在 0.35s 窗口几乎没能量，已弃用（仍打包备用） |
| `pop` | 元素出现：hero 卡、chips、key-card 结论框、纸带行、toast | pop | `pop-small-in` / `pop-medium-in` / `pop-large-in` | 「Elements appearing, scaling and popping into view」 |
| `whoosh` | 卡片/章节头滑入、对比卡入场、暖调 warn 入场 | band-noise whoosh | `whoosh-medium-soft` / `-medium` / `-hard` | GUIDE「something slides or moves across：medium 0.28–0.81s」 |
| `whoosh_big` | 接管整屏切入 | 带 sub 的大 whoosh | `whoosh-slow-soft` / `-medium` / `-hard` | 「scene change / big transitions：slow whoosh 0.52–1.5s」 |
| `riser` | 接管前的铺垫（到达点 = 接管 whoosh） | 上扫噪声+滑音 | `riser-1s-soft` / `riser-1s-strong` / 同 | 「build into a cut，riser 的 sync 在结束处」 |
| `impact` | 数字出现/落定、暖调盖章第一下 | 低频 thump | `impact-medium-soft` / `impact-heavy-firm` / `impact-heavy-hard` | 「objects landing」 |
| `stomp` | 盖章/红章砸下（approval-stamp、stamp-slam） | 重 thump+slap+ring | `impact-heavy-soft` / `impact-heavy-firm` / `impact-deep-hard` | 同上更重 |
| `slam` | 大字 punch / 收尾金句砸入 | 重 slam | `boom-hit-soft` / `cinematic-drum-big` / `cinematic-slam-big` | 「big title or logo slams in → cinematic-drum-big，boom-hit」 |
| `vs` | 左右对比切开 | thump+金属 bell | `swish-soft` / `swish-medium` / `swish-hard` | 快切一下（swish） |
| `chime` | 盖章后的音、暖调收尾、纸带印章落音 | 三连 bell | `tone-ding-mid` / `tone-ding-high` / `tone-ding-low` | 调音 C 大调 bell（与阶梯同调） |
| `ding` | 数字落定提示、接管 footer、极简收尾 | 双 bell | `shimmer-short-soft` / `tone-ding-mid` / `tone-ding-high` | 「highlight/something special → shimmer-short-soft, tone-ding-mid」 |
| `success` | 收尾和弦（closing=true 的末个大字） | 四音上行 bell+air | `notification-success-warm` / `-chime` / `-clear` | 「Done, correct, success」；bold_poster 用覆盖换成 `celebration-popper` |
| `qpop` | 问句大字出现 | 双音 pop | `pop-medium-bubble` / `pop-large-in` / `pop-large-bubble` | 圆气泡 pop |
| `wobble` | 问句后面的摆动 | 颤音 | `move-spring`（不分档） | 「bouncing, springing」 |
| `marker` | 字幕手绘标注、doc-mark / key-card 的马克笔横扫 | 笔刷噪声 | `writing-highlighter`（不分档） | 「writing-highlighter to highlight」 |
| `shutter` | B-roll 图片进入 | 双帘快门 | `mechanical-shutter-light` / `-heavy` / `-heavy` | 相机快门 |
| `countup` **新** | counter-roll 从 0 数到目标（0.90s） | （新增）14 粒加速 tick | `data-countup-medium`，rate≈1.35 | GUIDE「A number counts up → data-countup，then data-number-land」 |
| `number-land` **新** | 数字落定 | （新增，= ding） | `data-number-land` | 同上 |

**风格覆盖 `sfx.kit_overrides`（让原有配方有"味道"）**

- `cream_editorial`：`whoosh → foley-paper-slide`（纸页滑入）、`pop → foley-card-touch`（纸卡轻放）—— 奶油纸感风里章节头/纸带/doc 的入场变成纸的摩擦与卡片落桌；`marker` 本来就是 writing-highlighter。
- `bold_poster`：`success → celebration-popper`（活动/招生/数字冲击的收尾礼花）。
- 其它风格不加覆盖，靠 `tier` 取同族不同强度。

**风格包 `number` 配置变化**：`tech_pulse / warm_story / sharp_contrast / bold_poster / cream_editorial` 由 `["impact","ding"]` 等改成 `["countup","number-land"]`（clean_minimal 保持 `["impact"]` 极简）。旧工程（`preview/style.json` 里存的是旧 pack）不受影响：tier 缺省 `medium`、number 仍是 impact/ding，照旧能跑。

## 三、架构（改哪儿、读哪儿）

```
build_sfx_plan.py   拍点→kind（不变：预算/遮挡/收尾和弦规则全保留）
        │  + 3.7.0：读 style.sfx.tier / kit_overrides；读 edit/script-aligned.srt 判 in_speech
        │          → sfxkit.annotate(ev) 写入 sid / sync_at / rate / t_play / trim_s / kit_gain / duck_db[/kit_duck_db] / in_speech
        ▼  preview/sfx.json  schema bishengyun-sfx-plan-v3（含 tier、kit{available,resolved,events}）
sfx_synth.py  --engine auto|kit|synth
        │  auto：assets/sfxkit 在 且 plan 一半以上事件有 sid → kit
        ▼  kit: build_bus_kit 读 24bit WAV → 线性重采样(48k→44.1k + rate) → 裁头 → 校准增益 × duck × pan → sfx_bus.wav
           synth: 旧 17 音色（countup/number-land 有新合成臂）
        ▼  final/audio/sfx_bus.wav + sfx_bus_report.json（engine、rows 带 sid/start/rate/duck_db、ok==events 才过）
make_audio.py   音效窗口校验改用 t_play（提前起的声音才查得到）；混音/响度/人声-配乐差值门禁不变
```

**响度校准（为什么换了采样旧混音依然平衡）**：`sfxkit.OLD_L150[kind]` 是旧合成音（BASE_GAIN 之后）实测的 loudest-150ms dBFS，`SID_L150[sid]` 是每个打包音实测值，`gain = 10^((OLD_L150[kind] + SLOPE[tier] − SID_L150[sid]) / 20)`，`SLOPE = soft −1.5 / medium 0 / hard +1.5`。这样同 kind 同档替换后「最响 150ms」与旧音一致，只保留 3 dB 的档位强弱差 + 音色差 + 风格 `gain_scale`（0.85–1.08）；不直接吃 kit 文件自带的 ±3.5 dB 强弱差（否则软风格的 slam 会掉到 −40 dB 听不见）。

## 四、实测（2026-12-30）

- **打包校验**：48 个 WAV 的 sha256 与上游 `sounds.json` 逐个一致；`index.json` 89 KB。
- **四套风格合成工程**（含 counter-roll / 接管 rows / 收尾大字 / 一处字幕 emphasis，12–16s）：tech 12/12、cream 10/10、bold 11/11、warm 10/10 事件全部达标（`diff_db ≥ -2`）。例：tech slam=`cinematic-drum-big` local −27.4 dB（旧同 kind −26.5）；cream whoosh=`foley-paper-slide`、pop=`foley-card-touch`；bold success=`celebration-popper`；countup `rate=1.349`；riser `t_play = t − 0.48`。
- **第 2 期工程副本**（warm_story，`studio audio --replace`）：`engine=kit`、36/36 ok、min_diff −0.1 dB、bus peak 0.14；混音 **−16.5 LUFS / TP −1.6 dBFS**、人声-配乐差值中位 17.5 / 最低 12.0（与 3.6.0 一致）；counter-roll 三处由 impact+ding 变成 `data-countup-medium`×3 + `data-number-land`×3；b-roll 快门=`mechanical-shutter-light`；收尾 slam=`boom-hit-soft`、chime=`tone-ding-mid`。
- `sfx_synth --engine synth` 回落路径仍过旧自检（同风格两跑 sha 一致、异风格不同）。

## 五、边界与不确定项（说清楚，不装）

- **没用人耳验收**。所有结论来自电平测量 + 结构校验；「好不好听」要戴耳机听第 2 期副本（`07_临时/sfxkit_probe/ep2_copy/final/audio/audio_mix.m4a`）。听感上最可能被挑的两处：① 列表/接管条目由「pop 阶梯」变成 C 大调马林巴阶梯（音高更"乐"）；② `tick` 在暖调里现在是马林巴单音（原来是低 pop）。
- **`under_voiceover_db` 封顶 −4 dB** 是我们的折中，不是 kit 原文；`kit_duck_db` 里保留原值。
- **countup `rate 1.35` 超出 kit 的 `adapt.rate` 上限 1.2**（计数 0.9s 与 kit 只给了 0.62/1.22/2.22 三档）。想完全合规得改模板计数时长（会动渲染，未做）。
- **只打包了 48/320**：没有 money（收款/数钱）、time（倒计时）、digital（扫描/故障）、celebration 完整套、logo-stings 等；策略是「用得到才打包」，`kind → id` 表没覆盖的语义不会自动可用。要加音：见下节。
- **kit 的「avoid_for 以 On top of speech 开头」**（cinematic/boom 等）我们只做了让位，没有禁止在口播上用——因为口播视频里大字/收尾本来就要压着说话砸。
- `warm_story` 的 emphasis 原配 kind 是 `tick`（现在是马林巴音），若想回笔触声可把 warm 的 `emphasis` 改成 `"marker"`（一行改动）。
- 旧工程重跑 `studio audio` 不会自动变新音色：`preview/style.json` 里存着旧 pack（无 tier/旧 number）。要新音色先 `style.py --project … --style <id>` 重写 pack，或新开工程。

## 六、要加音 / 改映射怎么做

1. 选 id（上游 `sounds.json` / `catalogue.md` 查 `use_for` 与 `sync`）；下载：
   `curl -L -o assets/sfxkit/sounds/<category>/<id>.wav https://raw.githubusercontent.com/wyzowl/sfx-kit/main/sounds/<category>/<id>.wav`
2. 在 `assets/sfxkit/index.json` 的 `sounds` 里补它的记录（从上游 `sounds.json` 拷该条，sha256 核对）。
3. 实测该文件的 loudest-150ms dBFS 写进 `sfxkit.SID_L150`（用 `math` 10ms 步进扫 0.15s 窗，代码见 `scripts/sfxkit.py` 注释），并在 `sfxkit.KINDS` 某 kind 的档位里引用它；若是全新 kind，再在 `build_sfx_plan` 里发出该 kind 并在 `OLD_L150` 给一个目标电平（参考同类：tick −30 / pop −28 / whoosh −31 / impact −22 / slam −22）。
4. `运行.bat check`（会跑 9 条 sfx-kit 用例）→ `studio audio` 看 `sfx_bus_report.json` 的 `engine/ok/rows`。
