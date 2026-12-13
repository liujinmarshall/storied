"""Extra source: the officially announced heritage lists (全国重点 / 省级 / 市级 /
区级文物保护单位) for a city, read from the zh.wikipedia list pages that
transcribe them, and written to the --wenbao CSV shape:

  名称,时代,地址,城市,lat,lon,级别,类别,来源

Coordinates come from the pages' {{coord}} templates where present; the rest
are geocoded later (OSM name match, then Nominatim), never 高德/百度.
"""
from __future__ import annotations

import csv
import re
from pathlib import Path

from .cache import Cache
from .http import Http

API = "https://zh.wikipedia.org/w/api.php"

LEVELS = ["全国重点文物保护单位", "省级文物保护单位", "市级文物保护单位", "上海市优秀历史建筑", "区级文物保护单位"]

# (page title, level for the whole page or None to read it from section
# headings, text an address must contain or None)
PAGES = {
    "xiamen": [
        ("福建省境内的全国重点文物保护单位列表", "全国重点文物保护单位", "厦门"),
        ("厦门市境内的福建省文物保护单位列表", "省级文物保护单位", None),
        ("厦门市文物保护单位", "市级文物保护单位", None),
        ("思明区各级文物保护单位列表", None, None),
        ("湖里区各级文物保护单位列表", None, None),
        ("海沧区各级文物保护单位列表", None, None),
        ("集美区各级文物保护单位列表", None, None),
        ("同安区各级文物保护单位列表", None, None),
        ("翔安区各级文物保护单位列表", None, None),
    ],
    # District pages named "X区文物保护单位" list district-level sites unless a
    # heading says otherwise ("区级:" prefix = the page's default level).
    "shanghai": [
        ("上海市境内的全国重点文物保护单位列表", "全国重点文物保护单位", None),
        ("上海市文物保护单位", "市级文物保护单位", None),
        ("黄浦区各级文物保护单位列表", None, None),
        ("上海市优秀历史建筑", "上海市优秀历史建筑", None),
    ] + [(f"{d}文物保护单位", "区级:", None) for d in (
        "黄浦区", "静安区", "徐汇区", "长宁区", "虹口区", "杨浦区", "闵行区", "浦东新区", "宝山区",
        "嘉定区", "松江区", "青浦区", "金山区", "奉贤区", "崇明区")] + [("普陀区文物保护单位 (上海市)", "区级:", None)],
    "nanjing": [
        ("江苏省境内的全国重点文物保护单位列表", "全国重点文物保护单位", "南京"),
        ("南京市境内的江苏省文物保护单位列表", "省级文物保护单位", None),
        ("南京市文物保护单位", "市级文物保护单位", None),
        ("南京市鼓楼区各级文物保护单位列表", None, None),
    ] + [(f"{d}各级文物保护单位列表", None, None) for d in (
        "玄武区", "秦淮区", "建邺区", "栖霞区", "雨花台区", "江宁区", "浦口区", "六合区")]
    + [("玄武区不可移动文物列表", None, None)],
    "beijing": [
        ("北京市境内的全国重点文物保护单位列表", "全国重点文物保护单位", None),
        ("北京市文物保护单位", "市级文物保护单位", None),
        ("第七批北京市文物保护单位", "市级文物保护单位", None),
        ("第八批北京市文物保护单位", "市级文物保护单位", None),
        ("北京优秀近现代建筑保护名录", "北京优秀近现代建筑", None),
    ] + [(f"{d}各级文物保护单位列表", None, None) for d in (
        "东城区", "西城区", "朝阳区", "海淀区", "丰台区", "石景山区", "房山区", "怀柔区")]
    + [(f"北京市{d}文物保护单位", "区级:", None) for d in (
        "东城区", "西城区", "崇文区", "宣武区", "朝阳区", "海淀区", "丰台区", "石景山区", "门头沟区",
        "房山区", "通州区", "顺义区", "昌平区", "大兴区", "延庆区")],
    "xian": [
        ("陕西省境内的全国重点文物保护单位列表", "全国重点文物保护单位", "西安"),
        ("陕西省境内的全国重点文物保护单位列表", "全国重点文物保护单位", "咸阳"),
        ("陕西省文物保护单位", "省级文物保护单位", None),
        ("西安市文物保护单位", "市级文物保护单位", None),
    ] + [(f"{d}各级文物保护单位列表", None, None) for d in (
        "西安市新城区", "碑林区", "莲湖区", "雁塔区", "西安市长安区", "临潼区", "灞桥区", "未央区")],
    "hangzhou": [
        ("浙江省境内的全国重点文物保护单位列表", "全国重点文物保护单位", "杭州"),
        ("浙江省文物保护单位", "省级文物保护单位", None),
        ("杭州市文物保护单位", "市级文物保护单位", None),
        ("杭州市各级文物保护单位列表", None, None),
    ],
    "suzhou": [
        ("江苏省境内的全国重点文物保护单位列表", "全国重点文物保护单位", "苏州"),
        ("苏州市境内的江苏省文物保护单位列表", "省级文物保护单位", None),
        ("苏州市文物保护单位", "市级文物保护单位", None),
    ] + [(f"{d}各级文物保护单位列表", None, None) for d in ("姑苏区", "虎丘区", "吴中区", "相城区", "吴江区")],
    "guangzhou": [
        ("广东省境内的全国重点文物保护单位列表", "全国重点文物保护单位", "广州"),
        ("广州市境内的广东省文物保护单位列表", "省级文物保护单位", None),
        ("广州市各级文物保护单位列表", None, None),
    ] + [(f"{d}各级文物保护单位列表", None, None) for d in (
        "越秀区", "荔湾区", "海珠区", "天河区", "黄埔区", "番禺区", "花都区")]
    + [(f"{d}文物保护单位", "区级:", None) for d in ("海珠区", "天河区", "黄埔区", "番禺区", "花都区")]
    + [("荔湾区文物保护单位列表", "区级:", None), ("南沙区不可移动文物列表", None, None)],
    "luoyang": [
        ("河南省境内的全国重点文物保护单位列表", "全国重点文物保护单位", "洛阳"),
        ("洛阳市境内的河南省文物保护单位列表", "省级文物保护单位", None),
        ("洛阳市文物保护单位", "市级文物保护单位", None),
    ] + [(f"{d}各级文物保护单位列表", None, None) for d in (
        "老城区", "西工区", "瀍河回族区", "涧西区", "洛龙区", "偃师区", "孟津区")],
    "quanzhou": [
        ("福建省境内的全国重点文物保护单位列表", "全国重点文物保护单位", "泉州"),
        ("第八批福建省文物保护单位", "省级文物保护单位", "泉州"),
        ("第九批福建省文物保护单位", "省级文物保护单位", "泉州"),
        ("泉州市文物保护单位", "市级文物保护单位", None),
    ] + [(f"{d}各级文物保护单位列表", None, None) for d in ("鲤城区", "丰泽区", "洛江区", "晋江市", "石狮市", "惠安县")],
    "chengdu": [
        ("四川省境内的全国重点文物保护单位列表", "全国重点文物保护单位", "成都"),
    ] + [(f"第{n}批四川省文物保护单位", "省级文物保护单位", "成都") for n in "六七八九十"] + [
        ("成都市文物保护单位", "市级文物保护单位", None),
    ] + [(f"{d}各级文物保护单位列表", None, None) for d in ("锦江区", "青羊区", "武侯区", "成华区", "温江区", "郫都区")],
}
# A province-wide page: only the parts under these headings ("===市===" or "====区====").
SECTIONS = {("xian", "陕西省文物保护单位"): ("西安市", "秦都区", "渭城区"),
            ("hangzhou", "浙江省文物保护单位"): ("上城区", "拱墅区", "西湖区", "萧山区", "余杭区", "临平区")}


def _sections(text: str, wanted: tuple[str, ...]) -> str:
    out, keep = [], 0
    for line in text.splitlines():
        if h := re.match(r"^(==+)\s*(.+?)\s*\1\s*$", line):
            depth = len(h.group(1))
            if clean(h.group(2)) in wanted:
                keep = depth
            elif depth <= keep:
                keep = 0
        if keep:
            out.append(line)
    return "\n".join(out)


def fetch_wikitext(titles: list[str], http: Http, cache: Cache) -> dict[str, str]:
    out = {t: cache.get("wikitext", t) for t in titles}
    todo = [t for t, v in out.items() if v is None]
    for i in range(0, len(todo), 20):
        batch = todo[i:i + 20]
        d = http.get_json(API, {"action": "query", "prop": "revisions", "rvprop": "content", "rvslots": "main",
                                "titles": "|".join(batch), "redirects": 1, "format": "json", "formatversion": 2})
        back = {t: t for t in batch}
        for r in d["query"].get("normalized", []) + d["query"].get("redirects", []):
            back[r["to"]] = back.get(r["from"], r["from"])
        for p in d["query"]["pages"]:
            if p.get("missing"):
                print(f"[lists] missing page {p['title']}")
                continue
            txt = p["revisions"][0]["slots"]["main"]["content"]
            t = back.get(p["title"], p["title"])
            cache.put("wikitext", t, txt)
            out[t] = txt
        cache.commit()
    return {t: v for t, v in out.items() if v}


def _coord(text: str) -> tuple[float, float] | None:
    m = re.search(r"\{\{[Cc]oord\|([^}]*)\}\}", text)
    if not m:
        return None
    parts = [p.strip() for p in m.group(1).split("|") if p.strip() and ":" not in p and "=" not in p]
    try:
        if "N" in parts or "S" in parts:
            i = parts.index("N") if "N" in parts else parts.index("S")
            lat = sum(float(x) / 60 ** k for k, x in enumerate(parts[:i]))
            rest = parts[i + 1:]
            j = rest.index("E") if "E" in rest else rest.index("W")
            lon = sum(float(x) / 60 ** k for k, x in enumerate(rest[:j]))
            return (lat if parts[i] == "N" else -lat, lon if rest[j] == "E" else -lon)
        return float(parts[0]), float(parts[1])
    except (ValueError, IndexError):
        return None


def clean(cell: str) -> str:
    s = re.sub(r"<ref[^>]*/>|<ref[^>]*>.*?</ref>", "", cell, flags=re.S)
    s = re.sub(r"\[\[(?:File|文件|Image|图像):[^\]]*\]\]", "", s, flags=re.I)
    s = re.sub(r"\{\{[^{}]*\}\}", "", s)
    s = re.sub(r"\[\[([^\]|]*)\|([^\]]*)\]\]", r"\2", s)
    s = re.sub(r"\[\[([^\]]*)\]\]", r"\1", s)
    s = re.sub(r"<[^>]+>|'''|''", "", s)
    return re.sub(r"\s+", " ", s).strip()


def _attrs_off(cell: str) -> str:
    """Drops a leading 'style=... |' attribute part of a cell."""
    if "|" in cell and "[[" not in cell.split("|", 1)[0] and "{{" not in cell.split("|", 1)[0]:
        head, rest = cell.split("|", 1)
        if "=" in head:
            return rest
    return cell


def _link_target(cell: str) -> str | None:
    m = re.search(r"\[\[([^\]|]+)", cell)
    if m and not re.match(r"(File|文件|Image|图像):", m.group(1), re.I):
        return m.group(1).strip()
    return None


CODE = re.compile(r"^[\d\s\-－—.]*$|^第.{1,3}批")  # a list number where a name should be
NOT_NAME = re.compile(r"^(新石器时代|[夏商周秦汉晋隋唐宋元明清](朝|代)?|民国|现代|近代)?([至、,\-－—]([夏商周秦汉晋隋唐宋元明清](朝|代)?|民国))*$"
                      r"|^(古建筑|古墓葬|古遗址|近现代重要史迹|石窟寺及石刻|革命遗址)\S*$")  # an era or a type in the name's place

HEADER_KEYS = {
    "name": ("名称",), "era": ("年代", "时代"), "addr": ("地址", "地点", "区位", "所在地", "位置", "所在"),
    "coord": ("坐标",), "kind": ("类别", "类型"),
}


def parse_page(text: str, page_level: str | None, must_contain: str | None) -> list[dict]:
    rows: list[dict] = []
    default = None
    if page_level and page_level.startswith("区级:"):
        default, page_level = LEVELS[-1], None
    level = page_level or default
    header: dict[str, int] = {}
    in_table = False
    cur: list[str] = []

    def flush():
        if not cur or not header or "name" not in header:
            return
        cells = cur
        get = lambda k: cells[header[k]] if k in header and header[k] < len(cells) else ""  # noqa: E731
        raw_name = get("name")
        name = clean(raw_name)
        i = header["name"]
        if CODE.match(name) and i + 1 < len(cells) and not CODE.match(clean(cells[i + 1])):
            raw_name = cells[i + 1]  # number and name written the other way round
            name = clean(raw_name)
        if CODE.match(name) or NOT_NAME.match(name):
            return
        name = name.lstrip("|").rstrip("、，")
        if not name or len(name) > 40 or name.isdigit():
            return
        addr = clean(get("addr"))
        if must_contain and must_contain not in addr:
            return
        c = _coord(get("coord")) or _coord(" ".join(cells))
        rows.append({"名称": name, "时代": clean(get("era")), "地址": addr, "类别": clean(get("kind")),
                     "lat": c[0] if c else "", "lon": c[1] if c else "", "级别": level or "",
                     "条目": _link_target(raw_name) or ""})

    for line in text.splitlines():
        h = re.match(r"^(==+)\s*(.+?)\s*\1\s*$", line)
        if h and page_level is None:
            title = clean(h.group(2))
            if "不可移动文物" in title:
                level = "登记不可移动文物"
            elif "全国" in title:
                level = LEVELS[0]
            elif "省" in title:
                level = LEVELS[1]
            elif re.search("区文物", title):  # also "北京市东城区文物保护单位"
                level = LEVELS[-1]
            elif "市" in title:
                level = LEVELS[2]
            elif "区" in title and "文物" in title:
                level = LEVELS[-1]
            continue
        if line.startswith("{|"):
            in_table, header, cur = True, {}, []
            continue
        if not in_table:
            continue
        if line.startswith("|}"):
            flush()
            in_table, cur = False, []
            continue
        if line.startswith("|-"):
            flush()
            cur = []
            continue
        if re.match(r'^!\s*scope="?row', line):  # a row's first cell, e.g. its number
            cur.extend(_attrs_off(x) for x in line[1:].split("||"))
            continue
        if line.startswith("!"):
            if "colspan" in line:
                continue  # a batch divider row like 第一批
            body = line[1:].lstrip("|")
            heads = [clean(_attrs_off(x)).replace(" ", "") for x in (body.split("!!") if "!!" in body else body.split("||"))]
            found = {}
            for i, hd in enumerate(heads):
                for key, cands in HEADER_KEYS.items():
                    if key not in found and any(c in hd for c in cands):
                        found[key] = i
            if "name" in found:
                header = found
            continue
        if line.startswith("|"):
            cur.extend(_attrs_off(x) for x in line[1:].split("||"))
    return rows


def parse_bullets(text: str, level: str) -> list[dict]:
    """A list page without tables: '*[[article|name]]（batch-number）' under one
    heading per district (北京市文物保护单位)."""
    rows, district = [], ""
    for line in text.splitlines():
        if h := re.match(r"^(==+)\s*(.+?)\s*\1\s*$", line):
            district = re.sub(r"（.*", "", clean(h.group(2)))
        elif re.match(r"^\*[^*].*[（(]\d+-\d+", line) and re.search("[区县]$", district):
            body = re.split(r"<ref|<br", line[1:])[0]
            name = re.sub(r"[（(]\d+-\d+.*", "", clean(body)).strip()
            if name and len(name) <= 40:
                rows.append({"名称": name, "时代": "", "地址": district, "类别": "", "lat": "", "lon": "",
                             "级别": level, "条目": _link_target(body) or ""})
    return rows


def _single_heads(text: str) -> str:
    """Folds a header row written over several '!' lines into one '!a !! b' line."""
    out, buf = [], []
    for line in text.splitlines():
        if line.startswith("!") and "!!" not in line and clean(_attrs_off(line[1:])).isdigit():
            line = '! scope="row" |' + clean(_attrs_off(line[1:]))  # a row number written as a header cell
        if line.startswith("!") and "row" not in line.split("|")[0] and "colspan" not in line and "rowspan" not in line:
            buf.append(line[1:])
            continue
        if buf:
            out.append("!" + " !! ".join(buf))
            buf = []
        out.append(line)
    if buf:
        out.append("!" + " !! ".join(buf))
    return "\n".join(out)


def build_csv(city, http: Http, cache: Cache, path: Path) -> list[dict]:
    pages = PAGES.get(city.id, [])
    texts = fetch_wikitext([p[0] for p in pages], http, cache)
    best: dict[str, dict] = {}
    for title, level, must in pages:
        if title not in texts:
            continue
        text = texts[title]
        if (city.id, title) in SECTIONS:
            text = _sections(text, SECTIONS[city.id, title])
        rows = parse_page(_single_heads(text), level, must)
        if not rows and level:
            rows = parse_bullets(text, level)
        print(f"[lists] {title}: {len(rows)} rows")
        seen: dict[str, int] = {}
        for r in rows:
            seen[r["名称"]] = seen.get(r["名称"], 0) + 1
        for r in rows:
            r["来源"] = title
            k = re.sub(r"\s", "", r["名称"])
            if seen[r["名称"]] > 1:  # a generic name like 花园住宅: tell them apart by address
                k += "@" + r["地址"]
            old = best.get(k)
            rank = LEVELS.index(r["级别"]) if r["级别"] in LEVELS else 9
            if old is None or rank < (LEVELS.index(old["级别"]) if old["级别"] in LEVELS else 9):
                if old and not r["lat"] and old["lat"]:
                    r["lat"], r["lon"] = old["lat"], old["lon"]
                best[k] = r
            elif not old["lat"] and r["lat"]:
                old["lat"], old["lon"] = r["lat"], r["lon"]
    rows = list(best.values())
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, ["名称", "时代", "地址", "城市", "lat", "lon", "级别", "类别", "条目", "来源"])
        w.writeheader()
        for r in rows:
            w.writerow({**r, "城市": city.name_zh})
    by = {}
    for r in rows:
        by[r["级别"] or "?"] = by.get(r["级别"] or "?", 0) + 1
    print(f"[lists] {city.id}: {len(rows)} sites ({by}), {sum(1 for r in rows if r['lat'])} with coordinates → {path}")
    return rows
