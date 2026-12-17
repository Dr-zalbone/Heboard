"""Sentence-level agreement (gender / number / person) between the word being
typed and the word before it. See docs/superpowers/plans/
2026-12-14-agreement-correction-plan.md.

check(prev_words, word) returns a Fix or None. It stays quiet whenever the
context is ambiguous; a Fix is "auto" (applied on space) only when every
condition in the plan holds, otherwise "suggest".
"""
import math
from dataclasses import dataclass
from pathlib import Path

from engine.core import Engine
from engine.morph import Morph, Reading

WORDS_FILE = Path(__file__).with_name("agreement_words.txt")


def load_words(path: Path = WORDS_FILE) -> dict[str, set[str]]:
    """Sections of agreement_words.txt (shared with the Kotlin port)."""
    out: dict[str, set[str]] = {}
    section = None
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("[") and line.endswith("]"):
            section = out.setdefault(line[1:-1], set())
        else:
            section.add(line)
    return out


WORDS = load_words()

# Words that may stand between the controller and the current word.
SKIP = WORDS["SKIP"]

# A word right before the controller that makes it an object or a
# prepositional complement ("עם הבנות משחקים" is impersonal and correct).
GOVERNORS = WORDS["GOVERNORS"]

# Words that look like nouns but are conjunctions or quantifiers when they
# open a clause ("כן מוצעות", "אולם מתוארים"): never controllers.
NOT_CONTROLLERS = WORDS["NOT_CONTROLLERS"]

# Time words are adverbials, not subjects ("השבוע מתקיימת התחרות").
TIME_WORDS = WORDS["TIME_WORDS"]

# Slang and informal words: never a controller, never corrected. Some are
# also regular Hspell forms ("סבבה" = she went around).
SLANG = WORDS["SLANG"]

# Adjectives mostly used as adverbs or particles: never corrected.
NOT_TARGETS = WORDS["NOT_TARGETS"]

# Nouns of both genders that Hspell lists with one (רוח, שמש, דרך).
DUAL_GENDER = WORDS["DUAL_GENDER"]

# Pronoun controllers: (person, gender, number); gender None = either.
PRONOUNS = {
    "אני": (1, None, "s"), "אנחנו": (1, None, "p"), "אנו": (1, None, "p"),
    "אתה": (2, "m", "s"), "את": (2, "f", "s"),
    "אתם": (2, "m", "p"), "אתן": (2, "f", "p"),
    "הוא": (3, "m", "s"), "היא": (3, "f", "s"),
    "הם": (3, "m", "p"), "הן": (3, "f", "p"),
}
AMBIGUOUS_PRONOUNS = {"את"}  # also the object marker

# Prefixes allowed on a noun controller (no ו: coordination; no
# preposition: not a subject).
CONTROLLER_PREFIXES = {"", "ה", "ש", "שה", "כש", "כשה"}
# Prefixes allowed on the current word. "ה" is the relative/definite he
# (needs a definite controller). "ש" is left out: a relative clause has
# its own subject ("הבנות שראיתי").
NOUN_TARGET_PREFIXES = {"", "ה"}
PRONOUN_TARGET_PREFIXES = {""}

# For an automatic fix the most frequent agreeing form must be 10 times
# more frequent than the next one: 20 units of log_freq.
DOMINANCE = 20


def log_freq(count: int) -> int:
    """Frequency as stored in the app's lexicon asset: 20*log10(1+count)."""
    return min(255, round(20 * math.log10(1 + count)))

END_PUNCT = ".!?;:,"

# A definite controller followed by a word that also reads as a noun
# ("הבנות משחקים": games) is still corrected; True makes it a suggestion only.
DEMOTE_DEFINITE_NOUN_READING = False


@dataclass(frozen=True)
class Fix:
    word: str
    tier: str  # "auto" | "suggest"
    # A suggestion for another reading of an ambiguous controller ("המורה":
    # a man or a woman -> אמר and אמרה). Only with tier "suggest".
    also: str | None = None


def agrees(ctrl: tuple, r: Reading) -> bool:
    feats = r.features
    # Modern Hebrew uses the masculine plural future for הן/אתן too
    # ("הן יקראו"); Hspell lists only the feminine (תקראנה).
    if r.tense == "future" and ctrl[2] == "p" and ctrl[1] == "f":
        feats = (feats[0], None, feats[2])
    return all(c is None or x is None or c == x for c, x in zip(ctrl, feats))


def _with_prefix(prefix: str, base: str) -> str:
    if prefix and base.startswith("ו") and not base.startswith("וו") \
            and not prefix.endswith("ו"):
        return prefix + "ו" + base  # Academy rule: doubled waw after a prefix
    return prefix + base


def _usable(splits, allowed):
    """Splits whose prefix fits the rule. If some split fits, the others are
    taken as spurious parses (מ+שחקים); if none fits, the word is out of
    scope (a prepositional phrase like "במשחקים")."""
    return [(p, b) for p, b in splits if p in allowed]


def _impossible_after_article(prefix: str, r: Reading) -> bool:
    """After the article ה a verb can only be a present participle
    ("הילד": ה+ילד is the child, not ה + "gave birth")."""
    if not prefix.endswith("ה"):
        return False
    # Nor a possessive form ("המורה" is not ה + "her myrrh").
    return (r.pos == "verb" and r.tense != "present") or r.suffix is not None


class Agreement:
    def __init__(self, engine: Engine, morph: Morph):
        self.engine = engine
        self.morph = morph

    # ---- controller -----------------------------------------------------
    def _controller(self, prev_words: list[str]):
        """(features list, kind, definite, demote) or None."""
        words = list(prev_words)
        if not words:
            return None
        ctrl = words.pop()
        if ctrl and ctrl[-1] in END_PUNCT:
            return None
        if ctrl in SKIP:
            if not words:
                return None
            ctrl = words.pop()
            if ctrl and ctrl[-1] in END_PUNCT:
                return None
        before = words[-1] if words else None
        if before and before[-1] in END_PUNCT:
            before = None  # clause boundary: the controller opens a clause
        if before in GOVERNORS or any(ch.isdigit() for ch in (before or "")):
            return None  # object/complement, or quantified ("84 שעות")
        if ctrl in TIME_WORDS or ctrl in SLANG or ctrl in NOT_CONTROLLERS or '"' in ctrl:
            return None  # adverbial, slang, conjunction, abbreviation (יו"ר)
        # A content word right before the controller makes it a construct
        # complement ("שירות התעסוקה הציע": the subject is שירות), part of a
        # longer noun phrase, or an object ("תשמע יריות", "לגרור את").
        # After one, a pronoun is usually a copula ("טענת קיזוז היא טענת").
        # Function words (אז, כי, אבל) are fine.
        if before and self._is_content(before):
            return None
        if ctrl in PRONOUNS:
            return [PRONOUNS[ctrl]], "pronoun", False, ctrl in AMBIGUOUS_PRONOUNS, False
        splits = self.engine.analyze(ctrl)
        # Strict here: any parse as a prepositional phrase ("לבנות" = ל+בנות)
        # or a coordination ("והבנות") means it may not be the subject.
        if not splits or any(p not in CONTROLLER_PREFIXES for p, _ in splits):
            return None
        feats, definite, has_noun = set(), False, False
        # The article parse must be the likely one: "הבנות" is ה+בנות more
        # often than הבנות (understandings), but "השלכות" is not ה+שלכות.
        def_freq = max((log_freq(self.engine.freq.get(b, 0)) for p, b in splits if p.endswith("ה")), default=-1)
        bare_freq = max((log_freq(self.engine.freq.get(b, 0)) for p, b in splits if not p.endswith("ה")), default=-1)
        likely_definite = def_freq > bare_freq
        for prefix, base in splits:
            readings = self.morph.readings.get(base)
            if not readings:
                return None  # no morphology (corpus word, particle, slang)
            definite |= prefix.endswith("ה")
            common = any(not r.proper for r in readings)
            for r in readings:
                if _impossible_after_article(prefix, r):
                    continue
                # A name that is also a common noun, with the article, is
                # the common noun ("השופטים": not the book of Judges).
                if r.proper and common and prefix.endswith("ה"):
                    continue
                # A participle after the article is nominal ("המורה" = the
                # one who teaches) and agrees like a noun.
                if r.pos == "verb" and prefix.endswith("ה") and not r.proper and not r.suffix:
                    feats.add((3, r.gender, r.number))
                    continue
                # Verbs, names, function words, possessive forms ("רובם",
                # "אמנם" = their artist) are not safe subjects.
                if r.pos in ("verb", "func") or r.proper or r.suffix:
                    return None
                if r.construct:
                    continue
                has_noun |= r.pos == "noun"
                if base in DUAL_GENDER:
                    feats.update({(3, "m", r.number), (3, "f", r.number)})
                else:
                    feats.add((3, r.gender, r.number))
        if not has_noun or not feats:
            return None
        # A definite subject at the start of a clause: a past verb right after
        # it is its predicate ("המורה אמרו" -> אמרה). Suggestion only.
        opens = before is None and likely_definite
        return sorted(feats, key=str), "noun", definite, False, opens

    def _is_content(self, w: str) -> bool:
        """True unless every parse of w is a known function word. Unknown
        words (corpus-only, foreign, names) count as content, to stay on the
        safe side."""
        splits = self.engine.analyze(w)
        if not splits:
            return True
        for _, b in splits:
            rs = self.morph.readings.get(b)
            if not rs or any(r.pos != "func" for r in rs):
                return True
        return False

    # ---- current word ---------------------------------------------------
    def check(self, prev_words: list[str], word: str) -> Fix | None:
        c = self._controller(prev_words)
        if c is None:
            return None
        ctrl_feats, kind, definite, demote, opens = c
        allowed = PRONOUN_TARGET_PREFIXES if kind == "pronoun" else NOUN_TARGET_PREFIXES

        if word in SLANG or word in NOT_TARGETS or '"' in word:
            return None
        all_splits = self.engine.analyze(word)
        for p, b in all_splits:
            rs = self.morph.readings.get(b)
            # A parse whose base is a function word (ש+לו, ש+בו, מ+חוץ) is
            # almost surely the right one: stay quiet.
            # (The article ה never precedes one: ה+לך is a spurious parse.)
            if not rs or (p != "ה" and any(r.pos == "func" for r in rs)):
                return None
            # A prefixed verb parse we don't handle (ש+ערכו: relative clause).
            if p not in allowed and any(r.pos == "verb" and r.tense != "imper" for r in rs):
                return None
            # Pronoun + definite noun: a nominal sentence ("הן הערים").
            if kind == "pronoun" and p.endswith("ה") and any(r.pos == "noun" for r in rs):
                return None
        splits = _usable(all_splits, allowed)
        if not splits:
            return None
        targets: list[tuple[str, Reading]] = []
        for prefix, base in splits:
            if "ה" in prefix and not definite:
                return None
            readings = self.morph.readings.get(base)
            if not readings:
                return None
            for r in readings:
                if _impossible_after_article(prefix, r):
                    continue
                if r.tense == "inf" or r.proper:
                    return None
                if r.tense == "imper":
                    continue
                if r.pos == "noun":
                    if kind == "pronoun":
                        if c[3]:
                            return None  # "את" + noun: object marker
                        # Could be a nominal sentence ("היא חברתי" = she is
                        # my friend, "היא חלק"): never automatic.
                        # Offer the fix as a suggestion only.
                        demote = True
                    elif not definite:
                        return None  # construct or apposition ("טרשת עורקים")
                    elif DEMOTE_DEFINITE_NOUN_READING:
                        demote = True
                    continue
                if r.construct:
                    continue
                # Nouns govern only present tense and adjectives (plan v1):
                # past/future verbs often come before their subject
                # ("השבוע התרחשה התמודדות").
                if r.pos == "verb" and kind == "noun" and r.tense != "present":
                    if any(agrees(f, r) for f in ctrl_feats):
                        return None  # "האלבום זכה": the past reading fits
                    if not (opens and r.tense == "past"):
                        continue
                if any(agrees(f, r) for f in ctrl_feats):
                    return None  # some reading already agrees
                targets.append((prefix, r))
        if not targets:
            return None
        if kind == "noun" and all(r.pos == "verb" and r.tense == "past" for _, r in targets):
            demote = True  # past after an opening subject: suggestion only

        cands: dict[str, int] = {}
        fits: dict[str, set] = {}  # which controller features each candidate agrees with
        for prefix, r in targets:
            for sib, s in self.morph.siblings(r):
                # Only real lexicon words (Hspell also lists internal forms
                # like "Lאבד"); the app's asset has only these.
                if sib in self.engine.lexicon and any(agrees(f, s) for f in ctrl_feats):
                    surface = _with_prefix(prefix, sib)
                    if surface != word:
                        cands[surface] = max(cands.get(surface, -1), log_freq(self.engine.freq.get(sib, 0)))
                        fits.setdefault(surface, set()).update(f for f in ctrl_feats if agrees(f, s))
        if not cands:
            return None
        # Highest frequency first; ties broken alphabetically (same as Kotlin).
        ranked = sorted(cands.items(), key=lambda kv: (-kv[1], kv[0]))
        best, best_freq = ranked[0]
        dominant = len(ranked) == 1 or best_freq - ranked[1][1] >= DOMINANCE
        safe_ctrl = (kind == "pronoun" and not c[3]) or (kind == "noun" and definite)
        auto = safe_ctrl and not demote and len(ctrl_feats) == 1 and dominant
        if auto:
            return Fix(best, "auto")
        # The best form for a controller reading the first one doesn't cover.
        also = next((w for w, _ in ranked[1:] if not fits[w] <= fits[best]), None)
        return Fix(best, "suggest", also)
