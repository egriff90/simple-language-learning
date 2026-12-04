#!/usr/bin/env python3
"""Print a candidate pool compactly for curation: id, sentence, suggested blank, reference English.

    python3 tools/show_pool.py tools/pools/de/tatoeba.jsonl --start 0 --count 100 [--step 2]
Candidates already in tools/curation/<lang>.tsv are marked with *.
"""
import argparse
import json
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("pool")
ap.add_argument("--start", type=int, default=0)
ap.add_argument("--count", type=int, default=100)
ap.add_argument("--step", type=int, default=1)
ap.add_argument("--book", help="only this Gutenberg id")
args = ap.parse_args()
rows = [json.loads(l) for l in Path(args.pool).read_text(encoding="utf-8").splitlines() if l.strip()]
if args.book:
    rows = [r for r in rows if str(r["source"].get("gutenberg_id")) == args.book]
lang = rows[0]["lang"] if rows else ""
cur = Path(__file__).resolve().parent / "curation" / f"{lang}.tsv"
done = {l.split("\t")[0] for l in cur.read_text(encoding="utf-8").splitlines()} if cur.exists() else set()
for r in rows[args.start:args.start + args.count * args.step:args.step]:
    ref = " / ".join(r.get("ref", [])[:2])
    mark = "*" if r["id"] in done else " "
    print(f"{mark}{r['id']}\t{r['text']}\t[{r['blank']}]" + (f"\t{ref}" if ref else ""))
