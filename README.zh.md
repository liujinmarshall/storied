# Storied

[English](README.md) · **简体中文**

Storied 是一款 iPhone 和 iPad App，告诉你脚下这片地方发生过什么、谁在这里生活过。支持中英文，离线可用，目前覆盖 33 个城市。

第一次用？**[游玩指南](docs/GUIDE.zh.md)** 介绍 App 的用法，并告诉你每个城市可以从哪里逛起。

<p>
  <img src="docs/images/nearby-zh.jpg" width="240" alt="旧金山科伊特塔周围的“附近”列表">
  <img src="docs/images/detail-zh.jpg" width="240" alt="科伊特塔的故事详情页">
  <img src="docs/images/map.jpg" width="240" alt="北京北海和故宫一带的地图">
</p>

> Storied 原名“附近的历史”（Nearby History）。部分截图里还是旧名字，Xcode 工程也仍叫 `HistoryNearby`。

## 功能

- **附近**：列出你周围 300 米到 5 公里内的故事，按有趣程度和远近排序，并标出距离和方向。
- **地图**：浏览已覆盖城市的任何地方，再列出那一点周围的故事。
- **筛选**：按年代和类别缩小范围。
- **详情页**：简短摘要、关键年份和原文链接。
- **图片**：很多故事配有维基共享资源的图片，并标明作者和许可。每个城市最多 200 张可以离线看。
- **导航**：点一下就打开苹果地图，3 公里以内默认步行。在内地城市，如果装了高德地图或百度地图，也可以选用。
- **离线**：故事存在手机上的城市包里。只有地图底图、大图、原文和下载城市包需要联网。
- **隐私**：附近查询全在本机完成，没有账号，坐标从不上传。加载图片时对方能看到什么，见[隐私](#隐私和使用统计)。

## 城市

33 个城市，共 80,562 条故事。

| 地区 | 城市（故事数） |
|---|---|
| 美国 | 纽约 7,661、旧金山湾区 4,332、洛杉矶 4,315、华盛顿 3,821、波士顿 3,769、芝加哥 2,889、费城 2,254、西雅图 2,022、圣迭戈 947、新奥尔良 812 |
| 中国内地 | 北京 4,021、上海 1,800、广州 720、南京 680、杭州 589、泉州 394、西安 393、成都 383、苏州 378、厦门 256、洛阳 156 |
| 亚洲其他城市 | 东京 4,202、京都 4,190、香港 2,285、台北 1,049、首尔 726 |
| 欧洲和土耳其 | 伦敦 11,984、柏林 4,142、巴黎 3,553、维也纳 2,575、罗马 1,812、伊斯坦布尔 988、雅典 464 |

数字来自 [`packs/manifest.json`](packs/manifest.json)，截至 2026 年 12 月。

## 仓库结构

```
ios/        SwiftUI App（iOS 26，iPhone 和 iPad）
pipeline/   Python 批处理：把开放数据整理成城市包和图片文件
packs/      pipeline 的产出，git 里只有 manifest.json
docs/       游玩指南和图片
```

城市包（`*.sqlite`、`*.sqlite.deflate`）和图片文件（`*.photos`）不在 git 里，33 个城市全套约 228 MB。**新克隆的代码编译出来的 App 没有故事**，要先生成城市包，或拷贝现成的。

## 开始使用

### 1. 生成城市包

需要 Python 3.10 或更新版本。

```bash
cd pipeline
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# 维基要求 User-Agent 带联系方式
export WIKI_CONTACT="https://example.com/your-contact"
# 可选：OAuth 2 访问令牌，限流从每小时约 500 次升到 10,000 次
export WIKIMEDIA_TOKEN=...

# 免费：直接用维基百科导言，不生成 AI 摘要
python -m hn build xiamen --no-ai --bundle ../ios/HistoryNearby/BundledPacks
```

`--bundle` 会把城市包复制到 Xcode 读取的位置。厦门最小，适合先试。没有令牌时每 7.5 秒才发一次请求，湾区这样的大城市需要一到两小时。

想用 Claude 写摘要，先运行 `ant auth login` 或设置 `ANTHROPIC_API_KEY`。命令会打印费用估算，加上 `--yes` 才会提交付费的批处理：

```bash
python -m hn build xiamen --model claude-haiku-5-5 --bundle ../ios/HistoryNearby/BundledPacks
```

图片是单独的可选步骤，要先有城市包。离线图用 `sips` 生成，所以只能在 macOS 上运行：

```bash
python -m hn.photos fetch xiamen
python -m hn.photos build xiamen --bundle ../ios/HistoryNearby/BundledPacks
```

发布前请先看一遍离线图片，把不想要的加进 [`hn/photos.py`](pipeline/hn/photos.py) 的 `SKIP`。

其他命令，都在 `pipeline/` 下运行：

| 命令 | 作用 |
|---|---|
| `python -m hn compare xiamen --n 200` | 用同一批条目对比两个摘要模型 |
| `python -m hn coverage` | 每城随机取 50 个点，检查故事密度 |
| `python -m hn review xiamen` | 导出 100 条供人工抽检 |
| `python -m hn gcj beijing` | 找出内地城市包里的 GCJ-02 坐标，写进 `data/gcj02.csv` |
| `python -m hn repack xiamen` | 离线重写城市包，并套用 `translations/en.jsonl` |
| `python -m pytest tests` | 运行离线测试（先 `pip install pytest`） |

`build` 还支持 `--nrhp nrhp.csv`（美国国家史迹名录导出的 CSV）、`--wenbao wenbao.csv`（文物保护单位名录）和 `--osm`（OpenStreetMap 历史地点）。请求和摘要都缓存在 `pipeline/work/cache.sqlite`，以后再跑只抓取有变动的内容，也只为这部分付费。

现在的很多城市包，是用 `pipeline/work/new5/` 里的额外脚本做的。这个文件夹不在 git 里，所以只靠本仓库无法重建出一模一样的包。

### 2. 构建 App

1. 用 Xcode 26 或更新版本打开 `ios/HistoryNearby.xcodeproj`。
2. 在 **Signing & Capabilities** 里选你的 Team，把 Bundle Identifier 从 `com.historynearby.app` 改成你自己的。
3. 确认 `ios/HistoryNearby/BundledPacks/` 里至少有一个 `.sqlite` 城市包，然后运行。

上 TestFlight：**Product → Archive → Distribute App**。

### 3. 在线更新城市包（可选）

把 `manifest.json` 和 `*.sqlite.deflate` 放到任何 HTTPS 静态目录，再到 App 的“城市包”页填入地址。App 打开时会检查更新，下载后用 SHA-256 校验。目前没有公开的城市包服务器。也可以从“文件”导入城市包。

## 工作原理

- **排序**：有趣程度 × e^(−距离 ÷ 半径的一半)。范围大时，远处的名胜也能排上来；范围小时，近的优先。
- **查询**：本机 SQLite 数据库，使用 R*Tree 空间索引。
- **坐标**：统一按 WGS-84 存储。内地数据里发现的 GCJ-02 坐标会先转换。导航时，给高德和百度的坐标会转回 GCJ-02；苹果地图使用这套坐标时也会转。这部分还没有在内地实地测试过。
- **图片**：每个城市有一个 `.photos` 文件，和城市包分开。App 先显示离线图，再从维基媒体加载 960 像素的大图。

## 隐私和使用统计

只在使用 App 期间请求定位，关掉精确位置也能用。

打开有图片的故事时，App 会从维基媒体下载大图，对方能看到你的 IP 地址和所看的图片。坐标不会发送。

App 可以通过 [TelemetryDeck](https://telemetrydeck.com) 发送匿名使用统计。在 [`Analytics.swift`](ios/HistoryNearby/App/Analytics.swift) 填入 App ID 之前，不会发送任何东西；用户也可以在“城市包”页关掉。

| 事件 | 什么时候 | 参数 |
|---|---|---|
| `App.opened` | 每次回到前台 | `city`、`locationAuth`、`browsing` |
| `Story.viewed` | 打开详情页 | `storyCity`、`userCity`、`distanceBucket` |
| `Map.browsedPoint` | 点“看这里的故事列表” | `city` |
| `Pack.downloaded`、`Pack.updated` | 下载或更新城市包成功 | `city` |

从不发送坐标和故事 ID。SDK 自己还会发送会话开始、设备型号、系统版本、语言、时区和哈希过的匿名设备 ID。Debug 版发出的是测试信号，只在 dashboard 的 Test Mode 里看得到。

如果要分发 App，需在 App Store Connect 声明设备 ID、产品交互和粗略位置，用途只选“分析”，不关联身份，也不用于跟踪。以后改动收集的数据时，也要同步修改 [`PrivacyInfo.xcprivacy`](ios/HistoryNearby/PrivacyInfo.xcprivacy)。

## 数据来源和授权

| 来源 | 授权或发布方 |
|---|---|
| 维基百科 | CC BY-SA 4.0；摘要为改写作品，同样按此授权 |
| Wikidata | CC0 |
| 维基共享资源的图片 | 各图不同，作者和许可见每张图下方 |
| 美国国家史迹名录 | 美国国家公园管理局 |
| 文物保护单位名录 | 各级政府公布 |
| OpenStreetMap | © OpenStreetMap 贡献者，ODbL |

很多摘要和翻译由 AI 生成，App 里都有标注。内容可能有误，引用前请核对原文。

本仓库的代码目前还没有选定许可证。
