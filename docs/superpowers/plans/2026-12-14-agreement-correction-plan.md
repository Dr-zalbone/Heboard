# Plan: sentence-level agreement correction (gender / number / person)

Status: **steps 1–4 done (alpha2).** Python rules + Kotlin port with full parity; corpus targets met (auto 1 in 11,182 sentences, suggest 1 in 1,398; 63% of swapped forms restored). Next: step 5, on the phone. See `duet.md`.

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
- **Autocorrecting where it isn't certain.** Agreement fixes *do*
  autocorrect (user decision, see below), so the bar is high: if any doubt
  remains, the agreeing form is only offered as a suggestion, never applied.
- **Policing slang.** Slang and informal words are left alone (see below).

## User decisions (2026-12-14)
- **Autocorrect: yes.** Agreement fixes are applied on space, like a typo
  fix. Backspace right after reverts it (HeliBoard's existing
  "backspace reverts autocorrect" setting, on by default).
- **Target style: standard, correct Hebrew.** No register in which wrong
  agreement should be kept.
- **Be lenient with slang.** Never fire when the controller word or the
  word being typed is:
  - a word Hspell doesn't know (corpus-only words: slang, names, loanwords;
    they have no morphology anyway);
  - in a slang list (the planned slang supplement: "חחח", "סבבה", "יאללה",
    "וואלה", "אחי"...), shipped as a small editable asset;
  - Latin script, digits, or emoji.
  The single-word engine follows the same spirit: it already accepts
  frequent corpus words, and never autocorrects a valid one.

## Two confidence tiers
- **Autocorrect** only when *all* hold: the controller is a noun or pronoun
  with one unambiguous gender/number; the controller is directly before the
  current word, or separated only by a word from the skip list; the current
  word has no agreeing reading at all; exactly one sibling form agrees (or
  one is far more frequent); and neither word is slang (above).
- **Suggestion only** (middle slot, no autocorrect) when the error is
  likely but one condition fails, e.g. the controller is two content words
  back, or two candidate forms tie.

## How it plugs into HeliBoard's autocorrect
Today `HebrewDictionary` returns a valid typed word with a high score and
offers no corrections for it. For an agreement fix it must instead:
- return the agreeing form first, flagged
  `KIND_FLAG_APPROPRIATE_FOR_AUTO_CORRECTION`, with a score above
  `mScoreLimitForAutocorrect`;
- give the typed word a score *below* that limit. Otherwise
  `Suggest.shouldBeAutoCorrected` treats it as "valid with a good score" and
  blocks the correction.
A JVM test covers this decision path, not just the engine.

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
   - false alarms, per tier: firings on presumably correct sentences
     (targets: **autocorrect tier under 1 in 5,000 sentences**, suggestion
     tier under 1 in 1,000);
   - recall: on the same sentences with one verb/adjective's gender or
     number flipped on purpose.
   Tune the rules until both targets hold. Anything that misses the
   autocorrect target moves down to the suggestion tier, not out.
4. **Kotlin port.** Export the morphology as a second compact asset
   (estimate: ~1 MB gzipped; to be measured). Add `HebrewAgreement.kt`,
   call it from `HebrewDictionary.getSuggestions` with
   `ngramContext.getNthPrevWord(1..3)`, run `agreement_cases.tsv` as a JVM
   test like `cases.tsv`.
5. **On the phone.** Alpha build; collect the cases where it fired wrongly
   or missed, and add them to the test file.
6. **Later (optional).** Approach 2 as a re-ranker; correcting the
   previous word for verb-first order.

## Open questions
None blocking. The slang list starts small and grows from on-phone use.
