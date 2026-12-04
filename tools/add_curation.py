#!/usr/bin/env python3
"""Append curation rows to tools/curation/<lang>.tsv after checking them.

    python3 tools/add_curation.py de rows.txt [--section "everyday (Tatoeba)"]

rows.txt has one row per line, `id | word to blank | English translation`. Each id must
exist in a pool, the word must occur in the sentence as a whole word, and the id must not be
curated already. Nothing is written if any row fails.
"""
import argparse
import json
import sys
from pathlib import Path

from textutil import ROOT, make_cloze

ap = argparse.ArgumentParser()
ap.add_argument("lang")
ap.add_argument("rows")
ap.add_argument("--section")
args = ap.parse_args()

pools = {}
for p in (ROOT / "tools" / "pools" / args.lang).glob("*.jsonl"):
    for line in p.read_text(encoding="utf-8").splitlines():
        if line.strip():
            c = json.loads(line)
            pools[c["id"]] = c
cur = ROOT / "tools" / "curation" / f"{args.lang}.tsv"
existing = ({l.split("\t")[0] for l in cur.read_text(encoding="utf-8").splitlines() if l.strip() and not l.startswith("#")}
            if cur.exists() else set())

out, errors, seen = [], [], set()
for n, line in enumerate(Path(args.rows).read_text(encoding="utf-8").splitlines(), 1):
    if not line.strip() or line.startswith("#"):
        continue
    parts = [p.strip() for p in line.split(" | ")]
    if len(parts) != 3 or not all(parts):
        errors.append(f"{n}: need 'id | answer | translation': {line!r}")
        continue
    cid, ans, tr = parts
    c = pools.get(cid)
    if c is None:
        errors.append(f"{n}: unknown id {cid}")
    elif cid in existing or cid in seen:
        errors.append(f"{n}: {cid} already curated")
    elif make_cloze(c["text"].replace("’", "'"), ans) is None:
        errors.append(f"{n}: {ans!r} not in {c['text']!r}")
    else:
        seen.add(cid)
        out.append(f"{cid}\t{ans}\t{tr}")
if errors:
    sys.exit("\n".join(errors))
with open(cur, "a", encoding="utf-8") as f:
    if args.section:
        f.write(f"# --- {args.section} ---\n")
    f.write("\n".join(out) + "\n")
print(f"appended {len(out)} rows to {cur.relative_to(ROOT)} (now {len(existing) + len(out)} ids)")
