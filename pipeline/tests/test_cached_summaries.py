import sys

from hn import summarize
from hn.cache import Cache

GOOD = {"title_zh": "鼓浪屿", "title_en": "Gulangyu", "summary_zh": "一座小岛。", "summary_en": "An island.",
        "why_zh": "", "year": 1902, "year_label": "1902 年", "era": "modern", "categories": ["architecture"],
        "score": 7, "score_reason": "", "coord_kind": "natural"}


def test_valid_summary():
    assert summarize.valid_summary(GOOD) is None
    assert summarize.valid_summary({**GOOD, "categories": ["food"]})
    assert summarize.valid_summary({**GOOD, "score": 11})
    assert summarize.valid_summary({k: v for k, v in GOOD.items() if k != "era"})


def test_all_cached_never_touches_the_api(tmp_path, monkeypatch):
    monkeypatch.setitem(sys.modules, "anthropic", None)  # importing it would fail
    cache = Cache(tmp_path / "c.sqlite")
    item = {"key": "Q1", "qid": "Q1", "label_zh": "鼓浪屿", "extract_zh": "鼓浪屿是厦门的一座岛。"}
    h = summarize.input_hash("m", summarize.model_input(item))
    cache.put("summary", h, GOOD)
    assert summarize.run_batches([item], cache, "m") == {"Q1": GOOD}
    other = {**item, "key": "Q2", "qid": "Q2"}
    assert summarize.run_batches([item, other], cache, "m", cached_only=True) == {"Q1": GOOD}
