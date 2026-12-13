"""Step 5: merge sources, write the city pack (SQLite + R*Tree), compress it
and update manifest.json.

Pack format (read by the iOS app, see ios/HistoryNearby/Data/PackDatabase.swift):
  meta(key, value)                         city, name_zh, version, built_at, count, schema
  stories(id, key, title_zh, title_en, summary_zh, summary_en, why_zh,
          year, year_label, era, categories, score, lat, lon, coord_kind,
          source, url, url_alt, license, attribution, ai,
          why_en, en_ai)                   en_ai=1: some English here is an AI translation of the Chinese
  stories_rtree(id, min_lat, max_lat, min_lon, max_lon)
Coordinates are WGS-84. categories is a comma-separated list.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import sqlite3
import zlib
from datetime import datetime, timezone
from pathlib import Path

from .model import era_for_year

SCHEMA_VERSION = 1

DDL = """
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE stories (
  id INTEGER PRIMARY KEY,
  key TEXT UNIQUE NOT NULL,
  title_zh TEXT NOT NULL, title_en TEXT,
  summary_zh TEXT NOT NULL, summary_en TEXT, why_zh TEXT,
  year INTEGER, year_label TEXT, era TEXT, categories TEXT NOT NULL,
  score REAL NOT NULL, lat REAL NOT NULL, lon REAL NOT NULL, coord_kind TEXT,
  source TEXT NOT NULL, url TEXT, url_alt TEXT, license TEXT, attribution TEXT, ai INTEGER NOT NULL,
  why_en TEXT, en_ai INTEGER NOT NULL DEFAULT 0
);
CREATE VIRTUAL TABLE stories_rtree USING rtree(id, min_lat, max_lat, min_lon, max_lon);
"""


def haversine(lat1, lon1, lat2, lon2) -> float:
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def row_from_wiki(item: dict, s: dict) -> dict:
    has_zh = bool(item.get("url_zh"))
    year = s.get("year") if s.get("year") is not None else item.get("year")
    return {
        "key": item["key"],
        "title_zh": s["title_zh"] or item.get("label_zh") or item.get("label_en") or item["key"],
        "title_en": s.get("title_en") or item.get("label_en") or "",
        "summary_zh": s["summary_zh"], "summary_en": s.get("summary_en") or "", "why_zh": s.get("why_zh") or "",
        "year": year, "year_label": s.get("year_label") or "",
        "era": s.get("era") or era_for_year(year),
        "categories": ",".join(s.get("categories") or ["architecture"]),
        "score": float(s["score"]), "lat": item["lat"], "lon": item["lon"],
        "coord_kind": s.get("coord_kind") or "building",
        "source": "wikipedia",
        "url": item.get("url_zh") if has_zh else item.get("url_en") or item.get("url_ja"),
        "url_alt": item.get("url_en") if has_zh else None,
        "license": "CC BY-SA 4.0",
        "attribution": ("摘要据维基百科条目改写，" if s.get("model") else "摘自维基百科条目，")
        + "按 CC BY-SA 4.0 授权；结构化数据来自 Wikidata（CC0）",
        "ai": is_ai(s),
    }


def is_ai(s: dict) -> int:
    """1 only for a summary a model actually wrote: plain leads have no model,
    and rows filled from a template over OSM tags are labelled "template …"."""
    m = s.get("model") or ""
    return 1 if m and not m.startswith("template") else 0


def row_from_nrhp(n: dict) -> dict:
    y = n.get("listed_year")
    return {
        "key": f"nrhp:{n['ref'] or n['name']}",
        "title_zh": n["name"], "title_en": n["name"],
        "summary_zh": f"列入美国国家史迹名录（NRHP）的史迹" + (f"，{y} 年登录" if y else "") + "。",
        "summary_en": "Listed on the National Register of Historic Places" + (f" in {y}." if y else "."),
        "why_zh": "", "year": None, "year_label": f"{y} 年列入名录" if y else "", "era": None,
        "categories": "architecture", "score": 3.0, "lat": n["lat"], "lon": n["lon"], "coord_kind": "building",
        "source": "nrhp",
        "url": f"https://npgallery.nps.gov/AssetDetail/NRIS/{n['ref']}" if n.get("ref") else None,
        "url_alt": None, "license": "美国联邦政府数据（一般属公有领域，待确认）",
        "attribution": "National Register of Historic Places, U.S. National Park Service", "ai": 0,
    }


LEVEL_SCORE = {"全国重点文物保护单位": 5.0, "省级文物保护单位": 4.0, "市级文物保护单位": 3.0,
               "上海市优秀历史建筑": 3.0, "北京优秀近现代建筑": 3.0, "区级文物保护单位": 2.0,
               "登记不可移动文物": 2.0}


LEVEL_EN = {"全国重点文物保护单位": "Major historical and cultural site protected at the national level",
            "省级文物保护单位": "Provincial-level protected heritage site",
            "市级文物保护单位": "Municipal-level protected heritage site",
            "区级文物保护单位": "District-level protected heritage site",
            "上海市优秀历史建筑": "Listed heritage building of Shanghai",
            "北京优秀近现代建筑": "Listed modern heritage building of Beijing",
            "登记不可移动文物": "Registered heritage site"}
DYNASTY_EN = (("明末清初", "late Ming to early Qing"), ("南宋", "Southern Song dynasty"), ("北宋", "Northern Song dynasty"),
              ("唐", "Tang dynasty"), ("宋", "Song dynasty"), ("元", "Yuan dynasty"), ("明", "Ming dynasty"),
              ("清", "Qing dynasty"), ("民国", "Republican era"), ("解放战争", "Chinese Civil War period"))


def era_text_en(text: str | None) -> str:
    """The list's 时代 column in English: its years as written, else the
    dynasty. Empty when neither is there; the app then says nothing."""
    t = text or ""
    if m := re.search(r"(\d{2})世纪(\d0)年代(初?)", t):
        return ("early " if m[3] else "") + f"{int(m[1]) - 1}{m[2]}s"
    if m := re.search(r"(?<!\d)(\d{3,4})年?[~～–-](\d{3,4})(?!\d)", t):
        return f"{m[1]}–{m[2]}"
    if m := re.search(r"(?<!\d)(\d{3}0)年代", t):
        return f"{m[1]}s"
    if m := re.search(r"(?<!\d)(\d{4})(?!\d)", t):
        return ("before " if t[m.end():].startswith(("年前", "年以前")) else "") + m[1]
    return next((en for zh, en in DYNASTY_EN if t.startswith(zh)), "")


def wenbao_item(w: dict) -> dict:
    """A heritage-list site as a pipeline item, so it can get a summary like
    any other story (model_input sends only the list row)."""
    return {
        "key": f"wenbao:{w['name']}" + (f"@{w['address']}" if w.get("address") else ""), "qid": None,
        "source": "wenbao", "lat": w["lat"], "lon": w["lon"],
        "label_zh": w["name"], "label_en": None, "zh_title": None, "en_title": None,
        "extract_zh": "", "extract_en": "", "year": None, "types": [], "heritage": [], "nrhp": None,
        "heritage_list": {k: v for k, v in (("名称", w["name"]), ("级别", w.get("level")), ("时代", w.get("era_text")),
                                            ("地址", w.get("address")), ("类别", w.get("kind"))) if v},
        "article": w.get("article") or None,
        "prior": LEVEL_SCORE.get(w.get("level") or "", 3.0), "hint_categories": ["architecture"],
    }


def row_from_wenbao(w: dict) -> dict:
    """Plain card for a list site nobody summarized: level, era and address."""
    level = w.get("level") or "全国重点文物保护单位"
    when_en = era_text_en(w.get("era_text"))
    level_en = LEVEL_EN.get(level, "Protected heritage site")
    return {
        "key": f"wenbao:{w['name']}" + (f"@{w['address']}" if w.get("address") else ""),
        "title_zh": w["name"], "title_en": "",
        "summary_zh": level + (f"，{w['era_text']}" if w.get("era_text") else "") + "。"
        + (f"地址：{w['address']}。" if w.get("address") else ""),
        "summary_en": level_en + (f" ({when_en})" if when_en else "") + "."
        + (f" Address: {w['address']}." if w.get("address") else ""),
        "why_zh": "", "year": None, "year_label": w.get("era_text") or "", "era": None,
        "categories": "architecture", "score": LEVEL_SCORE.get(level, 3.0), "lat": w["lat"], "lon": w["lon"],
        "coord_kind": "building", "source": "wenbao",
        "url": f"https://zh.wikipedia.org/wiki/{w['article']}" if w.get("article")
        else f"https://zh.wikipedia.org/w/index.php?search={w['name']}",
        "url_alt": None, "license": "政府公布的文物保护单位名录",
        "attribution": f"{level}名录（政府公布），整理自维基百科列表（CC BY-SA 4.0）", "ai": 0,
    }


def row_from_item(item: dict, s: dict | None) -> dict | None:
    """One pack row for any item; s is its summary (None: not summarized).
    OSM entries without a summary are left out (a bare name is not a story)."""
    src = item.get("source", "wikipedia")
    if src == "wikipedia":
        from .summarize import fallback
        if not s and not (item.get("extract_zh") or item.get("extract_en")) and item.get("extract_ja"):
            return None  # only a Japanese lead: nothing a reader here could use without a summary
        return row_from_wiki(item, s or fallback(item))
    if src == "wenbao":
        hl = item["heritage_list"]
        base = row_from_wenbao({"name": hl["名称"], "level": hl.get("级别"), "era_text": hl.get("时代"),
                                "address": hl.get("地址"), "lat": item["lat"], "lon": item["lon"],
                                "article": item.get("article")})
    elif src == "osm":
        if not s:
            return None
        base = {"key": item["key"], "title_zh": item["label_zh"], "title_en": item.get("label_en") or "",
                "source": "osm", "url": item["url"], "url_alt": None, "license": "ODbL 1.0",
                "attribution": "© OpenStreetMap 贡献者", "lat": item["lat"], "lon": item["lon"], "ai": 0,
                "summary_en": "", "why_zh": "", "year": item.get("year"), "year_label": "", "era": None,
                "categories": "architecture", "score": 2.0, "coord_kind": "building", "summary_zh": ""}
    else:
        raise ValueError(src)
    if s:
        year = s.get("year")
        base.update({
            "title_zh": s.get("title_zh") or base["title_zh"], "title_en": s.get("title_en") or base["title_en"],
            "summary_zh": s["summary_zh"], "summary_en": s.get("summary_en") or "", "why_zh": s.get("why_zh") or "",
            "year": year, "year_label": s.get("year_label") or "", "era": s.get("era") or era_for_year(year),
            "categories": ",".join(s.get("categories") or ["architecture"]), "score": float(s["score"]),
            "coord_kind": s.get("coord_kind") or "building", "ai": is_ai(s),
        })
        if src == "wenbao" and s.get("model"):
            base["attribution"] = "摘要据" + base["attribution"] + "改写"
    return base


YEAR_IN_LABEL = re.compile(r"(?<!\d)(1\d{3}|20\d{2})(?!\d)")


def year_from_label(label: str | None) -> int | None:
    """The first 4-digit year (1000–2099) in a year label, None if there is
    none. “1982 年列入名录” says when a site was listed, not when anything
    happened there, so it gives no year."""
    if not label or "列入" in label:
        return None
    m = YEAR_IN_LABEL.search(label)
    return int(m.group(1)) if m else None


def fill_year(row: dict) -> dict:
    """Fills a missing year, and the era if that is missing too, from the label."""
    if row.get("year") is None and (y := year_from_label(row.get("year_label"))) is not None:
        row = {**row, "year": y, "era": row.get("era") or era_for_year(y)}
    return row


HAN = re.compile("[\u4e00-\u9fff]")
TRANSLATIONS = Path(__file__).resolve().parent.parent / "translations" / "en.jsonl"


def load_translations(path: Path = TRANSLATIONS) -> dict[tuple[str, str], dict]:
    """English written from the packs' Chinese text: (city/key, field) → {zh, en}."""
    if not path.exists():
        return {}
    rows = (json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip())
    return {(r["id"], r["field"]): r for r in rows}


def add_english(row: dict, city_id: str, tr: dict) -> dict:
    """Fills English fields that are empty (or still Chinese, as some OpenStreetMap
    names are) from the translations, each only while its
    Chinese text is still the one that was translated."""
    row = {**row, "why_en": row.get("why_en") or "", "en_ai": row.get("en_ai") or 0}
    for field in ("title", "summary", "why"):
        t = tr.get((f"{city_id}/{row['key']}", field))
        missing = not (en := row.get(f"{field}_en")) or HAN.search(en)
        if t and missing and t["zh"] == row.get(f"{field}_zh"):
            row[f"{field}_en"], row["en_ai"] = t["en"], 1
    return row


def read_rows(path: Path) -> list[dict]:
    """The stories of a pack already built, as rows for write_pack."""
    db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    rows = [{k: r[k] for k in r.keys() if k != "id"} for r in db.execute("SELECT * FROM stories ORDER BY id")]
    db.close()
    return rows


def write_pack(rows: list[dict], city, out_dir: Path, version: str) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{city.id}.sqlite"
    if path.exists():
        path.unlink()
    db = sqlite3.connect(path)
    db.executescript(DDL)
    rows = [fill_year(r) for r in rows if r["coord_kind"] != "city" and r["summary_zh"].strip()]
    tr = load_translations()
    rows = [add_english(r, city.id, tr) for r in rows]
    cols = list(rows[0].keys()) if rows else []
    for i, r in enumerate(rows, start=1):
        db.execute(f"INSERT INTO stories (id, {', '.join(cols)}) VALUES (?, {', '.join('?' * len(cols))})",
                   [i] + [r[c] for c in cols])
        db.execute("INSERT INTO stories_rtree VALUES (?,?,?,?,?)", (i, r["lat"], r["lat"], r["lon"], r["lon"]))
    meta = {
        "city": city.id, "name_zh": city.name_zh, "name_en": city.name_en, "version": version,
        "built_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "count": str(len(rows)),
        "schema": str(SCHEMA_VERSION), "bbox": json.dumps(city.bbox), "country": city.country,
    }
    db.executemany("INSERT INTO meta VALUES (?,?)", meta.items())
    db.commit()
    db.execute("VACUUM")
    db.close()
    print(f"[pack] {path} — {len(rows)} stories, {path.stat().st_size / 1e6:.1f} MB")
    return path


def compress_and_manifest(path: Path, city, version: str, count: int) -> dict:
    raw = path.read_bytes()
    c = zlib.compressobj(9, zlib.DEFLATED, -15)  # raw DEFLATE: what Apple's .zlib decoder reads
    data = c.compress(raw) + c.flush()
    out = path.with_suffix(".sqlite.deflate")
    out.write_bytes(data)
    entry = {
        "city": city.id, "name_zh": city.name_zh, "name_en": city.name_en, "version": version,
        "count": count, "file": out.name, "bytes": len(data), "raw_bytes": len(raw),
        "sha256": hashlib.sha256(data).hexdigest(), "bbox": list(city.bbox),
    }
    mpath = path.parent / "manifest.json"
    manifest = json.loads(mpath.read_text()) if mpath.exists() else {"schema": SCHEMA_VERSION, "packs": []}
    manifest["packs"] = [p for p in manifest["packs"] if p["city"] != city.id] + [entry]
    manifest["packs"].sort(key=lambda p: p["city"])
    mpath.write_text(json.dumps(manifest, ensure_ascii=False, indent=2))
    print(f"[pack] {out.name} {len(data) / 1e6:.1f} MB compressed; manifest updated")
    return entry
