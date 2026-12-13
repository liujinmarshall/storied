"""Coverage check from the doc's metrics: pick 50 random points in each city's
core area and count readable stories within 1 km. Target: >= 10 stories at
>= 90% of points."""
from __future__ import annotations

import math
import random
import sqlite3
from pathlib import Path

from .pack import haversine

LAND_RADIUS_M = 150
LAND_QUERY = """[out:json][timeout:180];
(
{parts}
);
out center;"""


def nearby(db: sqlite3.Connection, lat: float, lon: float, radius_m: float) -> list[tuple]:
    dlat = radius_m / 111320.0
    dlon = radius_m / (111320.0 * max(0.01, math.cos(math.radians(lat))))
    rows = db.execute(
        "SELECT s.id, s.lat, s.lon, s.score FROM stories_rtree r JOIN stories s ON s.id = r.id "
        "WHERE r.min_lat >= ? AND r.max_lat <= ? AND r.min_lon >= ? AND r.max_lon <= ?",
        (lat - dlat, lat + dlat, lon - dlon, lon + dlon)).fetchall()
    out = []
    for sid, la, lo, sc in rows:
        d = haversine(lat, lon, la, lo)
        if d <= radius_m:
            out.append((sid, d, sc))
    return out


def land_points(city, http=None, cache=None) -> list[tuple[float, float]]:
    """Centers of OSM roads (and, in small cores, buildings) inside the city's
    core boxes: a sampled point counts as land when one is within 150 m.
    One Overpass query per city, cached."""
    from .cache import Cache
    from .http import Http
    from .osm import ENDPOINTS
    cache = cache or Cache(Path(__file__).resolve().parent.parent / "work" / "cache.sqlite")
    key = f"{city.id}:{city.core}"
    pts = cache.get("land", key)
    if pts is None:
        http = http or Http()
        parts = "\n".join(f'  way["highway"]({s},{w},{n},{e});' for s, w, n, e in city.core)
        q = LAND_QUERY.format(parts=parts)
        data = None
        for url in ENDPOINTS:
            try:
                print(f"[coverage] {city.id}: fetching land reference points from {url}")
                data = http.get_json(url, {"data": q}, throttle=False, max_tries=4)
                break
            except Exception as ex:  # noqa: BLE001
                print(f"[coverage] {url} failed: {ex}")
        if data is None:
            raise RuntimeError("no Overpass endpoint answered")
        pts = [[round(el["center"]["lat"], 5), round(el["center"]["lon"], 5)]
               for el in data.get("elements", []) if el.get("center")]
        cache.put("land", key, pts)
        cache.commit()
    return [tuple(p) for p in pts]


class _Grid:
    """Points bucketed by ~0.01° cells for quick within-radius checks."""

    def __init__(self, pts):
        self.cells: dict[tuple[int, int], list] = {}
        for la, lo in pts:
            self.cells.setdefault((int(la * 100), int(lo * 100)), []).append((la, lo))

    def near(self, lat, lon, radius_m) -> bool:
        ci, cj = int(lat * 100), int(lon * 100)
        for i in (ci - 1, ci, ci + 1):
            for j in (cj - 1, cj, cj + 1):
                for la, lo in self.cells.get((i, j), ()):
                    if haversine(lat, lon, la, lo) <= radius_m:
                        return True
        return False


def sample_points(city, land: list[tuple[float, float]] | None, n: int = 50, seed: int = 7,
                  max_tries: int = 20000) -> list[tuple[float, float]]:
    """n random points in the core boxes, keeping only those on land (an OSM
    road within LAND_RADIUS_M) when land reference points are given."""
    rnd = random.Random(seed)
    grid = _Grid(land) if land else None
    out = []
    areas = [(nn - s) * (e - w) for s, w, nn, e in city.core]  # boxes weighted by area
    for _ in range(max_tries):
        s, w, nn, e = rnd.choices(city.core, weights=areas)[0]
        lat, lon = rnd.uniform(s, nn), rnd.uniform(w, e)
        if grid is None or grid.near(lat, lon, LAND_RADIUS_M):
            out.append((lat, lon))
            if len(out) == n:
                break
    return out


def check(pack: Path, city, n: int = 50, radius_m: float = 1000, need: int = 10, seed: int = 7,
          land: list[tuple[float, float]] | None = None, fetch_land: bool = True) -> dict:
    if land is None and fetch_land:
        try:
            land = land_points(city)
        except Exception as ex:  # noqa: BLE001
            print(f"[coverage] land filter unavailable ({ex}); sampling the whole core boxes")
    db = sqlite3.connect(pack)
    counts = [len(nearby(db, lat, lon, radius_m)) for lat, lon in sample_points(city, land, n, seed)]
    n = len(counts)
    ok = sum(c >= need for c in counts)
    res = {"city": city.id, "points": n, "pass": ok, "rate": ok / n, "median": sorted(counts)[n // 2],
           "min": min(counts)}
    flag = "OK" if res["rate"] >= 0.9 else "BELOW TARGET"
    where = "land points" if land else "points"
    print(f"[coverage] {city.id}: {ok}/{n} {where} have >= {need} stories within {radius_m:.0f} m "
          f"(median {res['median']}, min {res['min']}) — {flag}")
    return res
