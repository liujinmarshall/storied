# Storied

**English** · [简体中文](README.zh.md)

Storied is an iPhone and iPad app that tells you what happened where you are standing, and who lived there before you. It works offline, in English and Chinese, across eight cities.

New here? The **[Explorer's Guide](docs/GUIDE.md)** shows how to use the app and suggests a first walk in each city.

<p>
  <img src="docs/images/nearby-en.jpg" width="240" alt="The Nearby list around Coit Tower in San Francisco">
  <img src="docs/images/detail-en.jpg" width="240" alt="The story page for Coit Tower">
  <img src="docs/images/map.jpg" width="240" alt="The map around Beihai and the Forbidden City in Beijing, with the app in Chinese">
</p>

> Storied is the project's new name. The app itself still shows its earlier name, "Nearby History" (附近的历史), and the code uses `HistoryNearby`.

## What it does

- **Nearby:** stories within 300 m to 5 km of you, ranked by how interesting they are and how close, each with a distance and direction.
- **Map:** browse any part of a covered city, then list the stories around that point.
- **Filters:** narrow by period and by category.
- **Story pages:** a short summary, key dates, a link to the source, and walking directions through Apple Maps.
- **Offline:** stories live in city packs on the device. Only map tiles, source articles and pack downloads need a connection.
- **Private:** nearby searches run on the device. There are no accounts, and coordinates are never uploaded.

## Cities

| City | Stories | | City | Stories |
|---|---:|---|---|---:|
| Los Angeles | 4,391 | | Seattle | 2,059 |
| SF Bay Area | 4,386 | | Shanghai | 1,930 |
| Tokyo | 4,209 | | Nanjing | 722 |
| Beijing | 4,134 | | Xiamen | 259 |

Counts are from [`packs/manifest.json`](packs/manifest.json), December 2026.

## Repository

```
ios/        SwiftUI app (iOS 26, iPhone and iPad)
pipeline/   Python batch jobs that turn open data into one SQLite pack per city
packs/      Pipeline output; only manifest.json is in git
docs/       Explorer's Guide and images
```

City packs (`*.sqlite`, `*.sqlite.deflate`) are not in git. **A fresh clone builds an app with no stories** until you generate a pack or copy in existing ones.

## Getting started

### 1. Generate a city pack

You need Python 3.10 or newer.

```bash
cd pipeline
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# Wikimedia asks for contact details in the User-Agent
export WIKI_CONTACT="https://example.com/your-contact"
# Optional OAuth 2 token: raises the limit from about 500 to 10,000 requests an hour
export WIKIMEDIA_TOKEN=...

# Free: uses Wikipedia introductions as they are, with no AI summaries
python -m hn build xiamen --no-ai --bundle ../ios/HistoryNearby/BundledPacks
```

`--bundle` copies the pack to where Xcode picks it up. Xiamen is the smallest city and a good first try. Without a token, requests go out every 7.5 seconds, so a large city such as the Bay Area takes one to two hours.

To write summaries with Claude, sign in with `ant auth login` or set `ANTHROPIC_API_KEY`. The command prints a cost estimate, and submits the paid batch only if you add `--yes`:

```bash
python -m hn build xiamen --model claude-haiku-5-5 --bundle ../ios/HistoryNearby/BundledPacks
```

Other commands, run from `pipeline/`:

| Command | What it does |
|---|---|
| `python -m hn compare xiamen --n 200` | Compares two summary models on the same entries |
| `python -m hn coverage` | Checks story density at 50 random points per city |
| `python -m hn review xiamen` | Exports 100 entries for manual checking |
| `python -m hn gcj beijing` | Finds GCJ-02 coordinates in mainland China packs and records them in `data/gcj02.csv` |
| `python -m hn repack xiamen` | Rewrites a pack offline and applies `translations/en.jsonl` |
| `python -m pytest tests` | Runs the offline tests (first run `pip install pytest`) |

`build` also accepts `--nrhp nrhp.csv` (a CSV export of the U.S. National Register), `--wenbao wenbao.csv` (Chinese heritage lists) and `--osm` (OpenStreetMap historic sites). Requests and summaries are cached in `pipeline/work/cache.sqlite`, so later runs fetch and pay only for what changed.

The current Seattle, Los Angeles, Nanjing, Beijing and Tokyo packs were made with extra scripts in `pipeline/work/new5/`. That folder is not in git, so those exact packs cannot be rebuilt from this repository alone.

### 2. Build the app

1. Open `ios/HistoryNearby.xcodeproj` in Xcode 26 or newer.
2. Under **Signing & Capabilities**, choose your team and change the bundle identifier from `com.historynearby.app` to your own.
3. Check that at least one `.sqlite` pack is in `ios/HistoryNearby/BundledPacks/`, then run.

For TestFlight, use **Product → Archive → Distribute App**.

### 3. Host pack updates (optional)

Put `manifest.json` and the `*.sqlite.deflate` files in any static folder served over HTTPS, then enter its address on the app's **City packs** tab. The app checks for updates when it opens and verifies each download with SHA-256. There is no public pack server. You can also import a pack from Files.

## How it works

- **Ranking:** score × e^(−distance ÷ half the radius). A wide search still surfaces famous places further away, and a narrow one favors what is closest.
- **Search:** a local SQLite database with an R*Tree spatial index.
- **Coordinates:** stored as WGS-84. GCJ-02 positions found in the source data for mainland China are converted.

## Privacy and usage statistics

Location is requested only while the app is in use, and approximate location works too.

The app can send anonymous usage statistics through [TelemetryDeck](https://telemetrydeck.com). Nothing is sent until you put an app ID in [`Analytics.swift`](ios/HistoryNearby/App/Analytics.swift), and people can turn it off on the City packs tab.

| Event | When | Parameters |
|---|---|---|
| `App.opened` | Each return to the foreground | `city`, `locationAuth`, `browsing` |
| `Story.viewed` | A story page opens | `storyCity`, `userCity`, `distanceBucket` |
| `Map.browsedPoint` | "List stories here" is tapped | `city` |
| `Pack.downloaded`, `Pack.updated` | A pack download or update succeeds | `city` |

Coordinates and story IDs are never sent. The SDK adds session starts, device model, system version, language, time zone and a hashed anonymous device ID. Debug builds send test signals, which appear only in the dashboard's Test Mode.

If you distribute the app, declare Device ID, Product Interaction and Coarse Location in App Store Connect, for analytics only, not linked to identity and not used for tracking. If you change what the app collects, update [`PrivacyInfo.xcprivacy`](ios/HistoryNearby/PrivacyInfo.xcprivacy) as well.

## Sources and licenses

| Source | License or publisher |
|---|---|
| Wikipedia | CC BY-SA 4.0; summaries are adaptations under the same license |
| Wikidata | CC0 |
| National Register of Historic Places | U.S. National Park Service |
| Chinese heritage lists | Published by government bodies |
| OpenStreetMap | © OpenStreetMap contributors, ODbL |

Many summaries and translations were written by AI and are labeled that way in the app. They can be wrong, so check the linked source before relying on one.

This repository has no license for its code yet.
