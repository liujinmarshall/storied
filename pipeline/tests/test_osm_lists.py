from hn import heritage_lists, osm, pack, summarize

RAW = {"elements": [
    {"type": "node", "id": 1, "lat": 24.4315, "lon": 118.1016,
     "tags": {"historic": "fort", "name": "胡里山炮台", "wikidata": "Q15903382"}},          # Wikidata duplicate
    {"type": "node", "id": 2, "lat": 24.4581, "lon": 118.0687,
     "tags": {"historic": "memorial", "name": "大清厦门一等邮局遗址", "phone": "123"}},       # new
    {"type": "way", "id": 3, "center": {"lat": 24.4600, "lon": 118.0800},
     "tags": {"historic": "yes", "name": "某处"}},                                          # bare historic=yes
    {"type": "node", "id": 4, "lat": 24.4522, "lon": 118.0618,
     "tags": {"historic": "yes", "name": "宫保第", "description": "林毅祖故居"}},             # yes + facts: kept
    {"type": "node", "id": 5, "lat": 24.4545, "lon": 118.0670,
     "tags": {"amenity": "place_of_worship", "name": "鼓浪屿天主堂"}},                       # same name nearby
    {"type": "node", "id": 6, "lat": 24.4582, "lon": 118.0688,
     "tags": {"historic": "memorial", "name": "大清厦门一等邮局遗址"}},                       # OSM repeat
    {"type": "node", "id": 7, "lat": 24.45, "lon": 118.07, "tags": {"historic": "boundary_stone", "name": "界石"}},
    {"type": "relation", "id": 8, "tags": {"historic": "castle", "name": "无坐标"}},
]}
ITEMS = [
    {"qid": "Q15903382", "lat": 24.4316, "lon": 118.1015, "label_zh": "胡里山炮台"},
    {"qid": "Q10567351", "lat": 24.4544, "lon": 118.0671, "label_zh": "鼓浪屿天主堂"},
]


def test_parse_uses_centers_and_keeps_fact_tags():
    feats = osm.parse(RAW)
    assert len(feats) == 7  # the relation without a center is dropped
    way = next(f for f in feats if f["osm_type"] == "way")
    assert (way["lat"], way["lon"]) == (24.46, 118.08)
    assert "phone" not in feats[1]["tags"]


def test_dedupe_drops_junk_wikidata_and_name_matches():
    new = osm.dedupe(osm.parse(RAW), ITEMS)
    assert [f["osm_id"] for f in new] == [2, 4]


def test_osm_item_and_row():
    f = osm.dedupe(osm.parse(RAW), ITEMS)[0]
    it = osm.to_item(f)
    assert it["key"] == "osm:node/2" and it["url"] == "https://www.openstreetmap.org/node/2"
    assert "openstreetmap_tags" in summarize.model_input(it)
    assert pack.row_from_item(it, None) is None  # a bare name is not a story
    s = {"title_zh": "大清厦门一等邮局遗址", "title_en": "", "summary_zh": "清代邮局遗址。", "summary_en": "",
         "why_zh": "", "year": None, "year_label": "", "era": "mingqing", "categories": ["architecture"],
         "score": 3, "score_reason": "", "coord_kind": "building", "model": "m"}
    row = pack.row_from_item(it, s)
    assert row["source"] == "osm" and row["license"] == "ODbL 1.0" and "OpenStreetMap" in row["attribution"]
    assert row["ai"] == 1 and row["score"] == 3.0


def test_wiki_hash_unchanged_by_optional_fields():
    item = {"qid": "Q1", "label_zh": "甲", "extract_zh": "乙"}
    assert "openstreetmap_tags" not in summarize.model_input(item)
    assert "heritage_list_entry" not in summarize.model_input(item)


WIKI = """== 全国重点文物保护单位 ==
{| class="wikitable"
!名称
!年代
!地址
!坐标
|-
! colspan="4" |第一批
|-
|[[胡里山炮台]]<ref>x</ref>
|清
|思明区曾厝垵路2号
|{{coord|24|25|53|N|118|6|5|E}}
|}
== 厦门市文物保护单位 ==
{| class="wikitable"
! 名称 !! 年代 !! 地址 !! 坐标
|-
| [[郑成功读书处|郑成功读书处（太平岩）]] || 明末清初 || 思明区万石植物园内 ||
|}
"""


def test_heritage_list_parse_levels_and_coords():
    rows = heritage_lists.parse_page(heritage_lists._single_heads(WIKI), None, None)
    assert [r["名称"] for r in rows] == ["胡里山炮台", "郑成功读书处（太平岩）"]
    assert rows[0]["级别"] == "全国重点文物保护单位" and rows[1]["级别"] == "市级文物保护单位"
    assert abs(rows[0]["lat"] - 24.4314) < 1e-3 and abs(rows[0]["lon"] - 118.1014) < 1e-3
    assert rows[1]["条目"] == "郑成功读书处" and rows[1]["lat"] == ""


def test_wenbao_item_scores_by_level():
    w = {"name": "某古井", "level": "市级文物保护单位", "era_text": "清", "address": "思明区", "lat": 24.45, "lon": 118.08}
    row = pack.row_from_item(pack.wenbao_item(w), None)
    assert row["score"] == 3.0 and row["summary_zh"].startswith("市级文物保护单位，清。") and row["ai"] == 0
