#!/usr/bin/env python3
"""Pick everyday sentences from Tatoeba (https://tatoeba.org, CC BY 2.0 FR) for a deck.

Usage:
    python3 tools/extract_tatoeba.py --lang de --tatoeba-dir raw/tatoeba --out tools/pools/de/tatoeba.jsonl

Needs these exports from https://downloads.tatoeba.org/exports/ (decompressed into --tatoeba-dir):
    per_language/<iso3>/<iso3>_sentences_detailed.tsv   id, lang, text, username, added, modified
    per_language/<iso3>/<iso3>-eng_links.tsv            sentence id, English sentence id
    per_language/eng/eng_sentences.tsv                  id, lang, text
    user_languages.tar.bz2 -> user_languages.csv        lang, level, username, details
    users_sentences.csv                                 username, sentence id, review (-1/0/1), ...

Keeps sentences that were written by someone who declares the language native, that have
an English translation, that nobody has marked as wrong, and that are of flashcard length.
Skips the stock names Tatoeba is full of ("Tom", "Mary"), then takes an even spread of
difficulties. The English translations are kept as `ref` for whoever curates the deck.
"""
import argparse
import collections
import csv
import json
import random
import re
import sys
from pathlib import Path

from textutil import guard_pool, load_ranks, difficulty, tokens, choose_blank, starts_properly

ISO3 = {"de": "deu", "pt": "por", "fr": "fra", "es": "spa", "ca": "cat"}
BAD = re.compile(r"[\d()\[\]{}:;/*_&…@#%=+<>|~]|--")
# Stock characters of Tatoeba sentences, in their various spellings.
NAMES = set("""Tom Toms Tomás Tomas Thomas Mary Marys Maria Marias Marie Mari John Johns Jean João Juan
Sami Layla Yanni Skura Ziri Rima Mennad Baya Fadil Dania Salima Taninna Nuja Melissa Ken Kens Jack Mike
Bob Bill Jim Jane Alice Tony Lucy Emily Mayuko Pedro Pierre Paul Paulo Pablo Ricardo Luis Luís Jorge
Carlos José Josep Joan Jordi Marta Anna Ana Laura Elena Helen Sarah Susan Kate Linda Betty Nancy Judy
Jeff Dan Daniel David Peter Pere Pau Andrea Carmen Lisa Lukas Lucas Max Felix Emma Hanna Hannah Elias
Mohamed Muhammad Ahmed Ali Fatima Kabylie Kabylia Kabyle Algeria Algerien Algérie Argelia Argélia""".split())
ENGLISH_CAPS_OK = set("""I I'm I'll I've I'd Mr Mrs Ms Dr Monday Tuesday Wednesday Thursday Friday Saturday
Sunday January February March April May June July August September October November December English
German French Spanish Portuguese Catalan Italian Japanese Chinese Russian Germany France Spain Portugal
Brazil Europe Christmas Easter God Internet OK""".split())


def load_natives(path: Path, iso3: str):
    natives = set()
    with open(path, encoding="utf-8", newline="") as f:
        for row in csv.reader(f, delimiter="\t"):
            if len(row) >= 3 and row[0] == iso3 and row[1] == "5":
                natives.add(row[2])
    return natives


def load_reviews(path: Path, wanted: set):
    bad, good = set(), collections.Counter()
    with open(path, encoding="utf-8", newline="") as f:
        for row in csv.reader(f, delimiter="\t"):
            if len(row) < 3 or not row[1].isdigit():
                continue
            sid = int(row[1])
            if sid not in wanted:
                continue
            if row[2] == "-1":
                bad.add(sid)
            elif row[2] == "1":
                good[sid] += 1
    return bad, good


def english_names_ok(eng: str) -> bool:
    toks = re.findall(r"[A-Za-z']+", eng)
    for t in toks[1:]:
        if t[0].isupper() and t not in ENGLISH_CAPS_OK:
            return False
    return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--lang", required=True, choices=sorted(ISO3))
    ap.add_argument("--tatoeba-dir", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--count", type=int, default=700, help="how many candidates to keep")
    ap.add_argument("--min-words", type=int, default=5)
    ap.add_argument("--max-words", type=int, default=14)
    ap.add_argument("--seed", type=int, default=11)
    args = ap.parse_args()

    d = Path(args.tatoeba_dir)
    iso3 = ISO3[args.lang]
    ranks = load_ranks(args.lang)
    if ranks is None:
        sys.exit(f"tools/lexicon/{args.lang}.txt is needed")
    rng = random.Random(args.seed)

    guard_pool(args.out, args.lang)
    natives = load_natives(d / "user_languages.csv", iso3)
    print(f"{len(natives)} native {iso3} contributors", file=sys.stderr)

    sents = {}
    with open(d / f"{iso3}_sentences_detailed.tsv", encoding="utf-8", newline="") as f:
        for row in csv.reader(f, delimiter="\t", quoting=csv.QUOTE_NONE):
            if len(row) < 4 or row[3] not in natives:
                continue
            text = re.sub(r"\s+", " ", row[2]).strip().replace("’", "'")
            if not starts_properly(text) or text[-1] not in ".!?" or BAD.search(text):
                continue
            if text.count('"') not in (0, 2) or text.count(",") > 2:
                continue
            toks = tokens(text)
            if not (args.min_words <= len(toks) <= args.max_words):
                continue
            if any(t in NAMES for t in toks) or re.search(r"(?i)kab[iy]l|berb[eè]r|amazigh|tamazight", text):
                continue
            sents[int(row[0])] = (text, row[3])
    print(f"{len(sents)} sentences by natives of usable length", file=sys.stderr)

    links = collections.defaultdict(list)
    with open(d / f"{iso3}-eng_links.tsv", encoding="utf-8") as f:
        for line in f:
            a, b = line.split()
            a, b = int(a), int(b)
            if a in sents:
                links[a].append(b)
    want_eng = {e for es in links.values() for e in es}
    eng = {}
    with open(d / "eng_sentences.tsv", encoding="utf-8", newline="") as f:
        for row in csv.reader(f, delimiter="\t", quoting=csv.QUOTE_NONE):
            if len(row) >= 3 and row[0].isdigit() and int(row[0]) in want_eng:
                eng[int(row[0])] = row[2]
    bad, good = load_reviews(d / "users_sentences.csv", set(links))

    pool = []
    seen_keys = collections.Counter()
    for sid in sorted(links):
        if sid in bad:
            continue
        text, user = sents[sid]
        refs = [eng[e] for e in links[sid] if e in eng]
        refs = [r for r in refs if english_names_ok(r)]
        if not refs:
            continue
        toks = tokens(text)
        key = " ".join(t.lower() for t in toks[:3])
        blank = choose_blank(text, args.lang, ranks, rng)
        if not blank:
            continue
        seen_keys[key] += 1
        if seen_keys[key] > 1:   # many Tatoeba sentences are variations on one frame
            continue
        pool.append({
            "id": f"{args.lang}-tat-{sid}",
            "lang": args.lang,
            "kind": "everyday",
            "text": text,
            "blank": blank,
            "source": {"title": "Tatoeba", "author": user,
                       "url": f"https://tatoeba.org/en/sentences/show/{sid}", "license": "CC BY 2.0 FR"},
            "difficulty": difficulty(text, blank, ranks),
            "reviewed_ok": good.get(sid, 0),
            "ref": refs[:3],
        })
    print(f"{len(pool)} eligible sentences with English", file=sys.stderr)

    # Even spread over difficulty: split into bands and draw from each, preferring
    # sentences someone has reviewed as correct.
    pool.sort(key=lambda c: c["difficulty"])
    n_bands = 20
    per_band = max(1, args.count // n_bands)
    # No single contributor supplies more than ~15% of the sentences, for variety of voice.
    user_cap = max(10, int(0.15 * args.count))
    per_user = collections.Counter()
    chosen = []
    for b in range(n_bands):
        band = pool[b * len(pool) // n_bands:(b + 1) * len(pool) // n_bands]
        rng.shuffle(band)
        band.sort(key=lambda c: -min(c["reviewed_ok"], 1))
        taken = 0
        for c in band:
            if taken == per_band:
                break
            if per_user[c["source"]["author"]] >= user_cap:
                continue
            per_user[c["source"]["author"]] += 1
            chosen.append(c)
            taken += 1
    chosen.sort(key=lambda c: c["difficulty"])
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        for c in chosen:
            del c["reviewed_ok"]
            f.write(json.dumps(c, ensure_ascii=False) + "\n")
    print(f"wrote {len(chosen)} candidates to {out}", file=sys.stderr)


if __name__ == "__main__":
    main()
