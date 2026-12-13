"""Story photos: the Wikidata image (P18) of each story, from Wikimedia Commons,
in a file of its own next to the city pack.

  python -m hn.photos fetch xiamen [--gap 2]   # P18, author and license, thumbnails → work/photos
  python -m hn.photos build xiamen [--bundle ../ios/HistoryNearby/BundledPacks]

<city>.photos is SQLite, read by ios/HistoryNearby/Data/PhotoDatabase.swift:
  meta(key, value)      city, version, count, offline
  photos(key, page, url, author, license, license_url, thumb)
key is the story key of the city pack, so rebuilding a pack never touches the photos, and a key the
pack no longer has is simply not used. thumb is a HEIC picture for the best-scored --top stories and
NULL for the rest, which the app loads from url when it is online.
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
import sqlite3
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date
from pathlib import Path

from .cache import Cache
from .http import UA

ROOT = Path(__file__).resolve().parent.parent
WORK = ROOT / "work" / "photos"
PACKS = ROOT.parent / "packs"
SPARQL = "https://query.wikidata.org/sparql"
COMMONS = "https://commons.wikimedia.org/w/api.php"
# Commons only serves thumbnails in fixed widths; these two are among them.
SMALL, LARGE = 500, 960
USABLE = (".jpg", ".jpeg", ".png", ".tif", ".tiff", ".webp")  # no svg/gif: logos and maps

# Pictures left out by hand: graphic photos of the dead.
SKIP = {"Décap.Boxeurs-Chavanne.jpg", "Bombing outside the Palace Hotel.jpg"}


class Web:
    def __init__(self, gap: float):
        self.gap, self.last = gap, 0.0

    def get(self, url: str, data: dict | None = None, accept: str = "*/*") -> bytes:
        for attempt in range(6):
            time.sleep(max(0.0, self.last + self.gap - time.monotonic()))
            self.last = time.monotonic()
            body = urllib.parse.urlencode(data).encode() if data else None
            try:
                req = urllib.request.Request(url, data=body, headers={"User-Agent": UA, "Accept": accept})
                with urllib.request.urlopen(req, timeout=120) as r:
                    return r.read()
            except urllib.error.HTTPError as e:
                if e.code not in (429, 500, 502, 503, 504):
                    raise
                ra = e.headers.get("Retry-After") or ""
                wait = int(ra) + 5 if ra.isdigit() else 30 * 2 ** attempt
                print(f"  HTTP {e.code}, waiting {wait}s", flush=True)
                time.sleep(wait)
            except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
                print(f"  {e!r}", flush=True)
                time.sleep(15 * 2 ** attempt)
        raise RuntimeError(f"giving up on {url[:120]}")


def stories(city: str, packs: Path) -> list[str]:
    """Wikidata keys of the pack, best score first."""
    db = sqlite3.connect(f"file:{packs / city}.sqlite?mode=ro", uri=True)
    return [k for (k,) in db.execute("SELECT key FROM stories WHERE key GLOB 'Q[0-9]*' ORDER BY score DESC, key")]


def usable(file: str) -> bool:
    return file.lower().endswith(USABLE) and file not in SKIP


def fetch_p18(keys: list[str], web: Web, cache: Cache) -> dict[str, str | None]:
    out = {k: cache.get("p18", k) for k in keys}
    todo = [k for k in keys if out[k] is None]
    for i in range(0, len(todo), 2000):
        batch = todo[i:i + 2000]
        q = "SELECT ?i ?p WHERE { VALUES ?i { " + " ".join("wd:" + k for k in batch) + " } ?i wdt:P18 ?p }"
        rows = json.loads(web.get(SPARQL, {"query": q}, "application/sparql-results+json"))["results"]["bindings"]
        got: dict[str, list[str]] = {k: [] for k in batch}
        for b in rows:
            got[b["i"]["value"].rsplit("/", 1)[1]].append(urllib.parse.unquote(b["p"]["value"].rsplit("/", 1)[1]))
        cache.put_many("p18", got)
        out.update(got)
    return {k: next((f for f in sorted(v or []) if usable(f)), None) for k, v in out.items()}


def plain(s: str | None) -> str:
    s = re.sub(r"<(style|script)\b.*?</\1>", " ", s or "", flags=re.S | re.I)
    s = re.sub(r"<br\s*/?>|</(p|div|li|tr)>", " ", s, flags=re.I)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", s))).strip()


def tidy_author(a: str) -> str:
    """Commons hides a second copy of some names in the markup, and links users as “User:Name”."""
    if len(a) % 2 == 0 and a[:len(a) // 2] == a[len(a) // 2:]:
        a = a[:len(a) // 2]
    a = re.sub(r"^User:", "", a)
    a = re.split(r" ?Camera location ?\d| Related names:", a)[0]
    if m := re.match(r"This (?:illustration|photo|image) was (?:made|taken|produced) by (?:me, )?([^.,(]+)", a, re.I):
        a = m[1].strip()
    return a


def credit(meta: dict) -> dict | None:
    """Author and license of one file; None when we can't show it with what its license asks."""
    v = lambda k: (meta.get(k) or {}).get("value")  # noqa: E731
    license_, url = plain(v("LicenseShortName")), plain(v("LicenseUrl"))
    if not license_ or str(v("NonFree") or "").lower() == "true" or re.match(r"(GFDL|GPL|LGPL)", license_):
        return None  # GFDL alone wants the whole license text beside the picture
    free = bool(re.match(r"(public domain|pd\b|cc0|no restrictions)", license_, re.I))
    author = plain(v("Attribution")) or plain(v("Artist"))
    if not author and not free:
        author = plain(v("Credit"))
        if not author:
            return None
    if len(author) > 160:
        author = author[:159].rstrip() + "…"
    if url.startswith("//"):
        url = "https:" + url
    return {"author": author, "license": license_, "license_url": url.replace("http://", "https://", 1)}


def fetch_info(files: list[str], web: Web, cache: Cache) -> dict[str, dict]:
    out = {f: cache.get("info", f) for f in files}
    todo = [f for f in files if out[f] is None]
    for i in range(0, len(todo), 50):
        batch = todo[i:i + 50]
        d = json.loads(web.get(COMMONS, {
            "action": "query", "format": "json", "formatversion": "2", "prop": "imageinfo", "redirects": "1",
            "titles": "|".join("File:" + f for f in batch), "iiprop": "url|size|extmetadata", "iiurlwidth": str(SMALL),
            "iiextmetadatafilter": "Artist|Attribution|Credit|LicenseShortName|LicenseUrl|NonFree"}))["query"]
        names = {}
        for step in ("normalized", "redirects"):
            names.update({x["from"]: x["to"] for x in d.get(step, [])})
        pages = {p["title"]: p for p in d["pages"]}
        got = {}
        for f in batch:
            t = "File:" + f
            while t in names:
                t = names.pop(t) if names[t] != t else t
                if t in pages:
                    break
            info = (pages.get(t, {}).get("imageinfo") or [{}])[0]
            c = credit(info.get("extmetadata") or {})
            got[f] = {**c, "small": info["thumburl"], "width": info["width"], "page": info["descriptionurl"]} \
                if c and info.get("thumburl") else {}
        cache.put_many("info", got)
        out.update(got)
        print(f"[photos] info {min(i + 50, len(todo))}/{len(todo)}", flush=True)
    return out


def large_url(info: dict) -> str:
    url = info["small"].split("?")[0]
    return url.replace(f"/{SMALL}px-", f"/{LARGE}px-") if info["width"] > LARGE else url


def small_url(info: dict) -> str | None:
    """The thumbnail to download. For a picture narrower than 500 px the API names the original file,
    which the server soon refuses with 429, so take the next smaller thumbnail instead."""
    url = info["small"].split("?")[0]
    if "/thumb/" in url:
        return url
    w = next((w for w in (330, 250) if w < info["width"]), None)
    if not w:
        return None
    head, tail = url.split("/wikipedia/commons/")
    return f"https://thumb.wikimedia.org/wikipedia/commons/thumb/{tail}/{w}px-{tail.rsplit('/', 1)[1]}"


def thumb_path(file: str) -> Path:
    return WORK / "thumb" / (hashlib.sha1(file.encode()).hexdigest() + ".heic")


def fetch_thumb(file: str, info: dict, web: Web, quality: int) -> None:
    out = thumb_path(file)
    url = small_url(info)
    if out.exists() or not url:
        return
    raw = WORK / "raw" / out.stem
    if not raw.exists():
        part = raw.with_suffix(".part")
        part.write_bytes(web.get(url))
        part.rename(raw)
    r = subprocess.run(["sips", "-s", "format", "heic", "-s", "formatOptions", str(quality), str(raw), "--out", str(out)],
                       capture_output=True, text=True)
    if r.returncode or not out.exists():
        print(f"  sips failed on {file}: {r.stderr.strip()[:120]}", flush=True)


def fetch(city: str, args, thumbs: bool) -> None:
    web = Web(args.gap if thumbs else max(args.gap, 6))  # the API answers 429 to about ten calls a minute
    cache = Cache(WORK / "cache.sqlite")
    keys = stories(city, args.packs)
    files = fetch_p18(keys, web, cache)
    have = [k for k in keys if files[k]]
    print(f"[photos] {city}: {len(have)} of {len(keys)} Wikidata stories have a picture", flush=True)
    if args.only_top:
        have = have[:args.top + 20]
    info = fetch_info(list(dict.fromkeys(files[k] for k in have)), web, cache)
    if not thumbs:
        return
    top = [files[k] for k in have if info.get(files[k])][:args.top]
    for i, f in enumerate(top):
        try:
            fetch_thumb(f, info[f], web, args.quality)
        except (RuntimeError, urllib.error.HTTPError) as e:
            print(f"  skipped {f}: {e}", flush=True)  # a later run tries again
        if (i + 1) % 50 == 0 or i + 1 == len(top):
            print(f"[photos] {city}: thumbnails {i + 1}/{len(top)}", flush=True)


def build(city: str, args) -> None:
    """Writes <city>.photos from what fetch() stored; no network."""
    cache = Cache(WORK / "cache.sqlite")
    rows, offline = [], 0
    for k in stories(city, args.packs):
        f = next((f for f in sorted(cache.get("p18", k) or []) if usable(f)), None)
        i = cache.get("info", f) if f else None
        if not i:
            continue
        t = thumb_path(f)
        blob = t.read_bytes() if offline < args.top and t.exists() else None
        offline += blob is not None
        rows.append((k, i["page"], large_url(i), tidy_author(i["author"]), i["license"], i["license_url"], blob))
    out = args.packs / f"{city}.photos"
    tmp = out.with_suffix(".photos-tmp")
    tmp.unlink(missing_ok=True)
    db = sqlite3.connect(tmp)
    db.execute("CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT)")
    db.execute("CREATE TABLE photos (key TEXT PRIMARY KEY, page TEXT NOT NULL, url TEXT NOT NULL, author TEXT NOT NULL, "
               "license TEXT NOT NULL, license_url TEXT NOT NULL, thumb BLOB)")
    db.executemany("INSERT INTO photos VALUES (?,?,?,?,?,?,?)", rows)
    db.executemany("INSERT INTO meta VALUES (?,?)", [("city", city), ("version", args.version), ("count", str(len(rows))),
                                                    ("offline", str(offline))])
    db.commit()
    db.execute("VACUUM")
    db.close()
    tmp.rename(out)
    if args.bundle:
        (args.bundle / out.name).write_bytes(out.read_bytes())
    print(f"[photos] {city}: {len(rows)} pictures, {offline} offline, {out.stat().st_size / 1e6:.1f} MB")


def main() -> None:
    p = argparse.ArgumentParser(prog="python -m hn.photos")
    p.add_argument("step", choices=["fetch", "build"])
    p.add_argument("cities", nargs="+")
    p.add_argument("--top", type=int, default=200, help="stories per city whose picture works offline")
    p.add_argument("--only-top", action="store_true", help="fetch: skip the stories beyond --top")
    p.add_argument("--quality", type=int, default=30)
    p.add_argument("--gap", type=float, default=2, help="seconds between requests")
    p.add_argument("--packs", type=Path, default=PACKS)
    p.add_argument("--bundle", type=Path)
    p.add_argument("--version", default=date.today().strftime("%Y%m%d"))
    args = p.parse_args()
    for d in ("raw", "thumb"):
        (WORK / d).mkdir(parents=True, exist_ok=True)
    if args.step == "fetch":
        for thumbs in (False, True):  # the API calls first: their hourly limit is the tight one
            for c in args.cities:
                fetch(c, args, thumbs)
    else:
        for c in args.cities:
            build(c, args)


if __name__ == "__main__":
    main()
