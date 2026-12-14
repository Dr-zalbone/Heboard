# Hebrew spell engine prototype (Python) — design

## Why
Gboard rejects or "fixes" legitimate Hebrew words that carry prefixes, especially
stacked prefixes on common words ("ומכמה" = ו+מ+כמה) and single prefixes on rarer
words ("ואינטרפולציה"). Anything that is several words in English is at risk.
Before touching Android we prove, in Python, that Hspell's dictionary plus a
re-implementation of its prefix logic fixes this, and we get a measurable test set
that the Kotlin port must also pass.

## Goals
- `analyze(word)`: every valid prefix+base split, using Hspell's per-word prefix masks.
- `is_valid(word)`: at least one split exists.
- `suggest(word)`: corrections that fix the **base** and keep the typed prefix,
  ranked by a Hebrew-aware weighted edit distance, then corpus frequency.
- A shared test-case file (`tests/cases.tsv`) and a synthetic typo benchmark.

## Non-goals (now)
Android code, n-gram context, slang dictionary, Latin transliteration, learning.

## Anti-goals
- Rejecting a word Hspell accepts (false alarms are the whole problem).
- Auto-correcting into a different valid word when the typed word was valid.

## Data
- **Hspell 1.4** (AGPL-3.0), downloaded by `tools/build_data.py`. Its Perl
  generators (`wolig.pl`, `woo`, `pmerge`) produce ~341k words, each with a
  prefix-specifier byte (`PrefixBits.pl`: B, L, VERB, NONDEF, IMPER, MISC).
  Built without "fatverb" (Hspell's default).
- **Frequencies:** hermitdave/FrequencyWords, OpenSubtitles 2018 Hebrew
  (CC-BY-SA-4.0): conversational, close to phone typing.
- Raw downloads live in git-ignored `third_party/`; generated files in
  git-ignored `data/`. One command rebuilds both.

## Prefix logic (mirrors `libhspell.c` + `genprefixes.pl`)
- Prefix table and masks generated exactly as `genprefixes.pl` (no interrogative ה).
- A split prefix+base is valid if `mask(base) & mask(prefix) != 0`.
- Waw rule: after a non-empty prefix, a base starting with ו may appear as וו.
- A bare prefix (e.g. "ו" before a number) is accepted, as in Hspell.

## Suggestions
- Candidate search: symmetric-delete index (1 delete) over bases + up to 2
  deletes on the query, then exact weighted distance.
- Costs: final/non-final letter 0.1; כ/ח, ט/ת, ק/כ, א/ע, ו/ב, ס/ש, א/ה 0.4;
  insert/delete ו or י (ktiv male/haser) 0.3; adjacent key (Hebrew SI-1452
  layout) 0.5; transposition 0.6; other edits 1.0.
- Score = distance − α·log(freq). Frequency of the full surface form if seen,
  otherwise the base's frequency with a penalty.
- Output keeps the typed prefix; only the base changes. Plain whole-word
  correction is the empty-prefix case.

## Approaches considered
1. **Hspell data + Python/Kotlin prefix logic (chosen, per CLAUDE.md).** No native code; logic is ~100 lines.
2. Hunspell `he_IL` (derived from Hspell): prefix rules become affix flags, but
   the generated .aff is large and opaque; harder to port and tune.
3. Hspell via JNI: exact behaviour, but NDK build and no control over ranking.

## Left to the builder
File layout, exact α, candidate limits, test-set contents.

## Added during the build
- **Corpus supplement.** Hspell follows the Academy's spelling strictly, so it
  rejects very common forms like היתה, איתך, אמא, אוקיי, and names (8.9% of
  the 20k most frequent subtitle words). Corpus words seen ≥100 times join the
  lexicon as bases that take any prefix, unless a ≥20× more frequent Hspell word
  is one keystroke away (a frequent typo; yod/waw variants don't count).
  Two-letter corpus words get no prefixes (`PS_STANDALONE`), otherwise junk like
  "כמההז" parses as כמה+הז.
- Extra typed key next to a neighbouring key (or a double tap) costs 0.5, not 1.

## Results (`python tools/benchmark.py`, seed 1, 1000 one-error typos)
| | Hspell only | + corpus (default) |
|---|---|---|
| top-20k corpus words rejected | 8.9% | 0.8% |
| typos that became valid words (uncatchable) | 351 | 404 |
| top-1 / top-3 correction | 60.7% / 79.0% | 58.6% / 78.9% |
| suggest time (Python, median / p95) | 2.5 / 6.8 ms | 2.8 / 7.1 ms |

ALPHA swept 0.05–0.5 on two seeds: 0.15 is best on both; SURFACE_BONUS
barely matters. The synthetic set is one random error per word, many of them
2–4 letters, so top-1 understates real-world accuracy on longer words.
