"""Command line.

  python -m hn build bayarea xiamen shanghai [--model claude-haiku-5-5] [--no-ai] [--yes]
                    [--nrhp nrhp.csv] [--wenbao wenbao.csv] [--out ../packs] [--bundle DIR]
  python -m hn compare xiamen --n 200          # 同一批条目跑 Opus 5.5 和 Haiku 5.5，导出对比表
  python -m hn coverage [cities...]            # 覆盖率检查
  python -m hn review xiamen --n 100           # 导出 100 条人工抽检 / 打分表
  python -m hn export-todo xiamen --n 1500     # 还没有摘要的条目（高分在前）→ work/todo_xiamen.jsonl
  python -m hn repack xiamen                   # 用现有城市包重写一遍（套用 translations/en.jsonl），不联网
  python -m hn import-summaries file.jsonl     # 把写好的摘要放进缓存；build --cached-only 不调 API
"""
from __future__ import annotations

import argparse
import csv
import json
import random
import sqlite3
from datetime import date
from pathlib import Path

from . import gcj, coverage, heritage_lists, osm, pack, rules, sources, summarize, wikidata, wikipedia
from .cache import Cache
from .cities import CITIES
from .http import Http

ROOT = Path(__file__).resolve().parent.parent
WORK = ROOT / "work"


def gather(city, http: Http, cache: Cache, args) -> tuple[list[dict], list[dict], list[dict]]:
    """Returns (wiki items kept, nrhp-only rows, wenbao-only rows)."""
    items = wikidata.collect(city, http, cache, refresh=getattr(args, "refresh", False))
    if city.country == "JP":
        items.update(wikidata.collect_ja(city, http, cache))
    ja = wikipedia.fetch_intros("ja", sorted({i["ja_title"] for i in items.values() if i.get("ja_title")}), http,
                                cache) if city.country == "JP" else {}
    en = wikipedia.fetch_intros("en", sorted({i["en_title"] for i in items.values() if i["en_title"]}), http, cache)
    zh = wikipedia.fetch_intros("zh", sorted({i["zh_title"] for i in items.values() if i["zh_title"]}), http, cache)
    cache.commit()
    kept, why = [], {}
    for it in items.values():
        it["key"] = it["qid"]
        e = en.get(it["en_title"]) if it["en_title"] else None
        z = zh.get(it["zh_title"]) if it["zh_title"] else None
        it["extract_en"], it["url_en"], it["views_en"] = (e["extract"], e["url"], e["views60"]) if e else ("", None, 0)
        it["extract_zh"], it["url_zh"], it["views_zh"] = (z["extract"], z["url"], z["views60"]) if z else ("", None, 0)
        if j := ja.get(it.get("ja_title")):
            it["extract_ja"], it["url_ja"], it["views_ja"] = j["extract"], j["url"], j["views60"]
        ok, reason = rules.keep(it)
        if not ok:
            why[reason] = why.get(reason, 0) + 1
            continue
        it["hint_categories"] = rules.hint_categories(it["types"])
        it["prior"] = rules.prior_score(it)
        kept.append(it)
    if n := gcj.fix(kept, city.id):
        print(f"[gcj] {city.id}: {n} Wikidata positions corrected")
    print(f"[rules] {city.id}: kept {len(kept)}, dropped {why}")

    nrhp_rows, wenbao_rows = [], []
    if args.nrhp and city.country == "US":
        have = {str(i["nrhp"]).lstrip("0") for i in kept if i.get("nrhp")}
        for n in sources.load_nrhp(Path(args.nrhp), city.bbox):
            if n["ref"] and n["ref"] in have:
                continue
            nrhp_rows.append(pack.row_from_nrhp(n))

    osm_feats: list[dict] = []
    if getattr(args, "osm", False):
        osm_feats = osm.fetch(city, http, cache)
        new = osm.dedupe(osm_feats, kept)
        print(f"[osm] {city.id}: {len(new)} new after dropping junk and Wikidata duplicates")
        kept += [osm.to_item(f) for f in new]

    if args.wenbao and city.country == "CN":
        wiki_coords = _article_coords(kept, args, http, cache)

        def locate(rec):
            nm = osm.norm(rec["name"])
            bare = nm.removeprefix("鼓浪屿")
            for i in kept:  # an existing story with this name or article: use its position
                ns = osm.names(i)
                if (rec.get("article") and rec["article"] in (i.get("zh_title"), i.get("label_zh"))) \
                        or nm in ns or (len(bare) >= 3 and bare in ns):
                    return i["lat"], i["lon"], "story"
            if rec.get("article") and rec["article"] in wiki_coords:
                return (*wiki_coords[rec["article"]], "wikipedia")
            for f in osm_feats:
                if nm and nm in {osm.norm(f["tags"].get("name")), osm.norm(f["tags"].get("name:zh"))}:
                    return f["lat"], f["lon"], "osm"
            return None

        added = 0
        for w in sources.load_wenbao(Path(args.wenbao), city.name_zh, city.bbox, http, cache, locate=locate):
            nm = osm.norm(w["name"])
            art = w.get("article")
            bare = nm.removeprefix("鼓浪屿")
            match = [i for i in kept if (art and art in (i.get("zh_title"), i.get("label_zh")))
                     or nm in osm.names(i) or (len(bare) >= 3 and bare in osm.names(i))
                     or (pack.haversine(w["lat"], w["lon"], i["lat"], i["lon"]) < 150
                         and len(nm) >= 3 and nm[:3] in osm.norm(i.get("label_zh") or ""))]
            if match:
                for i in match:  # already a story: remember the listing, raise its prior
                    i["heritage_level"] = w["level"]
                    i["prior"] = max(i.get("prior", 0), pack.LEVEL_SCORE.get(w["level"], 3.0))
                continue
            kept.append(pack.wenbao_item(w))
            added += 1
        print(f"[wenbao] {added} list sites added as new stories")
        gcj.fix(kept, city.id)
    return kept, nrhp_rows, wenbao_rows


def _article_coords(items, args, http: Http, cache: Cache) -> dict[str, tuple[float, float]]:
    """Coordinates of the zh.wikipedia articles the heritage list links to,
    from the article's own coordinates (prop=coordinates), cached."""
    import csv as _csv
    titles = []
    with open(args.wenbao, newline="", encoding="utf-8-sig") as f:
        for row in _csv.DictReader(f):
            if row.get("条目") and not row.get("lat"):
                titles.append(row["条目"])
    out: dict[str, tuple[float, float]] = {}
    todo = []
    for t in sorted(set(titles)):
        hit = cache.get("zh_coord", t)
        if hit is None:
            todo.append(t)
        elif hit:
            out[t] = tuple(hit)
    for i in range(0, len(todo), 50):
        batch = todo[i:i + 50]
        d = http.get_json("https://zh.wikipedia.org/w/api.php", {
            "action": "query", "prop": "coordinates", "titles": "|".join(batch), "redirects": 1,
            "format": "json", "formatversion": 2})
        back = {t: t for t in batch}
        for r in d["query"].get("normalized", []) + d["query"].get("redirects", []):
            back[r["to"]] = back.get(r["from"], r["from"])
        found = {}
        for p in d["query"]["pages"]:
            c = (p.get("coordinates") or [None])[0]
            if c:
                found[back.get(p["title"], p["title"])] = (c["lat"], c["lon"])
        for t in batch:
            cache.put("zh_coord", t, list(found[t]) if t in found else [])
            if t in found:
                out[t] = found[t]
        cache.commit()
    # Articles without coordinates on Wikipedia: try their Wikidata item (P625).
    left = sorted({t for t in titles if t not in out and cache.get("wd_coord", t) is None})
    for i in range(0, len(left), 50):
        batch = left[i:i + 50]
        d = http.get_json("https://www.wikidata.org/w/api.php", {
            "action": "wbgetentities", "sites": "zhwiki", "titles": "|".join(batch), "props": "claims|sitelinks",
            "sitefilter": "zhwiki", "normalize": 1, "format": "json"})
        got = {}
        for ent in d.get("entities", {}).values():
            t = ((ent.get("sitelinks") or {}).get("zhwiki") or {}).get("title")
            for c in (ent.get("claims") or {}).get("P625", []):
                v = (c.get("mainsnak", {}).get("datavalue") or {}).get("value")
                if t and v:
                    got[t] = (v["latitude"], v["longitude"])
                    break
        for t in batch:
            cache.put("wd_coord", t, list(got[t]) if t in got else [])
        cache.commit()
    for t in sorted(set(titles)):
        hit = cache.get("wd_coord", t)
        if t not in out and hit:
            out[t] = tuple(hit)
    print(f"[wenbao] {len(out)} list entries located from their Wikipedia articles or Wikidata items")
    return out


def cmd_build(args):
    http, cache = Http(), Cache(WORK / "cache.sqlite")
    out = Path(args.out).resolve()
    version = args.version or date.today().strftime("%Y%m%d")
    for cid in args.cities:
        city = CITIES[cid]
        kept, nrhp_rows, wenbao_rows = gather(city, http, cache, args)
        if args.no_ai:
            sums = {}
        elif args.cached_only:
            sums = summarize.run_batches(kept, cache, args.model, cached_only=True)
        else:
            cost = summarize.estimate_cost(args.model, len(kept))
            print(f"[summarize] {len(kept)} stories with {args.model}: at most about ${cost:.2f} "
                  f"(batch price; cached ones are free)")
            if not args.yes:
                raise SystemExit("Add --yes to send them, or --no-ai to build with plain Wikipedia leads.")
            sums = summarize.run_batches(kept, cache, args.model)
        rows = [r for it in kept if (r := pack.row_from_item(it, sums.get(it["key"]))) is not None]
        by = {}
        for r in rows:
            by[r["source"]] = by.get(r["source"], 0) + 1
        print(f"[pack] rows by source {by}")
        rows += nrhp_rows + wenbao_rows
        path = pack.write_pack(rows, city, out, version)
        count = sqlite3.connect(path).execute("SELECT COUNT(*) FROM stories").fetchone()[0]
        pack.compress_and_manifest(path, city, version, count)
        coverage.check(path, city)
        if args.bundle:
            b = Path(args.bundle)
            b.mkdir(parents=True, exist_ok=True)
            (b / path.name).write_bytes(path.read_bytes())
            print(f"[pack] copied into app bundle folder {b}")


def cmd_repack(args):
    """Rewrites packs from their own rows, picking up year labels and
    translations, without gathering anything again."""
    out = Path(args.out).resolve()
    version = args.version or date.today().strftime("%Y%m%d")
    for cid in args.cities:
        city = CITIES[cid]
        rows = pack.read_rows(out / f"{cid}.sqlite")
        if n := gcj.fix(rows, cid):
            rows, dropped = gcj.drop_twins(rows, cid)
            print(f"[gcj] {cid}: {n} positions corrected, {dropped} OpenStreetMap doubles dropped")
        path = pack.write_pack(rows, city, out, version)
        pack.compress_and_manifest(path, city, version, len(rows))


def cmd_gcj(args):
    """Finds the GCJ-02 positions of mainland packs and lists them in data/gcj02.csv."""
    http, cache = Http(), Cache(WORK / "cache.sqlite")
    for cid in args.cities:
        rows = [r for r in pack.read_rows(Path(args.out).resolve() / f"{cid}.sqlite") if r["source"] != "osm"]
        found, stats = gcj.find(rows, CITIES[cid], gcj.fetch_refs(CITIES[cid].bbox, WORK / f"osm_names_{cid}.json"), http, cache)
        gcj.save(found)
        print(f"[gcj] {cid}: {len(rows)} positions, {len(found)} in GCJ-02; {stats}")


def cmd_export_todo(args):
    """Writes the stories still without a cached summary for --model, highest
    prior score first, as JSONL: {key, hash, input}. Someone (or a Claude
    session) writes the summaries and feeds them back with import-summaries."""
    http, cache = Http(), Cache(WORK / "cache.sqlite")
    city = CITIES[args.city]
    kept, _, _ = gather(city, http, cache, args)
    kept.sort(key=lambda it: (-it.get("prior", 0), -(it.get("views_zh", 0) + it.get("views_en", 0)), it["key"]))
    _, todo = summarize.cached_summaries(kept, cache, args.model)
    todo = todo[: args.n] if args.n else todo
    path = Path(args.file) if args.file else WORK / f"todo_{city.id}.jsonl"
    with open(path, "w", encoding="utf-8") as f:
        for key, h, inp in todo:
            f.write(json.dumps({"key": key, "hash": h, "input": inp}, ensure_ascii=False) + "\n")
    print(f"[todo] {len(todo)} stories without a {args.model} summary → {path}")


def cmd_import_summaries(args):
    """Reads JSONL lines {hash, summary: {...SCHEMA fields}} (key optional) and
    caches each valid summary under that hash, so build uses it."""
    cache = Cache(WORK / "cache.sqlite")
    ok, bad = 0, 0
    for n, line in enumerate(Path(args.file).read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        row = json.loads(line)
        d = dict(row["summary"])
        d.pop("model", None)
        problem = summarize.valid_summary(d)
        if problem:
            bad += 1
            print(f"  line {n} ({row.get('key')}): {problem}")
            continue
        d["model"] = args.label or args.model
        cache.put("summary", row["hash"], d)
        ok += 1
    cache.commit()
    print(f"[import] {ok} summaries cached, {bad} rejected")


def cmd_heritage_lists(args):
    city = CITIES[args.city]
    path = Path(args.file) if args.file else WORK / f"wenbao_{city.id}.csv"
    heritage_lists.build_csv(city, Http(), Cache(WORK / "cache.sqlite"), path)


def cmd_coverage(args):
    out = Path(args.out).resolve()
    for cid in args.cities or list(CITIES):
        p = out / f"{cid}.sqlite"
        if p.exists():
            coverage.check(p, CITIES[cid])
        else:
            print(f"[coverage] {cid}: no pack at {p}")


def cmd_compare(args):
    http, cache = Http(), Cache(WORK / "cache.sqlite")
    city = CITIES[args.city]
    kept, _, _ = gather(city, http, cache, args)
    rnd = random.Random(1)
    sample = rnd.sample(kept, min(args.n, len(kept)))
    models = args.models.split(",")
    total = sum(summarize.estimate_cost(m, len(sample)) for m in models)
    print(f"[compare] {len(sample)} stories × {models}: about ${total:.2f}")
    if not args.yes:
        raise SystemExit("Add --yes to run it.")
    res = {m: summarize.run_batches(sample, cache, m) for m in models}
    path = WORK / f"compare_{city.id}.csv"
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["key", "原文导言"] + [f"{m} {c}" for m in models for c in ("标题", "摘要", "分数", "理由")])
        for it in sample:
            row = [it["key"], (it.get("extract_zh") or it.get("extract_en") or "")[:400]]
            for m in models:
                s = res[m].get(it["key"]) or {}
                row += [s.get("title_zh"), s.get("summary_zh"), s.get("score"), s.get("score_reason")]
            w.writerow(row)
    print(f"[compare] wrote {path}")


def cmd_review(args):
    p = Path(args.out).resolve() / f"{args.city}.sqlite"
    db = sqlite3.connect(p)
    rows = db.execute("SELECT key, title_zh, summary_zh, year_label, categories, score, lat, lon, url "
                      "FROM stories").fetchall()
    sample = random.Random(2).sample(rows, min(args.n, len(rows)))
    path = WORK / f"review_{args.city}.csv"
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["key", "标题", "摘要", "年份", "类别", "模型分数", "地图", "原文",
                    "你的分数(1-10)", "事实错误(是/否)", "位置偏差超200米(是/否)", "备注"])
        for k, t, s, y, c, sc, la, lo, u in sample:
            w.writerow([k, t, s, y, c, sc, f"https://www.openstreetmap.org/?mlat={la}&mlon={lo}#map=17/{la}/{lo}",
                        u, "", "", "", ""])
    print(f"[review] wrote {path}")


def main():
    ap = argparse.ArgumentParser(prog="hn")
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("cities", nargs="+", choices=list(CITIES))
    b.add_argument("--model", default="claude-opus-5-5")
    b.add_argument("--no-ai", action="store_true")
    b.add_argument("--yes", action="store_true")
    b.add_argument("--cached-only", action="store_true",
                   help="use cached summaries for --model, plain leads for the rest; never calls the API")
    b.add_argument("--osm", action="store_true", help="add OpenStreetMap historic sites (ODbL)")
    b.add_argument("--nrhp")
    b.add_argument("--wenbao")
    b.add_argument("--refresh", action="store_true", help="re-query Wikidata tiles")
    b.add_argument("--version")
    b.add_argument("--out", default=str(ROOT.parent / "packs"))
    b.add_argument("--bundle", help="also copy the .sqlite into this folder (the app's BundledPacks)")
    b.set_defaults(fn=cmd_build)
    p = sub.add_parser("repack", help="rewrite packs from their own rows, offline")
    p.add_argument("cities", nargs="+", choices=list(CITIES))
    p.add_argument("--version")
    p.add_argument("--out", default=str(ROOT.parent / "packs"))
    p.set_defaults(fn=cmd_repack)
    g = sub.add_parser("gcj", help="find GCJ-02 positions in mainland packs and list them in data/gcj02.csv")
    g.add_argument("cities", nargs="+", choices=list(gcj.MAINLAND))
    g.add_argument("--out", default=str(ROOT.parent / "packs"))
    g.set_defaults(fn=cmd_gcj)
    c = sub.add_parser("coverage")
    c.add_argument("cities", nargs="*")
    c.add_argument("--out", default=str(ROOT.parent / "packs"))
    c.set_defaults(fn=cmd_coverage)
    m = sub.add_parser("compare")
    m.add_argument("city", choices=list(CITIES))
    m.add_argument("--n", type=int, default=200)
    m.add_argument("--models", default="claude-opus-5-5,claude-haiku-5-5")
    m.add_argument("--yes", action="store_true")
    m.add_argument("--nrhp")
    m.add_argument("--wenbao")
    m.set_defaults(fn=cmd_compare)
    t = sub.add_parser("export-todo")
    t.add_argument("city", choices=list(CITIES))
    t.add_argument("--model", default="claude-opus-5-5")
    t.add_argument("--n", type=int, default=0, help="at most this many (highest prior first); 0 = all")
    t.add_argument("--file")
    t.add_argument("--osm", action="store_true")
    t.add_argument("--nrhp")
    t.add_argument("--wenbao")
    t.set_defaults(fn=cmd_export_todo)
    i = sub.add_parser("import-summaries")
    i.add_argument("file")
    i.add_argument("--model", default="claude-opus-5-5", help="the model the hashes were computed for")
    i.add_argument("--label", help="what to store in the summary's model field")
    i.set_defaults(fn=cmd_import_summaries)
    h = sub.add_parser("heritage-lists", help="write the city's heritage-list CSV from zh.wikipedia list pages")
    h.add_argument("city", choices=list(CITIES))
    h.add_argument("--file")
    h.set_defaults(fn=cmd_heritage_lists)
    r = sub.add_parser("review")
    r.add_argument("city", choices=list(CITIES))
    r.add_argument("--n", type=int, default=100)
    r.add_argument("--out", default=str(ROOT.parent / "packs"))
    r.set_defaults(fn=cmd_review)
    args = ap.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
