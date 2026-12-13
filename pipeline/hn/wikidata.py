"""Step 1: every Wikidata item with a coordinate inside the city bbox that has
an English or Chinese Wikipedia article.

Wikidata (CC0) gives the dedup key (QID), years, instance-of types and
cross-references (NRHP number, heritage designation). Queries run per
0.1-degree tile so none hits the 60-second query timeout.
"""
from __future__ import annotations

import re
import time

from .cache import Cache
from .cities import City
from .http import Http

SPARQL = "https://query.wikidata.org/sparql"
TILE_GAP = 3  # seconds between uncached tile queries

# Light query: only items in the box with a zh or en article. Labels, types
# and years come from wbgetentities, so the query service does no joins or
# GROUP BY (the heavy version earned 429s with a 1,000 s Retry-After).
QUERY = """
SELECT ?item ?coord ?enTitle ?zhTitle WHERE {
  SERVICE wikibase:box {
    ?item wdt:P625 ?coord .
    bd:serviceParam wikibase:cornerSouthWest "Point(%(w)f %(s)f)"^^geo:wktLiteral ;
                    wikibase:cornerNorthEast "Point(%(e)f %(n)f)"^^geo:wktLiteral .
  }
  OPTIONAL { ?en schema:about ?item ; schema:isPartOf <https://en.wikipedia.org/> ; schema:name ?enTitle . }
  OPTIONAL { ?zh schema:about ?item ; schema:isPartOf <https://zh.wikipedia.org/> ; schema:name ?zhTitle . }
  FILTER(BOUND(?enTitle) || BOUND(?zhTitle))
}
"""

API = "https://www.wikidata.org/w/api.php"
DATE_PROPS = ("P571", "P585", "P580", "P1619", "P729")

POINT = re.compile(r"Point\(([-\d.eE]+) ([-\d.eE]+)\)")


def tiles(bbox, step=0.1):
    import math
    s, w, n, e = bbox
    rows = max(1, math.ceil(round((n - s) / step, 6)))
    cols = max(1, math.ceil(round((e - w) / step, 6)))
    for i in range(rows):
        for j in range(cols):
            yield (round(s + i * step, 4), round(w + j * step, 4),
                   round(min(s + (i + 1) * step, n), 4), round(min(w + (j + 1) * step, e), 4))


def parse_rows(bindings: list[dict]) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for b in bindings:
        qid = b["item"]["value"].rsplit("/", 1)[-1]
        m = POINT.match(b["coord"]["value"])
        if not m:
            continue
        lon, lat = float(m.group(1)), float(m.group(2))
        v = lambda k: b[k]["value"] if k in b else None  # noqa: E731
        year = v("year")
        rec = out.setdefault(qid, {
            "qid": qid, "lat": lat, "lon": lon,
            "en_title": v("enTitle"), "zh_title": v("zhTitle"),
            "label_en": v("labelEn"), "label_zh": v("labelZh"),
            "year": int(float(year)) if year else None,
            "types": [t for t in (v("types") or "").split(",") if t],
            "nrhp": v("nrhpRef"),
            "heritage": [t for t in (v("heritages") or "").split(",") if t],
        })
        # An item can carry several coordinates; keep the first, merge the rest.
        if year and rec["year"] is not None:
            rec["year"] = min(rec["year"], int(float(year)))
    return out


def parse_light_rows(bindings: list[dict]) -> dict[str, dict]:
    """Rows of the light query: position and titles only; details() adds the rest."""
    out: dict[str, dict] = {}
    for b in bindings:
        qid = b["item"]["value"].rsplit("/", 1)[-1]
        m = POINT.match(b["coord"]["value"])
        if not m or qid in out:
            continue
        v = lambda k: b[k]["value"] if k in b else None  # noqa: E731
        out[qid] = {"qid": qid, "lat": float(m.group(2)), "lon": float(m.group(1)),
                    "en_title": v("enTitle"), "zh_title": v("zhTitle")}
    return out


def _ids(claims: dict, prop: str) -> list[str]:
    out = []
    for c in claims.get(prop, []):
        v = (c.get("mainsnak", {}).get("datavalue") or {}).get("value")
        if isinstance(v, dict) and v.get("id"):
            out.append(v["id"])
    return out


def _year(claims: dict) -> int | None:
    years = []
    for prop in DATE_PROPS:
        for c in claims.get(prop, []):
            v = (c.get("mainsnak", {}).get("datavalue") or {}).get("value")
            t = v.get("time") if isinstance(v, dict) else None
            m = re.match(r"([+-])(\d+)-", t or "")
            if m:
                years.append(int(m.group(2)) * (-1 if m.group(1) == "-" else 1))
    return min(years) if years else None


def details(entity: dict) -> dict:
    """Labels, types, NRHP ref, heritage designations and earliest year of one
    wbgetentities entity, in the record shape parse_rows used to fill."""
    labels = entity.get("labels", {})
    lab = lambda *langs: next((labels[l]["value"] for l in langs if l in labels), None)  # noqa: E731
    claims = entity.get("claims", {})
    nrhp = next((c["mainsnak"]["datavalue"]["value"] for c in claims.get("P649", [])
                 if c.get("mainsnak", {}).get("datavalue")), None)
    return {
        "label_en": lab("en"), "label_zh": lab("zh", "zh-hans", "zh-cn"),
        "year": _year(claims), "types": _ids(claims, "P31"),
        "nrhp": nrhp, "heritage": _ids(claims, "P1435"),
    }


def fetch_details(qids: list[str], http: Http, cache: Cache) -> dict[str, dict]:
    out = {q: cache.get("wikidata_entity", q) for q in qids}
    todo = [q for q, v in out.items() if v is None]
    if todo:
        print(f"[wikidata] details: {len(qids) - len(todo)} cached, {len(todo)} to fetch ({(len(todo) + 49) // 50} calls)")
    for i in range(0, len(todo), 50):
        batch = todo[i:i + 50]
        data = http.get_json(API, {"action": "wbgetentities", "ids": "|".join(batch), "props": "labels|claims",
                                   "languages": "zh|zh-hans|zh-cn|en", "format": "json", "formatversion": "2"})
        ents = data.get("entities", {})
        for q in batch:
            d = details(ents.get(q, {}))
            cache.put("wikidata_entity", q, d)
            out[q] = d
        cache.commit()
        print(f"[wikidata] details {min(i + 50, len(todo))}/{len(todo)}")
    return out


JA_QUERY = """
SELECT ?item ?coord ?jaTitle ?has ?her WHERE {
  SERVICE wikibase:box {
    ?item wdt:P625 ?coord .
    bd:serviceParam wikibase:cornerSouthWest "Point(%(w)f %(s)f)"^^geo:wktLiteral ;
                    wikibase:cornerNorthEast "Point(%(e)f %(n)f)"^^geo:wktLiteral .
  }
  ?ja schema:about ?item ; schema:isPartOf <https://ja.wikipedia.org/> ; schema:name ?jaTitle .
  OPTIONAL { ?x schema:about ?item ; schema:isPartOf <https://zh.wikipedia.org/> . BIND(1 AS ?z) }
  OPTIONAL { ?y schema:about ?item ; schema:isPartOf <https://en.wikipedia.org/> . BIND(1 AS ?en) }
  BIND(IF(BOUND(?z) || BOUND(?en), 1, 0) AS ?has)
  OPTIONAL { ?item wdt:P1435 ?her }
}
"""
# Japanese-only articles worth a look: historic kinds of place by their name.
JA_PLACE = re.compile(r"(跡|墓|霊園|古墳|貝塚|塚|神社|神宮|大社|天満宮|八幡宮|東照宮|稲荷|寺|院|観音|不動|堂|橋|坂|邸|門|碑|像|"
                      r"城|屋敷|庭園|記念館|美術館|博物館|資料館|旧居|住宅|教会|会館|宿|一里塚|刑場|砲台|飛行場|本陣|銭湯|閣)$")
JA_NOT = re.compile(r"(病院|学院|大学院|学校|図書館|駅|区民|市立|マンション|幼稚園)")


def collect_ja(city: City, http: Http, cache: Cache) -> dict[str, dict]:
    """Items that only Japanese Wikipedia covers: heritage-designated ones and
    those named like a historic place. They reach a pack only with a written
    summary, as a Japanese lead is no use to a Chinese or English reader."""
    rows = cache.get("wikidata_ja", city.id)
    if rows is None:
        s, w, n, e = city.bbox
        data = http.get_json(SPARQL, {"query": JA_QUERY % dict(s=s, w=w, n=n, e=e), "format": "json"},
                             accept="application/sparql-results+json", throttle=False, max_tries=3)
        rows = {}
        for b in data["results"]["bindings"]:
            m, q = POINT.match(b["coord"]["value"]), b["item"]["value"].rsplit("/", 1)[-1]
            if m:
                r = rows.setdefault(q, {"qid": q, "lat": float(m[2]), "lon": float(m[1]),
                                        "ja_title": b["jaTitle"]["value"], "has": int(b["has"]["value"]), "heritage": []})
                if "her" in b:
                    r["heritage"].append(b["her"]["value"].rsplit("/", 1)[-1])
        cache.put("wikidata_ja", city.id, rows)
        cache.commit()
    out = {}
    for q, r in rows.items():
        t = re.sub(r"\s*\(.*\)$", "", r["ja_title"])
        if not r["has"] and (r["heritage"] or (JA_PLACE.search(t) and not JA_NOT.search(t))):
            out[q] = {**r, "en_title": None, "zh_title": None}
    for q, d in fetch_details(list(out), http, cache).items():
        out[q].update(d)
    print(f"[wikidata] {city.id}: {len(out)} places with only a Japanese article")
    return out


def collect(city: City, http: Http, cache: Cache, refresh: bool = False) -> dict[str, dict]:
    items: dict[str, dict] = {}
    # The query service answers a second query within minutes with 429 and a
    # ~1,000 s Retry-After, so ask for the whole city in one light query first
    # and fall back to tiles only if that fails (a timeout on a dense city).
    whole = f"{city.id}:all"
    rows = None if refresh else cache.get("wikidata_box", whole)
    if rows is None and not any(cache.get(ns, f"{city.id}:{t}") for ns in ("wikidata_tile", "wikidata_box")
                                for t in tiles(city.bbox)):
        s, w, n, e = city.bbox
        print(f"[wikidata] {city.id}: one query for the whole box {city.bbox}")
        try:
            data = http.get_json(SPARQL, {"query": QUERY % dict(s=s, w=w, n=n, e=e), "format": "json"},
                                 accept="application/sparql-results+json", throttle=False, max_tries=3)
            rows = parse_light_rows(data["results"]["bindings"])
            cache.put("wikidata_box", whole, rows)
            cache.commit()
        except Exception as ex:  # noqa: BLE001
            print(f"[wikidata] {city.id}: whole-box query failed ({ex}); using tiles")
    all_tiles = [] if rows is not None else list(tiles(city.bbox))
    if rows is not None:
        print(f"[wikidata] {city.id}: {len(rows)} items in one query")
        items.update(rows)
    for i, t in enumerate(all_tiles):
        key = f"{city.id}:{t}"
        # Tiles cached by the old one-query version already hold full records.
        rows = None if refresh else (cache.get("wikidata_tile", key) or cache.get("wikidata_box", key))
        if rows is None:
            s, w, n, e = t
            print(f"[wikidata] {city.id} tile {i + 1}/{len(all_tiles)} {t}")
            data = http.get_json(SPARQL, {"query": QUERY % dict(s=s, w=w, n=n, e=e), "format": "json"},
                                 accept="application/sparql-results+json", throttle=False)
            rows = parse_light_rows(data["results"]["bindings"])
            cache.put("wikidata_box", key, rows)
            cache.commit()
            print(f"[wikidata] {city.id} tile {i + 1}/{len(all_tiles)}: {len(rows)} items")
            time.sleep(TILE_GAP)
        else:
            print(f"[wikidata] {city.id} tile {i + 1}/{len(all_tiles)}: {len(rows)} items (cached)")
        items.update(rows)
    need = [q for q, it in items.items() if "types" not in it]
    for q, d in fetch_details(need, http, cache).items():
        items[q].update(d)
    print(f"[wikidata] {city.id}: {len(items)} items with a zh/en article")
    return items
