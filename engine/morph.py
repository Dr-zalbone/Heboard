"""Hspell morphology: per-form readings and lexeme siblings (data/morph.tsv)."""
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

from engine.core import DATA

# Hspell person tags -> (person, gender, number); gender None = either.
PERSON = {
    "אני": (1, None, "s"), "אנו": (1, None, "p"),
    "אתה": (2, "m", "s"), "את": (2, "f", "s"),
    "אתם": (2, "m", "p"), "אתן": (2, "f", "p"),
    "הוא": (3, "m", "s"), "היא": (3, "f", "s"),
    "הם": (3, "m", "p"), "הן": (3, "f", "p"),
}
_TENSE = {"הווה": "present", "עבר": "past", "עתיד": "future",
          "מקור": "inf", "ציווי": "imper"}


@dataclass(frozen=True)
class Reading:
    lexeme: str
    pos: str                # noun | adj | verb | func (function word)
    gender: str | None      # m | f | None
    number: str | None      # s | p | None
    person: int | None      # 1..3 for past/future verbs
    tense: str | None       # present | past | future | inf | imper
    construct: bool
    suffix: str | None      # possessive / pronominal suffix tag, kept as is
    proper: bool

    @property
    def features(self) -> tuple:
        return (self.person, self.gender, self.number)

    def frame(self) -> tuple:
        """Everything except agreement features: siblings must share it."""
        return (self.lexeme, self.pos, self.tense, self.construct, self.suffix)


def parse(lexeme: str, tags: str) -> Reading:
    t = [x for x in tags.strip().split(",") if x]
    if t == ["-"]:
        return Reading(lexeme, "func", None, None, None, None, False, None, False)
    pos = "verb" if "פ" in t else "adj" if "ת" in t else "noun"
    gender = "m" if "ז" in t else "f" if "נ" in t else None
    number = "s" if "יחיד" in t else "p" if "רבים" in t else None
    tense = next((_TENSE[x] for x in t if x in _TENSE), None)
    person = None
    for x in t:
        if x in PERSON:
            person, gender, number = PERSON[x]
    suffix = next((x for x in t if "/" in x), None)
    return Reading(lexeme, pos, gender, number, person, tense,
                   "סמיכות" in t, suffix, "פרטי" in t)


class Morph:
    def __init__(self):
        self.readings: dict[str, list[Reading]] = defaultdict(list)
        self.lexemes: dict[str, list[tuple[str, Reading]]] = defaultdict(list)

    def add(self, word: str, lexeme: str, tags: str) -> None:
        r = parse(lexeme, tags)
        self.readings[word].append(r)
        self.lexemes[lexeme].append((word, r))

    @classmethod
    def load(cls, data_dir: Path = DATA) -> "Morph":
        m = cls()
        with open(data_dir / "morph.tsv", encoding="utf-8") as f:
            for line in f:
                word, lexeme, tags = line.rstrip("\n").split("\t")
                m.add(word, lexeme, tags)
        return m

    def siblings(self, r: Reading) -> list[tuple[str, Reading]]:
        """Forms of r's lexeme with the same frame (differ only in agreement)."""
        fr = r.frame()
        return [(w, s) for w, s in self.lexemes[r.lexeme] if s.frame() == fr]


# ---- compact encoding for the app asset (decoded by HebrewMorph.kt) -------
# bits 0-1 pos, 2-3 gender, 4-5 number, 6-7 person, 8-10 tense,
# 11 construct, 12 proper, 13-17 suffix (index into SUFFIXES, 0 = none)
POS_CODES = ["noun", "adj", "verb", "func"]
GENDER_CODES = [None, "m", "f"]
NUMBER_CODES = [None, "s", "p"]
TENSE_CODES = [None, "present", "past", "future", "inf", "imper"]
SUFFIXES = [None] + [f"{k}/{p}" for k in ("של", "כינוי") for p in
                     ("אני", "אנחנו", "אנו", "אתה", "את", "אתם", "אתן", "הוא", "היא", "הם", "הן")]


def encode(r: Reading) -> int:
    return (POS_CODES.index(r.pos)
            | GENDER_CODES.index(r.gender) << 2
            | NUMBER_CODES.index(r.number) << 4
            | (r.person or 0) << 6
            | TENSE_CODES.index(r.tense) << 8
            | int(r.construct) << 11
            | int(r.proper) << 12
            | SUFFIXES.index(r.suffix) << 13)
