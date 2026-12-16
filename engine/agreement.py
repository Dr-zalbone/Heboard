"""Sentence-level agreement (gender / number / person) between the word being
typed and the word before it. See docs/superpowers/plans/
2026-12-14-agreement-correction-plan.md.

check(prev_words, word) returns a Fix or None. It stays quiet whenever the
context is ambiguous; a Fix is "auto" (applied on space) only when every
condition in the plan holds, otherwise "suggest".
"""
from dataclasses import dataclass

from engine.core import Engine
from engine.morph import Morph, Reading

# Words that may stand between the controller and the current word.
SKIP = {"לא", "גם", "אמנם", "אכן", "כנראה", "לעולם", "שוב", "כבר", "עדיין", "עוד", "רק", "תמיד", "באמת", "ממש",
        "אף", "פעם", "אולי", "בטח", "בכלל", "די", "מאוד"}

# A word right before the controller that makes it an object or a
# prepositional complement ("עם הבנות משחקים" is impersonal and correct).
GOVERNORS = {"את", "עם", "של", "על", "אל", "אחרי", "לפני", "בשביל", "בין",
             "ליד", "אצל", "מול", "כמו", "בגלל", "עבור", "תחת", "מעל", "בלי",
             "לגבי", "אחר", "מאז", "עד", "בתוך", "מתחת", "לעומת", "כלפי",
             "נגד", "לקראת", "למען", "אודות", "כמה", "הרבה", "כל", "בכל",
             "לכל", "מכל", "ככל", "רוב", "חלק", "אחד", "אחת", "מספר"}

# Time words are adverbials, not subjects ("השבוע מתקיימת התחרות").
TIME_WORDS = {"השבוע", "היום", "השנה", "הערב", "הבוקר", "הלילה", "החודש",
              "העונה", "הפעם", "השעה", "אתמול", "מחר", "עכשיו", "כעת"}

# Slang and informal words: never a controller, never corrected. Some are
# also regular Hspell forms ("סבבה" = she went around). To become an
# editable asset shared with the Kotlin port.
SLANG = {"סבבה", "יאללה", "וואלה", "ואלה", "אחלה", "אחי", "אחותי", "כפרה",
         "נשמה", "מאמי", "תותח", "תותחית", "סחתיין", "בכיף", "אש", "פצצה",
         "חבל", "מלך", "מלכה", "גבר", "אחשלי", "דחילק", "חחח", "חחחח", "באסה",
         "סתם", "בול", "פיקס", "חלאס", "יעני", "בקטנה", "בגדול", "על הפנים"}

# Adjectives mostly used as adverbs or particles: never corrected.
NOT_TARGETS = {"פשוט", "ישר", "בדיוק", "קצת", "יחד", "ביחד", "לבד", "מהר",
               "לאט", "חזק", "קרוב", "רחוק", "יותר", "פחות", "מעט", "כמעט",
               "אחר", "אחרת", "שונה", "טוב", "רע", "נכון", "ברור", "חשוב",
               "אפשר", "מותר", "אסור", "צריך", "כדאי", "שווה", "קשה", "קל",
               "עצמו", "עצמה", "עצמם", "עצמן", "עצמי", "עצמך", "עצמנו",
               "שלו", "שלה", "שלהם", "שלהן", "שלי", "שלך", "שלנו", "שלכם"}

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

# The most frequent agreeing form must be this many times more frequent
# than the next one for an automatic fix.
DOMINANCE = 10

END_PUNCT = ".!?;:,"


@dataclass(frozen=True)
class Fix:
    word: str
    tier: str  # "auto" | "suggest"


def agrees(ctrl: tuple, r: Reading) -> bool:
    return all(c is None or x is None or c == x for c, x in zip(ctrl, r.features))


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
        if before and before[-1] not in END_PUNCT and before in GOVERNORS:
            return None

        if any(ch.isdigit() for ch in (before or "")) or ctrl in TIME_WORDS:
            return None  # quantified ("84 שעות") or an adverbial
        if ctrl in PRONOUNS:
            # After a content word, הוא/היא/הם/הן is usually a copula
            # ("טענת קיזוז היא טענת הגנה"): skip it.
            if PRONOUNS[ctrl][0] == 3 and before and before[-1] not in END_PUNCT \
                    and self._is_content(before):
                return None
            return [PRONOUNS[ctrl]], "pronoun", False, ctrl in AMBIGUOUS_PRONOUNS

        if ctrl in SLANG:
            return None
        # A content word right before a noun controller makes the controller
        # a construct complement ("שירות התעסוקה הציע": the subject is שירות),
        # part of a longer noun phrase, or an object ("תשמע יריות").
        # Function words (no morphology: אז, כי, אבל) are fine.
        if before and before[-1] not in END_PUNCT and self._is_content(before):
            return None
        splits = self.engine.analyze(ctrl)
        # Strict here: any parse as a prepositional phrase ("לבנות" = ל+בנות)
        # or a coordination ("והבנות") means it may not be the subject.
        if not splits or any(p not in CONTROLLER_PREFIXES for p, _ in splits):
            return None
        feats, definite, has_noun = set(), False, False
        for prefix, base in splits:
            readings = self.morph.readings.get(base)
            if not readings:
                return None  # no morphology (corpus word, particle, slang)
            definite |= prefix.endswith("ה")
            for r in readings:
                # Verbs, names, function words, and possessive forms
                # ("רובם", "אמנם" = their artist) are not safe subjects.
                if r.pos in ("verb", "func") or r.proper or r.suffix:
                    return None
                if r.construct:
                    continue
                has_noun |= r.pos == "noun"
                feats.add((3, r.gender, r.number))
        if not has_noun or not feats:
            return None
        return sorted(feats, key=str), "noun", definite, False

    def _is_content(self, w: str) -> bool:
        """True unless every parse of w is a known function word. Unknown
        words (corpus-only) count as content, to stay on the safe side."""
        for _, b in self.engine.analyze(w):
            rs = self.morph.readings.get(b)
            if not rs or any(r.pos != "func" for r in rs):
                return True
        return False

    # ---- current word ---------------------------------------------------
    def check(self, prev_words: list[str], word: str) -> Fix | None:
        c = self._controller(prev_words)
        if c is None:
            return None
        ctrl_feats, kind, definite, demote = c
        allowed = PRONOUN_TARGET_PREFIXES if kind == "pronoun" else NOUN_TARGET_PREFIXES

        if word in SLANG or word in NOT_TARGETS:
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
                if r.tense == "inf" or r.proper:
                    return None
                if r.tense == "imper":
                    continue
                if r.pos == "noun":
                    if kind == "pronoun" and ctrl_feats is not None and c[3]:
                        return None  # "את" + noun: object marker
                    if kind == "pronoun":
                        # Nominal sentence ("היא חברתי", "היא רופא"): the
                        # predicate noun usually matches the pronoun's number.
                        if r.number is None or r.number == ctrl_feats[0][2]:
                            demote = True
                    elif not definite:
                        demote = True  # object / apposition more plausible
                    continue
                if r.construct:
                    continue
                # Nouns govern only present tense and adjectives (plan v1):
                # past/future verbs often come before their subject
                # ("השבוע התרחשה התמודדות").
                if r.pos == "verb" and kind == "noun" and r.tense != "present":
                    if any(agrees(f, r) for f in ctrl_feats):
                        return None  # "האלבום זכה": the past reading fits
                    continue
                if any(agrees(f, r) for f in ctrl_feats):
                    return None  # some reading already agrees
                targets.append((prefix, r))
        if not targets:
            return None

        cands: dict[str, int] = {}
        for prefix, r in targets:
            for sib, s in self.morph.siblings(r):
                if any(agrees(f, s) for f in ctrl_feats):
                    surface = _with_prefix(prefix, sib)
                    if surface != word:
                        freq = self.engine.freq.get(surface) or self.engine.freq.get(sib, 0)
                        cands[surface] = max(cands.get(surface, 0), freq)
        if not cands:
            return None
        ranked = sorted(cands.items(), key=lambda kv: -kv[1])
        best, best_freq = ranked[0]
        dominant = len(ranked) == 1 or best_freq >= DOMINANCE * max(1, ranked[1][1])
        auto = not demote and len(ctrl_feats) == 1 and dominant
        return Fix(best, "auto" if auto else "suggest")
