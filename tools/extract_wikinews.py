#!/usr/bin/env python3
"""Turn downloaded Wikinews articles (from fetch_wikinews.py) into candidate sentences.

Usage:
    python3 tools/extract_wikinews.py --lang de --raw raw/wikinews/de.jsonl --out tools/pools/de/wikinews.jsonl

Strips the wikitext to plain paragraphs (article body only, up to the first section
heading, which is normally the list of sources), splits it into sentences and keeps
self-contained ones of flashcard length, at most a couple per article.
"""
import argparse
import json
import random
import re
import sys
from pathlib import Path

from textutil import (guard_pool, load_ranks, difficulty, tokens, choose_blank, split_sentences,
                      clean, starts_properly)

LICENSE = {"de": "CC BY 2.5", "pt": "CC BY 4.0", "fr": "CC BY-SA 4.0", "es": "CC BY 4.0", "ca": "CC BY 4.0"}
# Articles whose text was copied in from elsewhere under other terms.
SKIP_CATEGORY = re.compile(r"(?i)text de vilaweb|agência brasil|agencia brasil|contenen text|résultats sportifs")
SKIP_TEMPLATE = re.compile(r"(?i)\{\{\s*(agência brasil|agencia brasil|vilaweb|text vilaweb|20m|20minutos)\s*[|}]")
BAD = re.compile(r"[()\[\]{}:;/*_&…|=<>@#%+~]|--|https?|www\.")
YEAR = re.compile(r"\b(199\d|20[0-3]\d)\b")
MEDIA_NS = ("Datei|Bild|File|Image|Media|Kategorie|Category|Categoria|Categoría|Catégorie|Fichier|"
            "Ficheiro|Imagem|Arquivo|Archivo|Imagen|Fitxer|Imatge|Portal")
# Left over where stripped markup sat inside a sentence: empty quotes, " ," and the like.
DEBRIS = re.compile(r'""|\s[,.!?]|,,|\b(?:in|am|im|bei|der|die|das|und|von|den|de|da|do|la|le|el|en|et|e|y|i)[,.]$')


def strip_wikitext(wt: str) -> str:
    wt = re.split(r"\n==[^=\n]", "\n" + wt, maxsplit=1)[0]
    wt = re.sub(r"<!--.*?-->", "", wt, flags=re.S)
    wt = re.sub(r"<ref[^>]*/>", "", wt)
    wt = re.sub(r"<ref.*?</ref>", "", wt, flags=re.S | re.I)
    wt = re.sub(r"<(gallery|table|timeline|math|code|pre)\b.*?</\1>", "", wt, flags=re.S | re.I)
    wt = re.sub(r"<[^>]+>", "", wt)
    prev = None
    while prev != wt:                       # templates, innermost first
        prev = wt
        # Inline Wikipedia-link templates keep their text: {{w|Target|shown}} -> shown.
        wt = re.sub(r"\{\{\s*(?:w|wp|wikipedia|wikt|p|preto|bleu|vermelho|verde|azul|noir|rouge|vert|negre|vermell|verd)\s*\|([^{}|=]*)(?:\|([^{}|=]*))?\}\}",
                    lambda m: (m.group(2) or m.group(1)).strip(), wt, flags=re.I)
        # Inline quotations keep their words: {{citation|...}} -> "...".
        wt = re.sub(r"\{\{\s*(?:citation\d?|citação|cita)\s*\|([^{}|=]*)\}\}", r'"\1"', wt, flags=re.I)
        # French superscript ordinals: 1{{er}}, XX{{e}} siècle.
        wt = re.sub(r"\{\{\s*(er|re|e|ème|eme)\s*\}\}", lambda m: "e" if m.group(1).startswith(("e", "è")) and m.group(1) != "er" else m.group(1), wt)
        wt = re.sub(r"\{\{[^{}]*\}\}", "", wt)
    wt = re.sub(r"\{\|.*?\|\}", "", wt, flags=re.S)  # tables
    prev = None
    while prev != wt:                       # links, innermost first
        prev = wt
        wt = re.sub(rf"\[\[:?(?:{MEDIA_NS})\s*:[^\[\]]*\]\]", "", wt, flags=re.I)  # files, categories
        wt = re.sub(r"\[\[([^\[\]|]*)\|([^\[\]]*)\]\]", r"\2", wt)
        wt = re.sub(r"\[\[:?(?:[^\[\]|]*:)?([^\[\]|:]*)\]\]", r"\1", wt)  # [[w:Target]] -> Target
    wt = re.sub(r"\[https?://\S+\s+([^\]]*)\]", r"\1", wt)
    wt = re.sub(r"\[?https?://\S+\]?", "", wt)
    wt = wt.replace("'''", "").replace("''", "")
    lines = [l for l in wt.splitlines() if not l.lstrip().startswith(("*", "#", ":", ";", "|", "!", "{", "}"))]
    return "\n".join(lines)


def article_year(wt: str):
    head = wt[:1500]
    for m in re.finditer(r"\{\{[^{}]*\}\}", head):
        y = YEAR.search(m.group(0))
        if y:
            return int(y.group(1))
    y = YEAR.search(head)
    return int(y.group(1)) if y else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--lang", required=True)
    ap.add_argument("--raw", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--min-words", type=int, default=6)
    ap.add_argument("--max-words", type=int, default=16)
    ap.add_argument("--per-article", type=int, default=3)
    ap.add_argument("--seed", type=int, default=3)
    args = ap.parse_args()
    rng = random.Random(args.seed)
    ranks = load_ranks(args.lang)

    guard_pool(args.out, args.lang)
    pool, skipped = [], 0
    for line in Path(args.raw).read_text(encoding="utf-8").splitlines():
        art = json.loads(line)
        if any(SKIP_CATEGORY.search(c) for c in art["categories"]) or SKIP_TEMPLATE.search(art["wikitext"]):
            skipped += 1
            continue
        year = article_year(art["wikitext"])
        body = strip_wikitext(art["wikitext"])
        found = []
        k = 0
        for para in re.split(r"\n\s*\n|\n", body):
            para = para.strip()
            if not para:
                continue
            for sent in split_sentences(para, args.lang):
                k += 1
                s = clean(sent)
                if not starts_properly(s) or s[-1] not in ".!?" or BAD.search(s) or DEBRIS.search(s):
                    continue
                if s.count('"') not in (0, 2) or s.count(",") > 2:
                    continue
                toks = tokens(s)
                if not (args.min_words <= len(toks) <= args.max_words):
                    continue
                if any(len(t) > 22 for t in toks):
                    continue
                # Too many words outside the frequency list: names, jargon.
                unknown = sum(1 for t in toks if not ranks.known(t, 5))
                if unknown > 2:
                    continue
                blank = choose_blank(s, args.lang, ranks, rng)
                if not blank:
                    continue
                found.append({
                    "id": f"{args.lang}-wn-{art['pageid']}-{k}",
                    "lang": args.lang,
                    "kind": "news",
                    "text": s,
                    "blank": blank,
                    "source": {"title": art["title"], "author": "Wikinews", "year": year,
                               "url": f"https://{args.lang}.wikinews.org/?curid={art['pageid']}",
                               "license": LICENSE.get(args.lang, "")},
                    "difficulty": difficulty(s, blank, ranks),
                })
        rng.shuffle(found)
        pool += found[:args.per_article]
    pool.sort(key=lambda c: c["difficulty"])
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        for c in pool:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")
    print(f"{len(pool)} candidates written to {out} ({skipped} articles skipped by category)", file=sys.stderr)


if __name__ == "__main__":
    main()
