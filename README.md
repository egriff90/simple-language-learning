# Sentences

A very small language-learning site: fill-in-the-blank sentences for reading
comprehension in German, Portuguese, French, Spanish and Catalan, with simple
spaced repetition.

- A sentence in the target language is shown with one word missing.
- Type the word, press Enter. You see whether you were right, the full sentence,
  its English translation, and (where the browser has a voice) hear it read aloud.
  Missing accents (or ae/oe/ue for ä/ö/ü) count as nearly right.
- Press Enter again for the next sentence.
- Cards you get wrong come back within the session and then the next day; cards
  you get right come back at growing intervals (1 day, 3 days, then roughly ×2.5).
- New sentences are drip-fed, 10 a day by default (change it in Settings).

Progress is stored in the browser (localStorage), per language and keyed by card
id. Settings has export/import so you can move it between devices.

## What's in a deck

Each deck mixes four kinds of sentence, labelled on the card:

| Kind | Source | Licence |
|---|---|---|
| Literature | Project Gutenberg books by authors who died before 1946 | public domain |
| Everyday | [Tatoeba](https://tatoeba.org), sentences by native speakers, each credited and linked | CC BY 2.0 FR |
| News | [Wikinews](https://www.wikinews.org) articles, each credited and linked | de: CC BY 2.5; pt, es, ca: CC BY 4.0; fr: CC BY-SA 4.0 |
| Practical | Notices, emails, recipes, forms, timetables and so on, written for this app by Claude | — |

The French news sentences are CC BY-SA, so a deck containing them should be shared
under the same licence. The Spanish and Portuguese Wikinews articles copied from
other outlets (20minutos, Agência Brasil), and the Catalan ones copied from Vilaweb,
are skipped because they carry different terms.

`build_deck.py` sorts each kind by difficulty (word frequency and length) and then
interleaves the kinds, so literature runs through the whole deck rather than
coming in one block.

| Deck | Cards | Literature | Everyday | News | Practical | Speech |
|---|---|---|---|---|---|---|
| German | 1287 | 653 | 245 | 162 | 227 | de-DE |
| Portuguese | 1026 | 526 | 196 | 104 | 200 | pt-PT |
| French | 1005 | 483 | 202 | 115 | 205 | fr-FR |
| Spanish | 1022 | 472 | 213 | 129 | 208 | es-ES |
| Catalan | 975 | 399 | 287 | 72 | 217 | ca-ES |

## Running it

It's a static site, but it loads its data with `fetch`, so it needs to be served
over HTTP rather than opened as a file:

```
cd simple_language_learning
python3 -m http.server 8000
```

Then open http://localhost:8000. Any static host works too.

## Layout

```
index.html, style.css, app.js     the whole app
data/languages.json               languages the app offers, with speech codes
data/<lang>/cards.json            the built decks
tools/pools/<lang>/*.jsonl        candidate sentences (lit1, lit2: Gutenberg;
                                  tatoeba; wikinews), the pool each deck is picked from
tools/curation/<lang>.tsv         the hand-checked selection: id, word to blank, English
tools/authored/<lang>.tsv         the practical sentences: register, sentence, English
tools/lexicon/<lang>.txt          modern word frequencies (OpenSubtitles, hermitdave/FrequencyWords)
tools/extract_sentences.py        Gutenberg text -> candidates (SOURCES lists the books)
tools/extract_tatoeba.py          Tatoeba export -> candidates
tools/fetch_wikinews.py           download published Wikinews articles (polite, rate-limited)
tools/extract_wikinews.py         Wikinews wikitext -> candidates
tools/show_pool.py                print a slice of a pool for review
tools/add_curation.py             append reviewed rows to a curation file (checks ids and answers)
tools/build_deck.py               curation + authored -> cards.json
tools/pt_modernise.py             19th-century Portuguese spelling -> modern
tools/textutil.py                 shared helpers (cleaning, frequency ranks, pool guard)
tools/translate_cards.py          optional: draft translations with Claude
```

Card format (`data/<lang>/cards.json`):

```json
{"id": "de-22367-00012",
 "kind": "literature",
 "cloze": "Aber nun muss ich ___.",
 "answer": "aufstehen",
 "text": "Aber nun muss ich aufstehen.",
 "translation": "But now I must get up.",
 "source": {"author": "Franz Kafka", "title": "Die Verwandlung", "year": 1915}}
```

Card ids are stable: Gutenberg, Tatoeba and Wikinews cards keep the id their
extractor gave them, and practical cards use a hash of their text. Editing a
practical sentence therefore makes it a new card.

## Literature

**German**: Eichendorff, Fontane, Goethe, the Grimms, Hauptmann, Kafka, Keller,
Kellermann, Thomas and Heinrich Mann, Musil, Rilke, Schnitzler, Spyri, Storm, Zweig.
Common pre-1996 spellings are modernised (daß → dass, wußte → wusste, Thür → Tür)
and sentences with clearly archaic forms are skipped. The answer check treats ß
and ss as equivalent.

**Portuguese**: Machado de Assis, Eça de Queirós, Aluísio Azevedo, Lima Barreto,
Camilo Castelo Branco, Júlio Dinis, Almeida Garrett, José de Alencar, Taunay.
The Gutenberg editions keep pre-1911 spelling (*annos*, *elle*, *d'aquelle*), so
`tools/pt_modernise.py` rewrites every word against a modern frequency list, and
sentences with any word that doesn't resolve are dropped. The authors are a mix of
Brazilian and Portuguese, and so are the practical sentences: each one's register
says which (e.g. "Notice · Brazil"). Speech uses a European voice; change it to
`pt-BR` in `data/languages.json` if you prefer.

**French**: Alain-Fournier, Balzac, Daudet, Dumas, Flaubert, Hugo, Leblanc,
Leroux, Loti, Maupassant, Mérimée, Proust, Renard, Sand, Stendhal, Ségur, Verne,
Voltaire, Zola. Pre-1835 spellings (avoit, enfans) are modernised. `build_deck.py`
applies French typography: œ ligatures, narrow no-break spaces before ? ! ; :, and
« » quotes.

**Spanish**: Galdós, Clarín, Pardo Bazán, Blasco Ibáñez, Valera, Alarcón,
Palacio Valdés, Unamuno, Valle-Inclán, Cervantes, Fernán Caballero, and from
Latin America Quiroga, Palma, Martí and Lugones. Pre-1952 accents (fué, á, sólo)
are modernised. The practical sentences are in Spain Spanish, to match the es-ES
voice; Tatoeba and the news add plenty of Latin American usage.

**Catalan**: Bertrana, Casellas, Coromines, Morató, Oliver, Planas i Font,
Rusiñol, Ruyra, Vayreda. Only editions in modern (post-Fabra) or near-modern
spelling are used. Pre-Fabra function words and clitics (ab, y, lo, pera, que'l,
no's) cause a sentence to be skipped rather than rewritten, and modern Catalan
punctuation drops ¿ and ¡. The practical sentences are central Catalan in current
IEC spelling (soc, dona, net).

## Building a deck (or adding a language)

1. **Literature.** Download plain-text books from Gutenberg into `raw/gutenberg/`
   as `<id>.txt`, add them to `SOURCES` in `tools/extract_sentences.py`, then
   `python3 tools/extract_sentences.py --lang fr --raw-dir raw/gutenberg --out tools/pools/fr/lit1.jsonl --max-per-book 150 --require-known`
   (`--require-known` drops sentences containing words missing from the lexicon,
   which filters out most archaic spellings and misprints).
2. **Everyday.** With the Tatoeba export (sentences, links, user languages)
   in `raw/tatoeba/`:
   `python3 tools/extract_tatoeba.py --lang fr --tatoeba-dir raw/tatoeba --out tools/pools/fr/tatoeba.jsonl --count 600`
3. **News.** `python3 tools/fetch_wikinews.py --lang fr --count 400 --out raw/wikinews/fr.jsonl`,
   then `python3 tools/extract_wikinews.py --lang fr --raw raw/wikinews/fr.jsonl --out tools/pools/fr/wikinews.jsonl`.
   Check the language's templates first: some need their text kept, and articles
   copied from other outlets need skipping.
4. **Review.** `python3 tools/show_pool.py tools/pools/fr/lit1.jsonl --start 0 --count 200`,
   write the keepers as `id | word to blank | English` lines in a scratch file,
   and append them with `python3 tools/add_curation.py fr batch.txt --section literature`.
   The extractors refuse to overwrite a pool that already has curated ids in it.
   `tools/translate_cards.py` can draft translations with Claude (needs
   `pip install anthropic` and an API key), but every row still needs checking.
5. **Practical.** Write `tools/authored/fr.tsv`: register, sentence with the
   answer in `[brackets]`, English.
6. `python3 tools/build_deck.py --lang fr`
7. Add the language to `data/languages.json` with its BCP-47 speech code.

## Audio

Uses the browser's built-in speech synthesis (`speechSynthesis`), so quality
depends on the installed voices. macOS ships voices for all five languages,
including Catalan (Montserrat; you may need to download it in System Settings →
Accessibility → Spoken Content). If no voice is found, the Listen button is
hidden. Recorded audio could be added later by putting an `audio` URL on each card.
