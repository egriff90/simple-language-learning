#!/usr/bin/env python3
"""Build data/<lang>/cards.json from the candidate pools, the curation file and the
authored sentences.

Usage:
    python3 tools/build_deck.py --lang de
    python3 tools/build_deck.py --all

Inputs (for language <lang>):
    tools/pools/<lang>/*.jsonl     candidate sentences, one JSON object per line, from
                                   extract_sentences.py (literature), extract_tatoeba.py
                                   (everyday) and extract_wikinews.py (news)
    tools/curation/<lang>.tsv      the chosen candidates: <id> TAB <word to blank> TAB <English>
    tools/authored/<lang>.tsv      sentences written for the app:
                                   <register> TAB <sentence with the [blank] in brackets> TAB <English>
    tools/lexicon/<lang>.txt       word frequencies, used to score difficulty

Each card has a kind: literature, everyday, news or practical. Within a kind, cards are
ordered easiest first; the kinds are then interleaved in proportion, so the app (which
introduces new cards in file order) mixes them from the very start.

Card ids never change once published (progress is stored against them): candidates keep
the id their extractor gave them, and authored sentences get a hash of their text, so
editing an authored sentence makes it a new card.
"""
import argparse
import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path

from textutil import ROOT, load_ranks, difficulty, make_cloze, tokens

KINDS = ("literature", "everyday", "news", "practical")
BRACKET = re.compile(r"\[([^\]]+)\]")


def tidy(text: str, lang: str) -> str:
    text = text.replace("’", "'").replace("‘", "'")
    if lang == "de":
        # Old-fashioned capitalised "Du/Dich/Dein" inside a sentence -> modern lowercase.
        text = re.sub(r"(?<!^)(?<![.!?] )\b(Du|Dich|Dir|Dein|Deine|Deinen|Deiner)\b", lambda m: m.group(1).lower(), text)
    if lang == "ca":
        # Modern Catalan doesn't use inverted question and exclamation marks.
        text = re.sub(r"[¿¡]\s*", "", text)
    if lang == "fr":
        # Plain-text editions spell coeur, soeur, oeil without the ligature.
        text = re.sub(r"oe(?=u|il)", "œ", text).replace("Oeu", "Œu").replace("Oeil", "Œil")
        # French typography: a narrow no-break space before ? ! ; : and inside « ».
        text = re.sub(r"\s*([?!;:])", "\u202f\\1", text)
        if text.count('"') == 2:
            text = re.sub(r'"\s*([^"]*?)\s*"', "«\u202f\\1\u202f»", text)
    return text


def read_tsv(path: Path, ncols: int, errors: list):
    if not path.exists():
        return
    for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip() or line.startswith("#"):
            continue
        parts = [p.strip() for p in line.split("\t")]
        if len(parts) != ncols or not all(parts):
            errors.append(f"{path.name}:{n}: expected {ncols} non-empty tab-separated fields: {line!r}")
            continue
        yield n, parts


def load_pools(lang: str):
    pools = {}
    for path in sorted((ROOT / "tools" / "pools" / lang).glob("*.jsonl")):
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                c = json.loads(line)
                c.setdefault("kind", "literature")
                pools[c["id"]] = c
    return pools


def card_source(c: dict) -> dict:
    src = c["source"]
    if c["kind"] == "literature":
        return {k: src[k] for k in ("author", "title", "year")}
    return {k: v for k, v in src.items() if v is not None}


def interleave(cards: list) -> list:
    """Sort each kind by difficulty, then merge so every kind is spread evenly through the deck."""
    by_kind = {}
    for c in cards:
        by_kind.setdefault(c["kind"], []).append(c)
    keyed = []
    for kind, group in by_kind.items():
        group.sort(key=lambda c: (c["_difficulty"], c["id"]))
        for i, c in enumerate(group):
            keyed.append(((i + 0.5) / len(group), KINDS.index(kind), c))
    keyed.sort(key=lambda t: (t[0], t[1]))
    return [c for _, _, c in keyed]


def build(lang: str) -> bool:
    errors = []
    ranks = load_ranks(lang)
    if ranks is None:
        errors.append(f"tools/lexicon/{lang}.txt is missing")
    pools = load_pools(lang)
    cards, seen_ids, seen_text = [], set(), {}

    def add(card_id, kind, text, answer, translation, source, where):
        if card_id in seen_ids:
            errors.append(f"{where}: duplicate id {card_id}")
            return
        key = " ".join(tokens(text.lower()))
        if key in seen_text:
            errors.append(f"{where}: same sentence as {seen_text[key]}: {text!r}")
            return
        cloze = make_cloze(text, answer)
        if cloze is None:
            errors.append(f"{where}: answer {answer!r} not found in {text!r}")
            return
        seen_ids.add(card_id)
        seen_text[key] = card_id
        cards.append({
            "id": card_id, "kind": kind, "cloze": cloze, "answer": answer, "text": text,
            "translation": translation, "source": source,
            "_difficulty": difficulty(text, answer, ranks) if ranks else 0,
        })

    for n, (cid, answer, translation) in read_tsv(ROOT / "tools" / "curation" / f"{lang}.tsv", 3, errors):
        c = pools.get(cid)
        if c is None:
            errors.append(f"curation/{lang}.tsv:{n}: no candidate with id {cid}")
            continue
        add(cid, c["kind"], tidy(c["text"], lang), answer, translation, card_source(c), f"curation/{lang}.tsv:{n}")

    for n, (register, marked, translation) in read_tsv(ROOT / "tools" / "authored" / f"{lang}.tsv", 3, errors):
        where = f"authored/{lang}.tsv:{n}"
        blanks = BRACKET.findall(marked)
        if len(blanks) != 1:
            errors.append(f"{where}: mark exactly one [word]: {marked!r}")
            continue
        text = tidy(BRACKET.sub(r"\1", marked), lang)
        card_id = f"{lang}-w-{hashlib.sha1(text.encode('utf-8')).hexdigest()[:10]}"
        add(card_id, "practical", text, blanks[0], translation, {"title": register}, where)

    if errors:
        print("\n".join(errors), file=sys.stderr)
        print(f"{lang}: {len(errors)} problem(s); cards.json not written", file=sys.stderr)
        return False

    cards = interleave(cards)
    for c in cards:
        del c["_difficulty"]
    out_path = ROOT / "data" / lang / "cards.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(cards, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    counts = Counter(c["kind"] for c in cards)
    summary = ", ".join(f"{counts[k]} {k}" for k in KINDS if counts[k])
    print(f"{lang}: wrote {len(cards)} cards to {out_path.relative_to(ROOT)} ({summary})")
    return True


def main():
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--lang")
    g.add_argument("--all", action="store_true", help="every language in data/languages.json")
    args = ap.parse_args()
    if args.all:
        langs = [l["code"] for l in json.loads((ROOT / "data" / "languages.json").read_text(encoding="utf-8"))]
    else:
        langs = [args.lang]
    ok = all([build(lang) for lang in langs])
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
