"""Extra source: OpenStreetMap historic sites, museums, memorials and places of
worship, via the Overpass API (one query per city, raw response cached).

OSM data is ODbL 1.0: rows from here carry "© OpenStreetMap 贡献者" and the
app credits OpenStreetMap on the packs page. Only tags are used as facts.
"""
from __future__ import annotations

import re

from .cache import Cache
from .http import Http
from .pack import haversine

# overpass-api.de told this client on 2026-12-11 that its queries are permanently
# banned. Respect that: don't add it back or work around it.
ENDPOINTS = [
    "https://overpass.private.coffee/api/interpreter",
]

QUERY = """[out:json][timeout:180];
(
  nwr["historic"]["name"]({s},{w},{n},{e});
  nwr["heritage"]["name"]({s},{w},{n},{e});
  nwr["memorial"]["name"]({s},{w},{n},{e});
  nwr["tourism"="museum"]["name"]({s},{w},{n},{e});
  nwr["amenity"="place_of_worship"]["name"]({s},{w},{n},{e});
);
out center tags;"""

# Tags worth keeping as facts for the summary.
FACT_TAGS = ("historic", "heritage", "heritage:operator", "start_date", "inscription", "description",
             "name", "name:zh", "name:en", "wikipedia", "wikidata", "memorial", "tourism", "amenity",
             "religion", "denomination", "building", "ruins", "castle_type", "fort_type", "addr:street")
JUNK_HISTORIC = {"boundary_stone", "milestone", "bench", "district", "yes"}
JUNK_MEMORIAL = {"bench", "ghost_bike"}


def fetch(city, http: Http, cache: Cache, refresh: bool = False) -> list[dict]:
    raw = None if refresh else cache.get("overpass", city.id)
    if raw is None:
        s, w, n, e = city.bbox
        q = QUERY.format(s=s, w=w, n=n, e=e)
        last = None
        for url in ENDPOINTS:
            try:
                print(f"[osm] {city.id}: querying {url}")
                raw = http.get_json(url, {"data": q}, throttle=False, max_tries=4)
                if "elements" in raw:
                    break
            except Exception as ex:  # noqa: BLE001
                last = ex
                print(f"[osm] {url} failed: {ex}")
                raw = None
        if raw is None:
            raise RuntimeError(f"all Overpass endpoints failed: {last}")
        cache.put("overpass", city.id, raw)
        cache.commit()
    feats = parse(raw)
    print(f"[osm] {city.id}: {len(raw.get('elements', []))} elements, {len(feats)} named features")
    return feats


def parse(raw: dict) -> list[dict]:
    out = []
    for el in raw.get("elements", []):
        tags = el.get("tags") or {}
        if el["type"] == "node":
            lat, lon = el.get("lat"), el.get("lon")
        else:
            c = el.get("center") or {}
            lat, lon = c.get("lat"), c.get("lon")
        if lat is None or not tags.get("name"):
            continue
        out.append({"osm_type": el["type"], "osm_id": el["id"], "lat": lat, "lon": lon,
                    "tags": {k: v for k, v in tags.items() if k in FACT_TAGS}})
    return out


def interesting(tags: dict) -> bool:
    """Drops names-only junk: a bare historic=yes, boundary stones, benches."""
    h, m = tags.get("historic"), tags.get("memorial")
    facts = any(tags.get(k) for k in ("heritage", "start_date", "description", "inscription", "wikidata", "wikipedia"))
    if h in JUNK_HISTORIC and not facts:
        return False
    if m in JUNK_MEMORIAL:
        return False
    return bool(h or tags.get("heritage") or m or tags.get("tourism") == "museum"
                or tags.get("amenity") == "place_of_worship")


def norm(name: str | None) -> str:
    """Comparable name: no spaces or brackets; a few traditional forms folded."""
    s = re.sub(r"[\s（）()·・\-—]", "", name or "")
    return s.translate(str.maketrans("廈門鼓嶼樓臺館園紀廟寺黃陳鄭龍灣島區", "厦门鼓屿楼台馆园纪庙寺黄陈郑龙湾岛区"))


def names(item: dict) -> set[str]:
    return {norm(x) for x in (item.get("label_zh"), item.get("zh_title"), item.get("label_en"), item.get("en_title"))
            if x}


def dedupe(feats: list[dict], items: list[dict], radius_m: float = 150) -> list[dict]:
    """Features not already covered by a Wikidata item (by wikidata tag, then by
    the same normalized name within radius_m), and not repeated in OSM."""
    by_qid = {it.get("qid") for it in items if it.get("qid")}
    out: list[dict] = []
    for f in sorted(feats, key=lambda f: (f["osm_type"], f["osm_id"])):
        t = f["tags"]
        if not interesting(t):
            continue
        if t.get("wikidata") in by_qid:
            continue
        nm = {norm(t.get("name")), norm(t.get("name:zh"))} - {""}
        if any(nm & names(it) and haversine(f["lat"], f["lon"], it["lat"], it["lon"]) <= radius_m for it in items):
            continue
        if any(nm & {norm(o["tags"].get("name"))} and haversine(f["lat"], f["lon"], o["lat"], o["lon"]) <= radius_m
               for o in out):
            continue
        out.append(f)
    return out


def to_item(f: dict) -> dict:
    t = f["tags"]
    key = f"osm:{f['osm_type']}/{f['osm_id']}"
    year = None
    m = re.match(r"^~?(\d{3,4})", t.get("start_date", ""))
    if m:
        year = int(m.group(1))
    return {
        "key": key, "qid": None, "source": "osm", "lat": f["lat"], "lon": f["lon"],
        "label_zh": t.get("name:zh") or t.get("name"), "label_en": t.get("name:en"),
        "zh_title": None, "en_title": None, "extract_zh": "", "extract_en": "",
        "year": year, "types": [], "heritage": [], "nrhp": None,
        "osm_tags": t, "url": f"https://www.openstreetmap.org/{f['osm_type']}/{f['osm_id']}",
        "prior": 2.0 + (1.0 if t.get("heritage") else 0) + (1.0 if t.get("historic") else 0),
        "hint_categories": ["military"] if t.get("historic") in ("fort", "castle", "bunker", "battlefield")
        else ["architecture"],
    }
