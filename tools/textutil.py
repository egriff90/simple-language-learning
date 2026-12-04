"""Shared helpers for the deck tools: tokenising, sentence splitting, word-frequency
ranks, difficulty scores and choosing a word to blank. Standard library only."""
import math
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LANG_NAMES = {"de": "German", "pt": "Portuguese", "fr": "French", "es": "Spanish", "ca": "Catalan"}

# A word: letters, optionally joined by apostrophes, hyphens or the Catalan middle dot (col·legi).
WORD = re.compile(r"[^\W\d_]+(?:['’·-][^\W\d_]+)*")
LETTER_BEFORE = r"(?<![^\W\d_])"
LETTER_AFTER = r"(?![^\W\d_])"

# Elided articles/pronouns that may be split off so the word after them can be blanked:
# French l'homme, qu'il; Catalan l'home, d'aigua.
ELISION = {
    "fr": re.compile(r"^(?:l|d|j|m|t|s|n|c|qu|jusqu|lorsqu|puisqu|quoiqu|presqu)['’](?=[^\W\d_])", re.I),
    "ca": re.compile(r"^(?:l|d|s|m|t|n)['’](?=[^\W\d_])", re.I),
}

UPPER = "A-ZÀ-ÖØ-Þ"
_SPLIT = re.compile(
    r"(?<=[.!?][\"“”»«’'])\s+"
    rf"|(?<=[.!?])\s+(?=[\"“„»«¿¡]*[{UPPER}])"
)
ABBREV = re.compile(
    r"\b(Dr|Hr|Frl|Fr|St|usw|bzw|z\. ?B|Nr|Mr|Mrs|u\. ?a|Kap|d\. ?h|ca|vgl|Prof|Sr|Sra|Dra|"
    r"Mme|Mlle|M|Mgr|etc|Av|Exmo|Exma|V\. ?Exa?|Ilmo|Ud|Uds|Vd|Vds|Sto|Sta|pág|núm|Jr|D|Dª|Snr|Snra|S|V|N)\.$"
)


def guard_pool(out_path, lang: str):
    """Refuse to overwrite a pool that has curated candidates: re-extracting can change
    the candidates and their ids, and curated ids must stay valid."""
    import json
    import sys
    out_path = Path(out_path)
    cur = ROOT / "tools" / "curation" / f"{lang}.tsv"
    if not out_path.exists() or not cur.exists():
        return
    curated = {l.split("\t")[0] for l in cur.read_text(encoding="utf-8").splitlines() if l and not l.startswith("#")}
    ids = {json.loads(l)["id"] for l in out_path.read_text(encoding="utf-8").splitlines() if l.strip()}
    if ids & curated:
        sys.exit(f"{out_path} has {len(ids & curated)} curated candidates; write a new pool file instead")


def tokens(s: str):
    return WORD.findall(s)


def token_spans(s: str):
    return [(m.start(), m.end(), m.group(0)) for m in WORD.finditer(s)]


def blankable_part(tok: str, lang: str):
    """The part of a token that could be blanked, or None. Strips an elided article in
    French/Catalan (l'homme -> homme); rejects other apostrophes and hyphenated forms."""
    el = ELISION.get(lang)
    if el:
        m = el.match(tok)
        if m:
            tok = tok[m.end():]
    if "'" in tok or "’" in tok or "-" in tok:
        return None
    return tok


def split_sentences(para: str, lang: str = ""):
    buf = ""
    for p in _SPLIT.split(para):
        buf = (buf + " " + p).strip() if buf else p
        if ABBREV.search(buf):
            continue
        # German ordinals: "am 16. Mai", "im 19. Jahrhundert" are not sentence ends.
        if lang == "de" and re.search(r"(?<![\d.])\d{1,2}\.$", buf):
            continue
        yield buf
        buf = ""
    if buf:
        yield buf


def normalise_quotes(s: str) -> str:
    return re.sub(r"[„“”»«]", '"', s)


def clean(s: str) -> str:
    s = normalise_quotes(s).strip()
    s = re.sub(r"\s+", " ", s)
    s = re.sub(r"\s+([,.!?;:])", r"\1", s)
    s = re.sub(r",(?=[^\W\d_])", ", ", s)
    s = s.replace("’", "'").replace("‘", "'")
    # French-style spacing inside quotes (" Oui ") -> ("Oui").
    if s.count('"') == 2:
        s = re.sub(r'"\s*([^"]*?)\s*"', r'"\1"', s)
    # Drop wrapping quotes if the whole sentence is one quotation.
    if s.startswith('"') and s.count('"') == 2 and s.endswith(('"', '."', '!"', '?"')):
        s = s.strip('"').strip()
    if s.startswith('"') and s.count('"') == 1:
        s = s[1:].strip()
    if s.endswith('"') and s.count('"') == 1:
        s = s[:-1].strip()
    return s


def starts_properly(s: str) -> bool:
    """Starts with a capital letter, allowing Spanish ¿ ¡ and an opening quote first."""
    t = s.lstrip("¿¡\"")
    return bool(t) and t[0].isupper()


class Ranks:
    """Word -> frequency rank (1 = commonest) from a 'word count' per line list."""

    def __init__(self, path):
        self.rank = {}
        self.count = {}
        with open(path, encoding="utf-8") as f:
            for i, line in enumerate(f):
                parts = line.rstrip("\n").rsplit(" ", 1)
                if len(parts) != 2:
                    continue
                w, n = parts
                if w not in self.rank:
                    self.rank[w] = len(self.rank) + 1
                    self.count[w] = int(n)
        self.unknown = len(self.rank) + 1

    def __call__(self, word: str) -> int:
        lw = word.lower()
        r = self.rank.get(lw)
        if r is None and "·" in lw:
            r = self.rank.get(lw.replace("·", ".")) or self.rank.get(lw.replace("·", ""))
        if r is None and "'" in lw:
            # The frequency lists split elisions off (c' est), so rate l'homme as homme.
            r = self.rank.get(lw.rsplit("'", 1)[1])
        return r or self.unknown

    def known(self, word: str, min_count: int = 3) -> bool:
        lw = word.lower()
        n = self.count.get(lw, 0)
        if not n and "'" in lw:
            n = self.count.get(lw.rsplit("'", 1)[1], 0)
        return n >= min_count


def load_ranks(lang: str):
    path = ROOT / "tools" / "lexicon" / f"{lang}.txt"
    return Ranks(path) if path.exists() else None


def difficulty(text: str, answer: str, ranks) -> float:
    """Higher is harder: mean log frequency rank of the words, sentence length, and
    how rare the blanked word is."""
    toks = tokens(text)
    if not toks:
        return 99.0
    mean = sum(math.log(ranks(t)) for t in toks) / len(toks)
    return round(mean + 0.15 * len(toks) + 0.25 * math.log(ranks(answer)), 3)


def choose_blank(text: str, lang: str, ranks, rng, avoid=frozenset()):
    """Suggest a word to blank: not one of the ~60 commonest words (blanking "und" or "de"
    teaches little), not rare, not a name. Returns None if nothing suits."""
    cands = []
    for i, t in enumerate(tokens(text)):
        part = blankable_part(t, lang)
        if not part or len(part) < 3 or part.lower() in avoid:
            continue
        if i > 0 and part[0].isupper() and lang != "de":
            continue
        r = ranks(part)
        if r <= 60 or not ranks.known(part, 20):
            continue
        w = 1.0 if r <= 5000 else 0.4
        if i == 0:
            w *= 0.3
        cands.append((part, w))
    if not cands:
        return None
    return rng.choices([c for c, _ in cands], weights=[w for _, w in cands], k=1)[0]


def make_cloze(text: str, answer: str):
    m = re.search(LETTER_BEFORE + re.escape(answer) + LETTER_AFTER, text)
    if not m:
        return None
    return text[: m.start()] + "___" + text[m.end():]
