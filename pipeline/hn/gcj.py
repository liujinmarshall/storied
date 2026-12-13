"""GCJ-02 coordinates among the mainland positions, found and turned back to WGS-84.

Maps sold in mainland China use GCJ-02, which puts every point 300-700 m off. Editors copy such
positions into Wikidata and Wikipedia, where they read as WGS-84. Nothing in the number gives it
away, so a position is only corrected when a reference says so: a feature of OpenStreetMap (WGS-84)
with the same Wikidata id or the same name, or another copy of the coordinate, that fits the
converted position and not the stated one. `python -m hn gcj <city>` finds them and lists them in
data/gcj02.csv; build and repack apply the list.
"""
from __future__ import annotations

import csv
import json
import math
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path

from .http import UA

LIST = Path(__file__).resolve().parent.parent / "data" / "gcj02.csv"
# Positions that are wrong in some other way, each checked by hand against OpenStreetMap: old and new.
MOVES = LIST.with_name("positions.csv")
_A, _EE = 6378245.0, 0.00669342162296594323


def _offset(lat: float, lon: float) -> tuple[float, float]:
    x, y, pi, sin = lon - 105.0, lat - 35.0, math.pi, math.sin
    wave = (20 * sin(6 * x * pi) + 20 * sin(2 * x * pi)) * 2 / 3
    dlat = (-100 + 2 * x + 3 * y + 0.2 * y * y + 0.1 * x * y + 0.2 * math.sqrt(abs(x)) + wave
            + (20 * sin(y * pi) + 40 * sin(y / 3 * pi)) * 2 / 3
            + (160 * sin(y / 12 * pi) + 320 * sin(y * pi / 30)) * 2 / 3)
    dlon = (300 + x + 2 * y + 0.1 * x * x + 0.1 * x * y + 0.1 * math.sqrt(abs(x)) + wave
            + (20 * sin(x * pi) + 40 * sin(x / 3 * pi)) * 2 / 3
            + (150 * sin(x / 12 * pi) + 300 * sin(x / 30 * pi)) * 2 / 3)
    rad = math.radians(lat)
    m = 1 - _EE * sin(rad) ** 2
    return (dlat * 180 / (_A * (1 - _EE) / (m * math.sqrt(m)) * pi),
            dlon * 180 / (_A / math.sqrt(m) * math.cos(rad) * pi))


def to_gcj(lat: float, lon: float) -> tuple[float, float]:
    dlat, dlon = _offset(lat, lon)
    return lat + dlat, lon + dlon


def to_wgs(lat: float, lon: float) -> tuple[float, float]:
    """The WGS-84 point whose GCJ-02 position is (lat, lon), to well under a metre."""
    a, b = lat, lon
    for _ in range(5):
        x, y = to_gcj(a, b)
        a, b = a - (x - lat), b - (y - lon)
    return a, b


def metres(a, b) -> float:
    return math.hypot((a[0] - b[0]) * 111195, (a[1] - b[1]) * 111195 * math.cos(math.radians(a[0])))


# --- References -------------------------------------------------------------

QLEVER = "https://qlever.dev/api/osm-planet"  # public SPARQL endpoint over OpenStreetMap (ODbL)
MAINLAND = ("xiamen", "shanghai", "beijing", "nanjing", "xian", "hangzhou", "suzhou", "guangzhou", "luoyang", "quanzhou", "chengdu")


def fetch_refs(bbox, path: Path) -> dict:
    """Every named OpenStreetMap feature in the city's box but roads and shops, as
    {osm id: [[names], wikidata id, lat, lon, [s, w, n, e] or null]}."""
    if path.exists():
        return json.loads(path.read_text())
    rows: dict[str, list] = {}
    s, w, n, e = bbox
    area = f"POLYGON(({w} {s},{e} {s},{e} {n},{w} {n},{w} {s}))"
    key = "https://www.openstreetmap.org/wiki/Key:"
    for tag in ("name", "name:zh", "old_name", "alt_name", "official_name"):
        q = f"""PREFIX geo: <http://www.opengis.net/ont/geosparql#>
PREFIX geof: <http://www.opengis.net/def/function/geosparql/>
SELECT ?o ?n ?w ?e WHERE {{
  BIND("{area}"^^geo:wktLiteral AS ?a)
  ?o <{key}{tag}> ?n . ?o geo:hasGeometry/geo:asWKT ?g .
  FILTER geof:sfIntersects(?a, ?g) BIND(geof:envelope(?g) AS ?e)
  OPTIONAL {{ ?o <{key}wikidata> ?w }}
  MINUS {{ ?o <{key}highway> ?h }} MINUS {{ ?o <{key}shop> ?s }} }}"""
        req = urllib.request.Request(QLEVER, data=urllib.parse.urlencode({"query": q}).encode(),
                                     headers={"User-Agent": UA, "Accept": "application/sparql-results+json"})
        with urllib.request.urlopen(req, timeout=180) as resp:
            found = json.loads(resp.read())["results"]["bindings"]
        for r in found:
            r = {k: v["value"] for k, v in r.items()}
            pts = [(float(b), float(a)) for a, b in re.findall(r"(-?[\d.]+) (-?[\d.]+)", r["e"])]
            box = [min(a for a, _ in pts), min(b for _, b in pts), max(a for a, _ in pts), max(b for _, b in pts)]
            row = rows.setdefault("/".join(r["o"].split("/")[-2:]),
                                  [[], r.get("w"), (box[0] + box[2]) / 2, (box[1] + box[3]) / 2,
                                   box if box[0] < box[2] else None])
            if r["n"] not in row[0]:
                row[0].append(r["n"])
        time.sleep(2)
    path.write_text(json.dumps(rows, ensure_ascii=False))
    return rows


def norm(name: str | None, city_zh: str = "") -> str:
    s = re.sub(r"[\s·•・,，、()（）\"“”‘’《》\-—_]", "", re.sub(r"[（(].*?[)）]", "", name or "")).lower()
    for p in (city_zh + "市", city_zh):
        if city_zh and s.startswith(p) and len(s) - len(p) >= 3:
            return s[len(p):]
    return s


def _miss(p, ref) -> float:
    """How far p is outside the feature (0 inside its bounding box)."""
    c, b = ref
    return metres(p, c) if not b else metres(p, (min(max(p[0], b[0]), b[2]), min(max(p[1], b[1]), b[3])))


def verdict(p, refs) -> str | None:
    """"gcj" when a reference fits p turned to WGS-84 and not p itself, "ok" when p fits, else None.
    refs: [((lat, lon) of the middle, [s, w, n, e] or None)] of features that are the same place."""
    w = to_wgs(*p)
    mid0, mid1 = (min(metres(q, r[0]) for r in refs) for q in (p, w))
    out0, out1 = (min(_miss(q, r) for r in refs) for q in (p, w))
    if mid0 >= 300 and mid1 <= 200 and mid1 < mid0 / 2 or out0 >= 200 and out1 <= 100 and mid1 < mid0:
        return "gcj"
    return "ok" if out0 < 250 and mid0 <= mid1 else None


def cross(p, others) -> str | None:
    """The same question asked of the place's other published coordinates: two copies of one
    survey, one left in GCJ-02, differ by exactly the local offset."""
    w = to_wgs(*p)
    if any(metres(w, o) < 60 for o in others):
        return "gcj"
    return "ok" if any(metres(to_wgs(*o), p) < 60 or metres(o, p) < 150 for o in others) else None


# --- The corrections ----------------------------------------------------------

def load(path: Path = LIST) -> dict[tuple[str, str], tuple[float, float]]:
    """(city, key) -> the position known to be GCJ-02."""
    if not path.exists():
        return {}
    with open(path, newline="", encoding="utf-8") as f:
        return {(r["city"], r["key"]): (float(r["lat_gcj"]), float(r["lon_gcj"])) for r in csv.DictReader(f)}


def load_moves(path: Path = MOVES) -> dict[tuple[str, str], tuple[tuple[float, float], tuple[float, float]]]:
    if not path.exists():
        return {}
    with open(path, newline="", encoding="utf-8") as f:
        return {(r["city"], r["key"]): ((float(r["lat_old"]), float(r["lon_old"])), (float(r["lat"]), float(r["lon"])))
                for r in csv.DictReader(f)}


def fix(rows: list[dict], city_id: str, known: dict | None = None) -> int:
    """Turns the listed positions to WGS-84 (and applies the hand-checked moves), in place, each only while it is still the one that was
    checked (so a position corrected upstream, or here already, is left alone). Returns how many."""
    known = load() if known is None else known
    moves = load_moves()
    n = 0
    for r in rows:
        bad = known.get((city_id, r["key"]))
        if bad and metres(bad, (r["lat"], r["lon"])) < 5:
            r["lat"], r["lon"] = (round(v, 6) for v in to_wgs(r["lat"], r["lon"]))
            n += 1
        elif (m := moves.get((city_id, r["key"]))) and metres(m[0], (r["lat"], r["lon"])) < 5:
            r["lat"], r["lon"] = m[1]
            n += 1
    return n


def drop_twins(rows: list[dict], city_id: str, radius_m: float = 150) -> tuple[list[dict], int]:
    """Drops OpenStreetMap rows whose place is now at the same spot as a moved row of the same name,
    as a build would have: before the move they were too far apart to be recognized."""
    moved = {k for c, k in [*load(), *load_moves()] if c == city_id}
    by: dict[str, list[dict]] = {}
    for r in rows:
        if r["key"] in moved:
            by.setdefault(norm(r["title_zh"]), []).append(r)
    out = [r for r in rows if r["source"] != "osm" or not any(
        metres((r["lat"], r["lon"]), (t["lat"], t["lon"])) < radius_m for t in by.get(norm(r["title_zh"]), []))]
    return out, len(rows) - len(out)


def article_coords(rows: list[dict], http, cache) -> dict[str, list[tuple[float, float]]]:
    """key -> the coordinates the row's Wikipedia articles state (zh and en)."""
    want: dict[str, dict[str, str]] = {"zh": {}, "en": {}}
    for r in rows:
        for url in (r.get("url"), r.get("url_alt")):
            if m := re.match(r"https://(zh|en)\.wikipedia\.org/wiki/(.+)", url or ""):
                want[m[1]][urllib.parse.unquote(m[2]).replace("_", " ")] = r["key"]
    out: dict[str, list] = {}
    for lang, titles in want.items():
        todo = [t for t in titles if cache.get("wp_coord", f"{lang}:{t}") is None]
        for i in range(0, len(todo), 50):
            batch = todo[i:i + 50]
            d = http.get_json(f"https://{lang}.wikipedia.org/w/api.php", {
                "action": "query", "prop": "coordinates", "colimit": "max", "titles": "|".join(batch),
                "redirects": 1, "format": "json", "formatversion": 2})
            back = {t: t for t in batch}
            for r in d["query"].get("normalized", []) + d["query"].get("redirects", []):
                back[r["to"]] = back.get(r["from"], r["from"])
            got = {back.get(p["title"], p["title"]): [c["lat"], c["lon"]]
                   for p in d["query"]["pages"] for c in (p.get("coordinates") or [])[:1]}
            for t in batch:
                cache.put("wp_coord", f"{lang}:{t}", got.get(t, []))
            cache.commit()
        for t, key in titles.items():
            if c := cache.get("wp_coord", f"{lang}:{t}"):
                out.setdefault(key, []).append(tuple(c))
    return out


def find(rows: list[dict], city, refs: dict, http, cache) -> tuple[list[dict], dict]:
    """The rows whose position is GCJ-02, with what shows it."""
    by_q: dict[str, list] = {}
    by_n: dict[str, list] = {}
    for names, q, lat, lon, box in refs.values():
        ref = ((lat, lon), box)
        if q:
            by_q.setdefault(q, []).append(ref)
        for n in {norm(x, city.name_zh) for name in names for x in re.split("[;；]", name)}:
            by_n.setdefault(n, []).append(ref)
    coords = article_coords(rows, http, cache)
    found, stats = [], {"osm_ok": 0, "osm_gcj": 0, "article_agrees": 0, "article_gcj": 0, "unclear": 0, "no_reference": 0}
    for r in rows:
        p = (r["lat"], r["lon"])
        w = to_wgs(*p)
        how, near = "osm wikidata", by_q.get(r["key"]) or []
        if not near:
            near = [f for f in by_n.get(norm(r["title_zh"], city.name_zh), [])
                    if min(metres(p, f[0]), metres(w, f[0])) < 1500]
            how = "osm name"
        v = verdict(p, near) if near else None
        kind = "osm"
        if v is None and (others := coords.get(r["key"])):
            v, how, kind = cross(p, others), "wikipedia coordinate", "article"
        if kind == "article" and v == "ok":
            v = "agrees"  # weak: the article may have copied the same wrong position
        stats[f"{kind}_{v}" if v else "unclear" if near else "no_reference"] += 1
        if v == "gcj":
            found.append({"city": city.id, "key": r["key"], "title": r["title_zh"],
                          "lat_gcj": r["lat"], "lon_gcj": r["lon"], "evidence": how})
    return found, stats


def save(found: list[dict], path: Path = LIST) -> None:
    """Adds to the list; rows already there stay (their packs may be corrected by now)."""
    cols = ["city", "key", "title", "lat_gcj", "lon_gcj", "evidence"]
    old = {}
    if path.exists():
        with open(path, newline="", encoding="utf-8") as f:
            old = {(r["city"], r["key"]): r for r in csv.DictReader(f)}
    for r in found:
        old.setdefault((r["city"], r["key"]), r)
    path.parent.mkdir(exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, cols)
        w.writeheader()
        w.writerows(old[k] for k in sorted(old))
