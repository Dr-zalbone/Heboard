# Plan: sentence-level agreement correction (gender / number / person)

Status: **plan only, not started.**

## Goal
Correct agreement errors that span more than one word, e.g.
"הבנות **משחקים**" → "הבנות **משחקות**". Every word here is valid on its own,
so the single-word engine can't see the error; it shows only in context.

## What makes it feasible (checked)
- **Hspell already has the morphology.** Its generated `.hif` files (we build
  them in `tools/build_data.py`) tag every form, for example:
  `משחקים פ,הווה,רבים,ז` (verb, present, plural, masculine),
  `משחקות פ,הווה,רבים,נ`, `בנות נ,ע,רבים` (noun, feminine, plural),
  `גדולים ת,רבים,ז` (adjective). Forms of one lexeme sit in one block
  separated by `-------`, so for any form we can list its siblings
  (משחקים ↔ משחקות ↔ משחק ↔ משחקת).
- **HeliBoard already hands us the context.** `Dictionary.getSuggestions`
  receives an `NgramContext`: `getNthPrevWord(n)` and
  `isNthPrevWordBeginningOfSentence(n)`. No change to HeliBoard's input
  logic is needed for left-to-right checks.

## Approaches
1. **Rules over Hspell morphology (recommended).** If the word being typed
   disagrees with a preceding noun or pronoun, offer the sibling form that
   agrees. Small, offline, explainable, testable; reuses data we already
   build. Limited to patterns we write rules for.
2. **Word-bigram model from a sentence corpus.** It would learn that
   "הבנות משחקות" is common and "הבנות משחקים" isn't. It needs a large
   sentence corpus, it's sparse for rarer words, and it's several MB.
   Could later re-rank what approach 1 proposes.
3. **Neural model (DictaBERT etc.).** Best coverage, but too heavy for the
   phone; CLAUDE.md already rules it out for now.

## Scope (v1)
Rules where the **current** word depends on **earlier** words (that's how
typing works: the word being typed can still be changed cheaply):
- **Noun → adjective:** gender, number, definiteness ("ילדות גדולים" → "גדולות",
  "הבית הגדולה" → "הגדול").
- **Noun / pronoun subject → present-tense verb:** gender and number
  ("הבנות משחקים" → "משחקות").
- **Pronoun → past / future verb:** person, gender, number
  ("היא הלכתי" → "הלכה", "אנחנו ילכו" → "נלך").
- Window: the previous word, skipping "לא", "גם", "כבר", "עדיין" and similar
  (a short list).

## Non-goals (v1)
- Changing an **earlier** word (verb-first sentences like "משחקים הבנות").
- Long-distance agreement or relative clauses.
- Coordinated subjects ("הבנים והבנות משחקים" is correct, masculine plural):
  if the subject contains "ו" + noun, don't fire.

## Anti-goals
- **Flagging correct sentences.** It must stay quiet when unsure. Example:
  "הבנות אוהבות **משחקים**": משחקים is an object noun here; the previous word
  is a verb, so no rule applies.
- **Silently changing a valid word.** In v1 the agreeing form becomes the
  top suggestion in the middle slot, *without* autocorrect. Autocorrect on
  space could become an option later, once on-phone data shows it is reliable.

## Disambiguation rules (where most of the risk is)
- Analyze both words with the existing prefix splitter (keep the prefix,
  e.g. "וכשהבנות", "שמשחקים").
- Fire only if **no** analysis of the current word agrees with **any**
  analysis of the controller word, and the controller is unambiguous in
  gender/number (all its noun/pronoun readings agree).
- The replacement must come from the **same lexeme block** and differ only in
  the agreement features (also keep tense, construct and possessive).
  When there are several candidates, pick the most frequent.
- Words added from the corpus (not in Hspell) have no morphology: never
  fire on them.

## Steps
1. **Data (Python).** Extend `tools/build_data.py` to keep the `-d`
   descriptions: per form a list of analyses (POS, gender, number, person,
   tense, construct, possessive, lexeme id), plus lexeme id → forms.
   `engine/morph.py` loads it.
2. **Rules (Python, test first).** `engine/agreement.py` with
   `check(prev_words, word) -> suggestion | None`. Shared test file
   `tests/agreement_cases.tsv` (context, word, expected suggestion or none),
   with positive cases (above) and negative ones (coordination, object
   nouns, ambiguous controllers, slang).
3. **Measurement.** Download a Hebrew sentence corpus (e.g. Tatoeba,
   CC-BY, or OPUS OpenSubtitles monolingual) and report:
   - false alarms: rule firings on presumably correct sentences
     (target: under 1 in 1,000 sentences);
   - recall: on the same sentences with one verb/adjective's gender or
     number flipped on purpose.
   Tune the rules until the false-alarm target holds.
4. **Kotlin port.** Export the morphology as a second compact asset
   (estimate: ~1 MB gzipped; to be measured). Add `HebrewAgreement.kt`,
   call it from `HebrewDictionary.getSuggestions` with
   `ngramContext.getNthPrevWord(1..3)`, run `agreement_cases.tsv` as a JVM
   test like `cases.tsv`.
5. **On the phone.** Alpha build; collect the cases where it fired wrongly
   or missed, and add them to the test file.
6. **Later (optional).** Opt-in autocorrect for high-confidence cases;
   approach 2 as a re-ranker; correcting the previous word for verb-first
   order.

## Open questions for the user
- Suggestion only (v1 default) or autocorrect too?
- Is there a style that should never be "corrected" (e.g. deliberately
  masculine plural for mixed or general groups)?
