"""Step 4: Claude writes the Chinese/English summary, picks era/categories,
scores interest 1-10 and says what the coordinate points at.

Runs once per story through the Message Batches API (half price), results
cached by a hash of the input so monthly rebuilds only pay for new or changed
entries. The app never calls a model.
"""
from __future__ import annotations

import hashlib
import json
import re
import time

from .cache import Cache
from .model import CATEGORIES, COORD_KINDS, ERAS, era_for_year

SYSTEM = """你为一个叫“附近的历史”的 iOS App 写地点故事卡片。用户站在这个坐标附近，想知道这里发生过什么、谁在这里生活过。

只使用输入里给出的事实，不要补充任何输入里没有的信息、数字或年份。如果输入不足以写出可靠的摘要，就写得短一些，并给低分。

字段要求：
- title_zh：简体中文标题。有通行中文译名就用，没有就意译或音译，后面可不加原文。
- title_en：英文标题。
- summary_zh：两三句通俗中文，不超过 120 字，讲清楚这里是什么、发生过什么、为什么重要。不要写“位于……”这样的空话开头。
- summary_en：同样内容的英文，长度相当。
- why_zh：一句话说明为什么值得停下来看，不超过 40 字。
- year：最能代表这条故事的关键年份（整数，公元前用负数）；输入里没有就给 null。
- year_label：关键年份的中文说明，比如“1906 年地震”“1931 年建成”；没有就给空字符串。
- era：ancient（1368 年以前）、mingqing（1368–1839）、modern（1840–1949）、contemporary（1950 年以后），按故事的主要年代；无法判断给 null。
- categories：从 event（事件）、person（人物）、architecture（建筑与遗址）、military（战争与军事）、aviation（航空与交通）、geology（地质与自然）中选一到三个。
- score：1 到 10 的有趣程度，面向一个喜欢中国史、军事史、航空、地方史与地质的普通读者。一般的写字楼、学校、商店 1–3；有点故事的地方 4–6；有名的事件、人物或独特地质 7–8；全国乃至世界级的 9–10。
- score_reason：一句话中文理由。
- coord_kind：坐标指的是什么：event_site（事件发生地）、building（建筑本身）、monument（纪念碑或牌子）、birthplace（出生地或故居）、natural（自然地物）、city（只是所在城市或大片区域，不是具体地点）。"""

SCHEMA = {
    "type": "object",
    "properties": {
        "title_zh": {"type": "string"},
        "title_en": {"type": "string"},
        "summary_zh": {"type": "string"},
        "summary_en": {"type": "string"},
        "why_zh": {"type": "string"},
        "year": {"anyOf": [{"type": "integer"}, {"type": "null"}]},
        "year_label": {"type": "string"},
        "era": {"anyOf": [{"type": "string", "enum": ERAS}, {"type": "null"}]},
        "categories": {"type": "array", "items": {"type": "string", "enum": CATEGORIES}},
        "score": {"type": "integer"},
        "score_reason": {"type": "string"},
        "coord_kind": {"type": "string", "enum": COORD_KINDS},
    },
    "required": ["title_zh", "title_en", "summary_zh", "summary_en", "why_zh", "year", "year_label",
                 "era", "categories", "score", "score_reason", "coord_kind"],
    "additionalProperties": False,
}

# Per-1M-token prices (input, output) for the cost estimate; batch is half.
PRICES = {"claude-opus-5-5": (4.0, 20.0), "claude-sonnet-5-5": (2.0, 10.0), "claude-haiku-5-5": (0.10, 0.50)}


def model_input(item: dict) -> dict:
    """What the model sees. Leads are capped at 2,500 characters each; that is
    the whole lead section for nearly every article. OSM and heritage-list
    entries add their tags or list row; nothing else is known about them."""
    inp = {
        "wikidata": item.get("qid"),
        "名称": item.get("label_zh") or item.get("zh_title"),
        "name": item.get("label_en") or item.get("en_title"),
        "zh_wikipedia_lead": (item.get("extract_zh") or "")[:2500],
        "en_wikipedia_lead": (item.get("extract_en") or "")[:2500],
        "wikidata_year": item.get("year"),
        "wikidata_types": item.get("types", [])[:8],
        "heritage_listed": bool(item.get("heritage") or item.get("nrhp")),
    }
    if item.get("extract_ja"):
        inp["ja_wikipedia_lead"] = item["extract_ja"][:2500]
    if item.get("osm_tags"):
        inp["openstreetmap_tags"] = item["osm_tags"]
    if item.get("heritage_list"):
        inp["heritage_list_entry"] = item["heritage_list"]
    return inp


def input_hash(model: str, inp: dict) -> str:
    raw = model + "\n" + SYSTEM + "\n" + json.dumps(inp, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(raw.encode()).hexdigest()[:20]


def estimate_cost(model: str, n: int, tok_in=1500, tok_out=400) -> float:
    pi, po = PRICES.get(model, (4.0, 20.0))
    return n * (tok_in * pi + tok_out * po) / 1e6 / 2  # batch = 50%


def _valid(d: dict) -> bool:
    try:
        return (isinstance(d["summary_zh"], str) and d["summary_zh"].strip() != ""
                and 1 <= int(d["score"]) <= 10 and d["coord_kind"] in COORD_KINDS)
    except (KeyError, TypeError, ValueError):
        return False


def cached_summaries(items: list[dict], cache: Cache, model: str) -> tuple[dict[str, dict], list[tuple[str, str, dict]]]:
    """Splits items into ({key: cached summary}, [(key, hash, model input)] still to write)."""
    results: dict[str, dict] = {}
    todo: list[tuple[str, str, dict]] = []
    for it in items:
        inp = model_input(it)
        h = input_hash(model, inp)
        hit = cache.get("summary", h)
        if hit is not None:
            results[it["key"]] = hit
        else:
            todo.append((it["key"], h, inp))
    return results, todo


def valid_summary(d: dict) -> str | None:
    """None when d matches SCHEMA (as far as the pack needs), else the problem."""
    if not isinstance(d, dict):
        return "not an object"
    missing = [k for k in SCHEMA["required"] if k not in d]
    if missing:
        return f"missing {missing}"
    extra = [k for k in d if k not in SCHEMA["properties"] and k != "model"]
    if extra:
        return f"unexpected {extra}"
    if not _valid(d):
        return "empty summary_zh, score outside 1-10 or bad coord_kind"
    if d["era"] is not None and d["era"] not in ERAS:
        return f"bad era {d['era']}"
    if not d["categories"] or any(c not in CATEGORIES for c in d["categories"]):
        return f"bad categories {d['categories']}"
    if d["year"] is not None and not isinstance(d["year"], int):
        return "year must be an integer or null"
    if len(d["summary_zh"]) > 140:
        return f"summary_zh is {len(d['summary_zh'])} characters"
    return None


def run_batches(items: list[dict], cache: Cache, model: str, *, chunk: int = 10000, poll: int = 60,
                cached_only: bool = False) -> dict[str, dict]:
    """Returns {item key: summary dict} for every item (from cache or new).
    With cached_only, or when everything is cached, the API is never touched."""
    results, todo = cached_summaries(items, cache, model)
    if cached_only:
        print(f"[summarize] {len(results)} cached, {len(todo)} left on the plain lead (cached only)")
        return results
    print(f"[summarize] {len(results)} cached, {len(todo)} to send to {model}")
    if not todo:
        return results

    import anthropic
    from anthropic.types.message_create_params import MessageCreateParamsNonStreaming
    from anthropic.types.messages.batch_create_params import Request

    client = anthropic.Anthropic()

    for start in range(0, len(todo), chunk):
        part = todo[start:start + chunk]
        by_id = {f"s{n}": (key, h) for n, (key, h, _) in enumerate(part)}
        reqs = [
            Request(
                custom_id=f"s{n}",
                params=MessageCreateParamsNonStreaming(
                    model=model,
                    max_tokens=4000,
                    system=SYSTEM,
                    output_config={"effort": "low", "format": {"type": "json_schema", "schema": SCHEMA}},
                    messages=[{"role": "user", "content": json.dumps(inp, ensure_ascii=False)}],
                ),
            )
            for n, (_, _, inp) in enumerate(part)
        ]
        batch = client.messages.batches.create(requests=reqs)
        print(f"[summarize] batch {batch.id}: {len(reqs)} requests")
        while True:
            batch = client.messages.batches.retrieve(batch.id)
            if batch.processing_status == "ended":
                break
            c = batch.request_counts
            print(f"  processing={c.processing} succeeded={c.succeeded} errored={c.errored}")
            time.sleep(poll)
        failed = 0
        for r in client.messages.batches.results(batch.id):
            key, h = by_id[r.custom_id]
            if r.result.type != "succeeded":
                failed += 1
                continue
            msg = r.result.message
            if msg.stop_reason not in ("end_turn", "stop_sequence"):
                failed += 1
                continue
            text = next((b.text for b in msg.content if b.type == "text"), "")
            try:
                d = json.loads(text)
            except json.JSONDecodeError:
                failed += 1
                continue
            if not _valid(d):
                failed += 1
                continue
            d["model"] = model
            cache.put("summary", h, d)
            results[key] = d
        cache.commit()
        print(f"[summarize] batch done, {failed} failed (they fall back to the plain lead; rerun to retry)")
    return results


_SENT = re.compile(r"(?<=[。！？!?])|(?<=\.)\s+")


def fallback(item: dict) -> dict:
    """No-AI card: first sentences of the lead, heuristic score. Marked ai=0 in
    the pack so the app does not show the “AI 摘要” label."""
    def first(text: str, limit: int) -> str:
        out = ""
        for s in _SENT.split(text or ""):
            if not s or not s.strip():
                continue
            if len(out) + len(s) > limit and out:
                break
            out += s if out.endswith(("。", "！", "？")) or not out else " " + s
        return out.strip()[: limit + 20]

    zh = first(item.get("extract_zh", ""), 120)
    en = first(item.get("extract_en", ""), 300)
    year = item.get("year")
    return {
        "title_zh": item.get("label_zh") or item.get("zh_title") or item.get("label_en") or item.get("en_title") or "",
        "title_en": item.get("label_en") or item.get("en_title") or "",
        "summary_zh": zh or en,
        "summary_en": en,
        "why_zh": "",
        "year": year,
        "year_label": f"{year} 年" if year else "",
        "era": era_for_year(year),
        "categories": item.get("hint_categories") or ["architecture"],
        "score": item.get("prior", 3),
        "score_reason": "",
        "coord_kind": "building",
        "model": None,
    }
