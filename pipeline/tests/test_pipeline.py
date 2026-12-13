"""Offline end-to-end test: fake Wikidata/Wikipedia responses -> pack -> queries."""
import json
import sqlite3
import types
import zlib
from pathlib import Path

from hn import __main__ as cli
from hn import pack, summarize, wikidata
from hn.cache import Cache
from hn.cities import CITIES
from hn.coverage import nearby

CITY = CITIES["xiamen"]


def fake_bindings():
    rows = []
    base = (24.4475, 118.0640)  # 鼓浪屿附近
    for i in range(30):
        rows.append({
            "item": {"value": f"http://www.wikidata.org/entity/Q{1000 + i}"},
            "coord": {"value": f"Point({base[1] + i * 0.0006} {base[0] + i * 0.0004})"},
            "zhTitle": {"value": f"条目{i}"},
            "labelZh": {"value": f"地点{i}"},
            "year": {"value": str(1840 + i * 5)},
            "types": {"value": "Q16970" if i % 2 else ""},
        })
    # a shopping mall that must be dropped
    rows.append({"item": {"value": "http://www.wikidata.org/entity/Q9"},
                 "coord": {"value": "Point(118.065 24.448)"}, "zhTitle": {"value": "商场"},
                 "types": {"value": "Q11315"}})
    return rows


class FakeHttp:
    def get_json(self, url, params=None, **kw):
        if "sparql" in url:
            # only the tile with south-west corner (118.05, 24.40) returns data
            # (or the whole-city query, whose north-east corner is the bbox's)
            hit = "Point(118.050000 24.400000)" in params["query"] or "Point(118.250000 24.620000)" in params["query"]
            return {"results": {"bindings": fake_bindings() if hit else []}}
        if "wikidata.org/w/api.php" in url:
            by_q = {r["item"]["value"].rsplit("/", 1)[-1]: r for r in fake_bindings()}
            ents = {}
            for q in params["ids"].split("|"):
                r = by_q[q]
                claims = {"P31": [{"mainsnak": {"datavalue": {"value": {"id": t}}}}
                                  for t in r.get("types", {}).get("value", "").split(",") if t]}
                if "year" in r:
                    claims["P571"] = [{"mainsnak": {"datavalue": {"value": {"time": f"+{r['year']['value']}-01-01T00:00:00Z"}}}}]
                labels = {"zh": {"value": r["labelZh"]["value"]}} if "labelZh" in r else {}
                ents[q] = {"labels": labels, "claims": claims}
            return {"entities": ents}
        titles = params["titles"].split("|")
        return {"query": {"pages": [
            {"title": t, "extract": f"{t}是厦门鼓浪屿上的一处近代建筑，建于晚清，曾是外国领事馆，见证了厦门开埠的历史。" * 2,
             "fullurl": f"https://zh.wikipedia.org/wiki/{t}", "pageviews": {"2026-12-01": 100}} for t in titles]}}


def test_tiles_cover_bbox():
    ts = list(wikidata.tiles(CITY.bbox))
    assert ts[0][:2] == (24.40, 117.95)
    assert max(t[2] for t in ts) == 24.62 and max(t[3] for t in ts) == 118.25


def test_build_and_query(tmp_path, monkeypatch):
    monkeypatch.setattr(cli, "WORK", tmp_path / "work")
    monkeypatch.setattr(cli, "Http", lambda: FakeHttp())
    args = types.SimpleNamespace(cities=["xiamen"], model="claude-haiku-5-5", no_ai=True, yes=False,
                                 nrhp=None, wenbao=None, refresh=False, version="20261210",
                                 out=str(tmp_path / "packs"), bundle=str(tmp_path / "bundle"))
    cli.cmd_build(args)
    p = tmp_path / "packs" / "xiamen.sqlite"
    db = sqlite3.connect(p)
    n = db.execute("SELECT COUNT(*) FROM stories").fetchone()[0]
    assert n == 30, n  # mall dropped
    meta = dict(db.execute("SELECT key, value FROM meta"))
    assert meta["version"] == "20261210" and meta["count"] == "30"
    row = db.execute("SELECT title_zh, summary_zh, era, ai, license, url FROM stories WHERE key='Q1000'").fetchone()
    assert row[0] == "地点0" and row[2] == "modern" and row[3] == 0 and "CC BY-SA" in row[4]
    assert len(row[1]) <= 140
    # R*Tree query returns stories within radius only
    hits = nearby(db, 24.4475, 118.0640, 300)
    assert hits and all(d <= 300 for _, d, _ in hits)
    # compressed file round-trips through raw DEFLATE (what iOS decodes)
    raw = zlib.decompress((tmp_path / "packs" / "xiamen.sqlite.deflate").read_bytes(), -15)
    assert raw == p.read_bytes()
    man = json.loads((tmp_path / "packs" / "manifest.json").read_text())
    assert man["packs"][0]["city"] == "xiamen" and man["packs"][0]["count"] == 30
    assert (tmp_path / "bundle" / "xiamen.sqlite").exists()


def test_summary_cache_key_changes_with_input():
    a = summarize.model_input({"qid": "Q1", "extract_zh": "甲"})
    b = summarize.model_input({"qid": "Q1", "extract_zh": "乙"})
    assert summarize.input_hash("m", a) != summarize.input_hash("m", b)
    assert summarize.estimate_cost("claude-haiku-5-5", 50000) < 10


def test_fallback_sentence_trim():
    s = summarize.fallback({"extract_zh": "第一句。第二句。" + "很长" * 100, "year": 1906, "label_zh": "X"})
    assert s["summary_zh"].startswith("第一句。第二句。") and s["era"] == "modern"


def test_ai_row_marked():
    it = {"key": "Q1", "lat": 1, "lon": 2, "url_zh": "z", "url_en": "e", "year": 1900}
    s = {"title_zh": "t", "summary_zh": "s", "score": 7, "categories": ["military"], "model": "claude-haiku-5-5",
         "coord_kind": "event_site", "era": "modern", "year": 1900}
    r = pack.row_from_wiki(it, s)
    assert r["ai"] == 1 and r["url"] == "z" and r["url_alt"] == "e" and r["categories"] == "military"


def test_details_from_entity():
    ent = {"labels": {"zh-hans": {"value": "胡里山炮台"}, "en": {"value": "Hulishan Fortress"}},
           "claims": {"P31": [{"mainsnak": {"datavalue": {"value": {"id": "Q57821"}}}}],
                      "P571": [{"mainsnak": {"datavalue": {"value": {"time": "+1896-01-01T00:00:00Z"}}}}],
                      "P580": [{"mainsnak": {"datavalue": {"value": {"time": "+1894-00-00T00:00:00Z"}}}}],
                      "P1435": [{"mainsnak": {"datavalue": {"value": {"id": "Q1188219"}}}}]}}
    d = wikidata.details(ent)
    assert d["label_zh"] == "胡里山炮台" and d["year"] == 1894
    assert d["types"] == ["Q57821"] and d["heritage"] == ["Q1188219"] and d["nrhp"] is None


def test_coverage_samples_only_land():
    from hn import coverage
    land = [(24.46, 118.08)]  # one road; everything else is "sea"
    pts = coverage.sample_points(CITY, land, n=5, seed=1)
    assert len(pts) == 5
    assert all(coverage.haversine(la, lo, 24.46, 118.08) <= coverage.LAND_RADIUS_M for la, lo in pts)
    assert len(coverage.sample_points(CITY, None, n=5, seed=1)) == 5


def test_template_summary_not_marked_ai():
    assert pack.is_ai({"model": "claude-opus-5-5 (session)"}) == 1
    assert pack.is_ai({"model": "template from OSM tags (session)"}) == 0
    assert pack.is_ai({}) == 0


def test_year_filled_from_label():
    def fill(label, year=None, era=None):
        r = pack.fill_year({"year": year, "year_label": label, "era": era})
        return r["year"], r["era"]
    assert fill("1926") == (1926, "modern")
    assert fill("清光绪四年(1878年)") == (1878, "modern")
    assert fill("明洪武十三年(1380年)") == (1380, "mingqing")
    assert fill("1916~1921，1994加建两层") == (1916, "modern")  # the first year
    assert fill("1956年") == (1956, "contemporary")
    for label in ("", "清代", "20世纪40年代初", "唐咸通至乾符年间(874～879年)", "12345"):
        assert fill(label) == (None, None)
    assert fill("1982 年列入名录") == (None, None)  # a listing date, not the site's year
    assert fill("1926", year=1900, era="modern") == (1900, "modern")  # a known year stays
    assert fill("1845 年重修", era="mingqing") == (1845, "mingqing")  # a known era stays


def test_heritage_list_rows_have_english():
    en = pack.era_text_en
    assert en("1926年") == "1926" and en("1920年代") == "1920s" and en("1918年前") == "before 1918"
    assert en("1879~1948年") == "1879–1948" and en("20世纪40年代初") == "early 1940s"
    assert en("唐咸通至乾符年间(874～879年)") == "874–879" and en("清光绪四年(1878年)") == "1878"
    assert en("清代") == "Qing dynasty" and en("明末清初") == "late Ming to early Qing"
    assert en("") == "" and en(None) == ""
    r = pack.row_from_wenbao({"name": "汇丰银行大楼", "level": "市级文物保护单位", "era_text": "1923年",
                              "address": "中山东一路10～12号", "lat": 31.2, "lon": 121.5})
    assert r["summary_en"] == "Municipal-level protected heritage site (1923). Address: 中山东一路10～12号."
    assert r["title_en"] == ""  # the list has no English names


def test_translations_fill_only_empty_english():
    tr = {("xiamen/Q1", f): {"zh": f"{f}中", "en": f"{f} en"} for f in ("title", "summary", "why")}
    row = {"key": "Q1", "title_zh": "title中", "title_en": "Known", "summary_zh": "summary中", "summary_en": "",
           "why_zh": "why改过", "ai": 0}
    r = pack.add_english(row, "xiamen", tr)
    assert r["title_en"] == "Known" and r["summary_en"] == "summary en"
    assert r["why_en"] == ""  # its Chinese changed since it was translated
    assert r["en_ai"] == 1 and r["ai"] == 0
    other = pack.add_english(row, "shanghai", tr)
    assert other["summary_en"] == "" and other["en_ai"] == 0
    still_chinese = pack.add_english({**row, "title_en": "title中"}, "xiamen", tr)
    assert still_chinese["title_en"] == "title en"
