#!/usr/bin/env python3
"""Download a sample of published Wikinews articles (wikitext) for one language.

Usage:
    python3 tools/fetch_wikinews.py --lang de --count 500 --out raw/wikinews/de.jsonl

Lists the language's "published" category, takes an even spread of articles across the
years, and fetches their wikitext 50 at a time, slowly (Wikimedia rate-limits clients).
Writes one JSON object per article: pageid, title, timestamp, categories, wikitext.
extract_wikinews.py turns that into candidate sentences. Standard library only.
"""
import argparse
import collections
import json
import random
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

PUBLISHED = {
    "de": "Kategorie:Veröffentlicht",
    "pt": "Categoria:Publicado",
    "fr": "Catégorie:Article publié",
    "es": "Categoría:Artículos publicados",
    "ca": "Categoria:Notícies publicades",
}
USER_AGENT = "SentencesDeckBuilder/0.2 (small personal language-learning flashcard project; python-urllib)"
PAUSE = 2.0


def api(lang, params, tries=6):
    params = {**params, "format": "json", "formatversion": "2", "maxlag": "5"}
    url = f"https://{lang}.wikinews.org/w/api.php?" + urllib.parse.urlencode(params)
    delay = 10
    for _ in range(tries):
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                data = json.load(r)
            if "error" in data and data["error"].get("code") == "maxlag":
                raise urllib.error.HTTPError(url, 503, "maxlag", {}, None)
            time.sleep(PAUSE)
            return data
        except urllib.error.HTTPError as e:
            if e.code not in (429, 503):
                raise
            wait = int(e.headers.get("Retry-After", delay)) if e.headers else delay
            print(f"  HTTP {e.code}; waiting {wait}s", file=sys.stderr)
            time.sleep(wait)
            delay = min(delay * 2, 300)
    raise RuntimeError(f"giving up on {url}")


def list_published(lang):
    members, cont = [], {}
    while True:
        data = api(lang, {"action": "query", "list": "categorymembers", "cmtitle": PUBLISHED[lang],
                          "cmprop": "ids|title|timestamp", "cmtype": "page", "cmnamespace": "0",
                          "cmlimit": "500", **cont})
        members += data["query"]["categorymembers"]
        print(f"  listed {len(members)}", file=sys.stderr)
        if "continue" not in data:
            return members
        cont = {"cmcontinue": data["continue"]["cmcontinue"]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--lang", required=True, choices=sorted(PUBLISHED))
    ap.add_argument("--count", type=int, default=500)
    ap.add_argument("--out", required=True)
    ap.add_argument("--seed", type=int, default=5)
    args = ap.parse_args()
    rng = random.Random(args.seed)

    members = list_published(args.lang)
    # Category timestamps reflect bot edits, not publication, but page ids grow with creation
    # time: take an even spread over the page ids so every period of the site is represented.
    members.sort(key=lambda m: m["pageid"])
    n_bands = 20
    picked = []
    for b in range(n_bands):
        band = members[b * len(members) // n_bands:(b + 1) * len(members) // n_bands]
        picked += rng.sample(band, min(len(band), args.count // n_bands))
    print(f"{len(members)} published articles; fetching {len(picked)}", file=sys.stderr)

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    done = set()
    if out.exists():
        done = {json.loads(l)["pageid"] for l in out.read_text(encoding="utf-8").splitlines() if l.strip()}
    todo = [m for m in picked if m["pageid"] not in done]
    stamp = {m["pageid"]: m["timestamp"] for m in picked}
    with open(out, "a", encoding="utf-8") as f:
        for b in range(0, len(todo), 50):
            ids = "|".join(str(m["pageid"]) for m in todo[b:b + 50])
            data = api(args.lang, {"action": "query", "pageids": ids, "prop": "revisions|categories",
                                   "rvprop": "content", "rvslots": "main", "cllimit": "max", "clshow": "!hidden"})
            for p in data["query"]["pages"]:
                revs = p.get("revisions")
                if not revs:
                    continue
                f.write(json.dumps({
                    "pageid": p["pageid"], "title": p["title"], "timestamp": stamp.get(p["pageid"]),
                    "categories": [c["title"] for c in p.get("categories", [])],
                    "wikitext": revs[0]["slots"]["main"]["content"],
                }, ensure_ascii=False) + "\n")
            f.flush()
            print(f"  fetched {min(b + 50, len(todo))}/{len(todo)}", file=sys.stderr)


if __name__ == "__main__":
    main()
