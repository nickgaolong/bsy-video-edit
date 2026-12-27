# 素材检索与复核

优先从真实门店、报价流程、生产细节和交付现场选择。没有合适画面就保留人物。仅发送通用词给搜索服务，避免客户姓名、订单号、地址和私有文案。

- Commons 图片可执行 python scripts/stock.py search 工程目录 复印机，查看 stock/candidates.json 后用 python scripts/stock.py fetch 工程目录 素材ID。下载到待审区，保留 manifest.json 来源、作者、署名和许可。
- Pexels 使用 PEXELS_API_KEY，通过 python scripts/asset_fetch.py search --type photo --query "printing press" --orientation portrait 搜索，get --type photo --id 数字 --out 工程目录/assets/web/照片.jpg 下载。视频只做候选和抽帧识别，自动插入仅支持静态图片。
- 运行 python scripts/asset_scan.py --dir 工程目录/assets --out 工程目录/assets/index.json，图片看像素，视频采样三帧。本地模型为 MobileNetV2 1000 类通用物体识别。metadata_tags 仅为检索线索。没有模型时只给基础信息。无法据此确认客户身份、文字或权属。
- 核实插图用途和来源、检查敏感信息和不适合的商标。Commons 入选图片先复制到 assets，带上 manifest 中的署名信息。为已核准文件添加同名附加文件，如 门店.jpg.meta.json，保留原有来源字段，加上 review 为 approved、sha256 为本次扫描的值、license 为已核对的许可、credit 为准确署名、approved_tags 为画面实际主题列表。可选主题为返工、报价、打印、设计、交付、门店、装订、收款。重新扫描生效。只使用授权明确、用途符合的素材，记录 assets/CREDITS.md。来源未知保持 pending。
- init 读取工程 assets/index.json，仅从已核准且文件摘要相符的图片里选择。开场 2.4 秒不插图，默认每张 2.4 秒，总计不超过片长 12%。人工重排时改 preview/broll.json 并把使用的图放进 preview/assets。

## 3.1.0 追加

- 每张素材的数量与时长预算来自 `preview/style.json`（`broll.budget` 8%–12%、`broll.seconds` 2.2–2.8s）；planner 只自动选 `review=approved` 且文件 sha256 与索引一致的图片，**没有匹配素材宁可 0 张**。
- 实测参考：`vision.py classify` 对一张屏幕/显示器图给出 `television/monitor/desktop computer` 等标签并映射到 设计/办公；MobileNetV2 是 1000 类通用物体，对「门店招牌/电路板」之类细分类会偏弱——置信度低或无模型时仍按 04 正文的 `approved_tags` 人工核准流程走，不要用模型标签替代人工复核。
