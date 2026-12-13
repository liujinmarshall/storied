# 附近的历史

打开就告诉你脚下这片地方发生过什么、谁在这里生活过。城市：旧金山湾区、厦门、上海、西雅图、洛杉矶、南京、北京、东京；只给自己用的 TestFlight 版本。
需求见 Claude Docs《附近的历史 App 需求文档》。

```
pipeline/   Python 批处理：Wikidata + 维基百科（中英）+ NRHP + 文保名录 → 每城一个 SQLite 城市包
ios/        SwiftUI App（iOS 26）：附近列表、地图（聚合）、年代/类别筛选、详情页、离线城市包
packs/      pipeline 的产出（manifest.json、*.sqlite、*.sqlite.deflate）
```

## 1. 生成城市包

需要 Python 3.10+。在 `pipeline/` 下：

```bash
pip install -r requirements.txt
export WIKI_CONTACT="https://example.com/your-contact"   # 维基要求 User-Agent 带联系方式
export WIKIMEDIA_TOKEN=...   # 可选：OAuth 2 访问令牌，限流从每小时 500 次升到 10,000 次

# 先不用 AI，直接用维基导言，验证数据密度和覆盖率（免费）
python -m hn build xiamen --no-ai --bundle ../ios/HistoryNearby/BundledPacks
python -m hn build shanghai bayarea --no-ai --bundle ../ios/HistoryNearby/BundledPacks

# 摘要模型对比：同 200 条跑 Opus 5.5 和 Haiku 5.5，导出 work/compare_xiamen.csv
ant auth login   # 或 export ANTHROPIC_API_KEY=...
python -m hn compare xiamen --n 200 --yes

# 选定模型后正式生成（会先打印费用估算，加 --yes 才提交批处理）
python -m hn build bayarea xiamen shanghai --model claude-haiku-5-5 --yes --bundle ../ios/HistoryNearby/BundledPacks

# 西雅图、洛杉矶、南京、北京、东京用这个重建（产出在 work/new5/packs）
work/new5/build.sh tokyo

python -m hn gcj beijing           # 找出内地城市里的 GCJ-02 坐标，写进 data/gcj02.csv；build 和 repack 会自动转换

python -m hn coverage            # 每城 50 个随机点，1 公里内 ≥10 条的比例（目标 ≥90%）
python -m hn review xiamen       # 导出 100 条人工抽检/打分表
```

可选来源：`--nrhp nrhp.csv`（NPS 下载后导出 CSV）、`--wenbao wenbao.csv`（列：名称、时代、地址、城市，可带 lat/lon；没坐标的用 OpenStreetMap Nominatim 编码，不用高德/百度）。

- 所有请求和摘要都缓存在 `pipeline/work/cache.sqlite`；每月重跑只抓新的、只给新增或改动的条目付费。
- 匿名访问维基很慢（每 7.5 秒一次）：湾区约需 1–2 小时，带 `WIKIMEDIA_TOKEN` 快 20 倍。
- `python -m pytest tests` 跑离线测试。

## 2. 构建 App

1. 用 Xcode 26 或更新版本打开 `ios/HistoryNearby.xcodeproj`。
2. 选中 target → Signing & Capabilities，选你的 Team，把 Bundle Identifier 改成你自己的（现在是 `com.historynearby.app`）。
3. `--bundle` 生成的 `*.sqlite` 放在 `ios/HistoryNearby/BundledPacks/`，构建时自动打进 App，装上就能离线用。
4. 上 TestFlight：Product → Archive → Distribute App → TestFlight & App Store（只内部测试，不上架）。

## 3. 在线更新（可选）

把 `packs/manifest.json` 和 `*.sqlite.deflate` 放到任何 HTTPS 静态目录（对象存储、TrueNAS 上的网页服务等），在 App 的“城市包”页填这个目录地址。App 打开时检查更新，下载后校验 SHA-256；也可以用隔空投送把 `.sqlite` 发到手机，在“城市包”里导入。

## 4. 使用统计（TelemetryDeck）

在 [dashboard.telemetrydeck.com](https://dashboard.telemetrydeck.com) 建一个 App，把 App ID 填到 `ios/HistoryNearby/App/Analytics.swift` 的 `appID`。没填之前不初始化、不发送任何东西。用户可以在“城市包”页关掉“匿名使用统计”。

| 事件 | 什么时候 | 参数 |
|---|---|---|
| `App.opened` | 每次回到前台一次（等到定位，最多 8 秒） | `city`、`locationAuth`（precise / approximate / denied / notDetermined）、`browsing` |
| `Story.viewed` | 打开详情页 | `storyCity`、`userCity`、`distanceBucket`（<300m、300m-1km、1-5km、>5km、无定位） |
| `Map.browsedPoint` | 在地图上点“看这里的故事列表” | `city` |
| `Pack.downloaded` / `Pack.updated` | 在线下载或更新城市包成功 | `city` |

- 城市是城市包的 id（`xiamen`、`bayarea`……），由手机上已安装城市包的范围判断，不联网反查。不在任何城市包里是“未覆盖”，没有定位是“未知”。
- 不发送坐标，也不发送故事 id（故事 id 加距离能推出用户在哪个点附近）。SDK 自己还会发会话开始、设备型号、系统版本、语言、时区和一个哈希过的匿名设备 id。
- iPad 上右栏会自动显示列表第一条，所以也会记一次 `Story.viewed`。
- Debug 版发出的是测试信号：在 dashboard 打开 Test Mode 才看得到。TestFlight 和 App Store 版是正式信号。

App Store Connect 的“App 隐私”要声明三项，用途都只选“分析”，都不关联身份、不用于跟踪：

- 设备 ID、产品交互：按 [TelemetryDeck 的说明](https://docs.telemetrydeck.com/articles/apple-app-privacy/)。
- 粗略位置：因为我们发送城市名（TelemetryDeck 的说明没有提到位置）。

App 自己的隐私清单是 `ios/HistoryNearby/PrivacyInfo.xcprivacy`，声明了上面三项，以及用到 UserDefaults（理由 CA92.1，只存 App 自己的设置）。SDK 另带一份，只有设备 ID 和产品交互。以后 App 多收集一种数据，或用到文件时间、磁盘空间、开机时间这类需要说明理由的 API，要同时改这个文件和 App Store Connect 的声明。

## 设计要点

- 坐标不离开手机：附近查询全在本机 SQLite（R*Tree 空间索引）里做，没有账号。匿名统计只发城市名（见“使用统计”），可以关闭。只申请“使用 App 期间”定位；关掉精确位置也能用。
- 排序 = 有趣程度 × exp(−距离 / (半径/2))。半径 300 米到 5 公里。
- 坐标全部按 WGS-84 存。MapKit 在中国大陆是否需要转 GCJ-02，按需求文档在厦门实测后再定。
- 维基内容 CC BY-SA 4.0：详情页标注来源、授权、原文链接；AI 改写的摘要同样按 CC BY-SA 4.0，并标“AI 摘要”。
- 第一版不做：走近提醒、兴趣偏好、收藏、报告错误（P1）；HMDB 正文。
