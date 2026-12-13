"""Step 2: lead sections ("导言") and recent page views from English and
Chinese Wikipedia, 20 titles per request (the extracts limit for intros).

Runs only server-side; the app never calls Wikipedia.
"""
from __future__ import annotations

from .cache import Cache
from .http import Http

API = "https://{lang}.wikipedia.org/w/api.php"


def fetch_intros(lang: str, titles: list[str], http: Http, cache: Cache) -> dict[str, dict]:
    ns = f"wp_{lang}"
    have = {t: cache.get(ns, t) for t in titles}
    todo = [t for t, v in have.items() if v is None]
    print(f"[wikipedia] {lang}: {len(titles) - len(todo)} cached, {len(todo)} to fetch")
    for i in range(0, len(todo), 20):
        batch = todo[i:i + 20]
        params = {
            "action": "query", "format": "json", "formatversion": "2",
            "prop": "extracts|pageviews|info", "inprop": "url",
            "exintro": "1", "explaintext": "1", "exlimit": "20",
            "pvipdays": "60", "redirects": "1",
            "titles": "|".join(batch),
        }
        if lang == "zh":
            params["variant"] = "zh-cn"  # 简体
        data = http.get_json(API.format(lang=lang), params)
        q = data.get("query", {})
        # Map normalized / redirected titles back to what we asked for.
        back: dict[str, str] = {t: t for t in batch}
        for m in q.get("normalized", []) + q.get("redirects", []):
            back[m["to"]] = back.get(m["from"], m["from"])
        got = {}
        for p in q.get("pages", []):
            orig = back.get(p.get("title"), p.get("title"))
            views = p.get("pageviews") or {}
            got[orig] = {
                "extract": (p.get("extract") or "").strip(),
                "url": p.get("fullurl") or f"https://{lang}.wikipedia.org/wiki/{orig.replace(' ', '_')}",
                "views60": sum(v for v in views.values() if v),
                "missing": bool(p.get("missing")),
            }
        for t in batch:
            got.setdefault(t, {"extract": "", "url": "", "views60": 0, "missing": True})
        cache.put_many(ns, got)
        if (i // 20) % 25 == 0:
            print(f"[wikipedia] {lang}: {min(i + 20, len(todo))}/{len(todo)}")
        have.update(got)
    return have


def backfill_views(lang: str, http: Http, cache: Cache) -> int:
    """The API answers page views for only some of a batch and puts the rest
    behind `continue`, which fetch_intros doesn't follow: about 70% of pages
    were cached with 0 views. Asks again for those, 50 at a time."""
    ns = f"wp_{lang}"
    recs = cache.all(ns)
    todo = sorted(t for t, r in recs.items() if not r["views60"] and not r["missing"])
    print(f"[wikipedia] {lang}: page views missing for {len(todo)} of {len(recs)}")
    filled = 0
    for i in range(0, len(todo), 50):
        batch = todo[i:i + 50]
        back = {t: t for t in batch}
        views: dict[str, int] = {}
        cont: dict = {}
        for _ in range(12):
            q = http.get_json(API.format(lang=lang), {"action": "query", "format": "json", "formatversion": "2",
                                                      "prop": "pageviews", "pvipdays": "60", "redirects": "1",
                                                      "titles": "|".join(batch), **cont})
            d = q.get("query", {})
            for m in d.get("normalized", []) + d.get("redirects", []):
                back[m["to"]] = back.get(m["from"], m["from"])
            for p in d.get("pages", []):
                if p.get("pageviews"):
                    views[back.get(p["title"], p["title"])] = sum(v for v in p["pageviews"].values() if v)
            cont = q.get("continue") or {}
            if not cont:
                break
        for t, v in views.items():
            if t in recs:
                cache.put(ns, t, {**recs[t], "views60": v})
                filled += 1
        cache.commit()
    print(f"[wikipedia] {lang}: filled {filled}")
    return filled
