"""Optional extra sources, read from files you download yourself.

NRHP: export the NPS spatial data (https://www.nps.gov/orgs/1094/nrhp_spatialdata.htm)
or the Excel listing (https://home.nps.gov/subjects/nationalregister/data-downloads.htm)
to CSV. Columns are matched loosely: reference number, property name, listed
date, latitude, longitude, city.

全国重点文物保护单位: a CSV you assemble from the State Council lists with columns
名称, 时代, 地址, 城市 and optionally lat, lon (WGS-84). Rows without coordinates
are geocoded with OpenStreetMap Nominatim (open data, 1 request per second,
results cached). Never use 高德/百度 geocoding results here: their terms forbid
storing them.
"""
from __future__ import annotations

import csv
import re
import time
from pathlib import Path

from .cache import Cache
from .http import Http


def _col(headers: list[str], *cands: str) -> str | None:
    norm = {re.sub(r"[^a-z0-9一-鿿]", "", h.lower()): h for h in headers}
    for c in cands:
        k = re.sub(r"[^a-z0-9一-鿿]", "", c.lower())
        if k in norm:
            return norm[k]
    return None


def _year(s: str | None) -> int | None:
    if not s:
        return None
    m = re.search(r"(1[0-9]{3}|20[0-9]{2})", s)
    return int(m.group(1)) if m else None


def load_nrhp(path: Path, bbox) -> list[dict]:
    s, w, n, e = bbox
    out, seen = [], set()
    with open(path, newline="", encoding="utf-8-sig") as f:
        r = csv.DictReader(f)
        h = r.fieldnames or []
        c_ref = _col(h, "Reference Number", "Ref#", "refnum", "NRIS_Refnum", "reference")
        c_name = _col(h, "Property Name", "RESNAME", "name")
        c_date = _col(h, "Listed Date", "CertDate", "listed")
        c_lat = _col(h, "Latitude", "lat", "y")
        c_lon = _col(h, "Longitude", "lon", "long", "x")
        c_city = _col(h, "City", "town")
        if not (c_name and c_lat and c_lon):
            raise SystemExit(f"NRHP CSV needs name/latitude/longitude columns, got {h}")
        for row in r:
            try:
                lat, lon = float(row[c_lat]), float(row[c_lon])
            except (TypeError, ValueError):
                continue
            if not (s <= lat <= n and w <= lon <= e):
                continue
            ref = (row.get(c_ref) or "").strip() if c_ref else ""
            if ref and ref.lstrip("0") in seen:  # the NPS export repeats some listings
                continue
            seen.add(ref.lstrip("0"))
            out.append({
                "ref": ref.lstrip("0") or None,
                "name": row[c_name].strip(),
                "listed_year": _year(row.get(c_date) if c_date else None),
                "city": (row.get(c_city) or "").strip() if c_city else "",
                "lat": lat, "lon": lon,
            })
    print(f"[nrhp] {len(out)} listings inside bbox")
    return out


def load_wenbao(path: Path, city_name_zh: str, bbox, http: Http, cache: Cache, locate=None) -> list[dict]:
    """Rows of a heritage-list CSV (名称,时代,地址,城市[,lat,lon,级别,类别,条目]).
    Rows without coordinates go to locate(row) first (e.g. an OSM or Wikipedia
    match), then to Nominatim; a Nominatim hit coarser than a street is refused."""
    s, w, n, e = bbox
    out = []
    with open(path, newline="", encoding="utf-8-sig") as f:
        r = csv.DictReader(f)
        h = r.fieldnames or []
        c_name, c_era, c_addr, c_city = (_col(h, "名称", "name"), _col(h, "时代", "年代", "era"),
                                         _col(h, "地址", "所在地", "address"), _col(h, "城市", "city"))
        c_lat, c_lon = _col(h, "lat", "纬度"), _col(h, "lon", "经度")
        c_level, c_kind, c_page = _col(h, "级别", "level"), _col(h, "类别", "类型"), _col(h, "条目", "article")
        skipped = 0
        for i, row in enumerate(r, 1):
            if i % 100 == 0:
                print(f"[wenbao] {i} list rows done, {len(out)} located")
            if c_city and city_name_zh not in (row.get(c_city) or ""):
                continue
            name = row[c_name].strip()
            rec = {"name": name, "era_text": (row.get(c_era) or "").strip() if c_era else "",
                   "address": (row.get(c_addr) or "").strip() if c_addr else "",
                   "level": (row.get(c_level) or "").strip() if c_level else "全国重点文物保护单位",
                   "kind": (row.get(c_kind) or "").strip() if c_kind else "",
                   "article": (row.get(c_page) or "").strip() if c_page else ""}
            lat = lon = None
            how = ""
            if c_lat and c_lon and row.get(c_lat) and row.get(c_lon):
                lat, lon, how = float(row[c_lat]), float(row[c_lon]), "list"
            elif locate and (hit := locate(rec)):
                lat, lon, how = hit[0], hit[1], hit[2]
            else:
                addr = rec["address"]
                qs = [f"{name} {city_name_zh}", f"{addr} {name}".strip()]
                if re.search(r"[路街弄巷道]\S*\d+号", addr):  # a street address: try it on its own first
                    qs.insert(0, f"{city_name_zh}{re.sub(r'[（(][^）)]*[）)]', '', addr)}")
                for q in qs:
                    hit = cache.get("nominatim", q)
                    if hit is None:
                        time.sleep(1.1)
                        res = http.get_json("https://nominatim.openstreetmap.org/search",
                                            {"q": q, "format": "jsonv2", "limit": 1,
                                             "viewbox": f"{w},{n},{e},{s}", "bounded": 1}, throttle=False)
                        hit = res[0] if res else {}
                        cache.put("nominatim", q, hit)
                        cache.commit()
                    if hit and int(hit.get("place_rank", 0)) >= 26:
                        lat, lon, how = float(hit["lat"]), float(hit["lon"]), "nominatim"
                        break
            if lat is None or not (s <= lat <= n and w <= lon <= e):
                skipped += 1
                continue
            out.append({**rec, "lat": lat, "lon": lon, "located_by": how})
    by = {}
    for o in out:
        by[o["located_by"]] = by.get(o["located_by"], 0) + 1
    print(f"[wenbao] {len(out)} sites located {by}, {skipped} without a usable location (skipped)")
    return out
