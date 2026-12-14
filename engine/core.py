"""Engine: Hspell lexicon + prefix analysis + suggestions."""
from pathlib import Path

from engine.prefixes import PREFIXES, MAX_PREFIX_LEN, PS_ALL, PS_STANDALONE

DATA = Path(__file__).resolve().parent.parent / "data"
# Corpus words seen at least this often count as valid even if Hspell lacks them.
CORPUS_MIN = 100
# ...unless a word this many times more frequent is one keystroke away.
TYPO_RATIO = 20


def _deletes1(w: str) -> set[str]:
    return {w} | {w[:i] + w[i + 1:] for i in range(len(w))}


def _is_hebrew(c: str) -> bool:
    return "א" <= c <= "ת"


class Engine:
    def __init__(self, lexicon: dict[str, int], freq: dict[str, int]):
        self.lexicon = lexicon   # base word -> Hspell prefix mask
        self.freq = freq         # surface word -> corpus count
        self._suggester = None

    @classmethod
    def load(cls, data_dir: Path = DATA, corpus_min: int | None = CORPUS_MIN) -> "Engine":
        def read(name):
            out = {}
            with open(data_dir / name, encoding="utf-8") as f:
                for line in f:
                    w, _, v = line.rstrip("\n").partition("\t")
                    out[w] = int(v)
            return out
        eng = cls(read("lexicon.tsv"), read("freq.tsv"))
        if corpus_min:
            eng.add_corpus_words(corpus_min)
        return eng

    def add_corpus_words(self, min_count: int) -> int:
        """Accept frequent corpus words Hspell lacks: common non-Academy
        spellings (היתה, איתך, אמא), loanwords, names, slang. They join the
        lexicon as bases that take any prefix."""
        from engine.suggest import Suggester, edit_cost
        index = Suggester(self).index  # over Hspell words only
        added = []
        for w, c in self.freq.items():
            if c < min_count:
                break  # freq.tsv is sorted by count
            if len(w) < 2 or '"' in w or "'" in w or self.is_valid(w):
                continue
            # Skip frequent typos: a much more common Hspell word one
            # keystroke away. Yod/waw spelling variants don't count as typos.
            near = {b for k in _deletes1(w) for b in index.get(k, ())}
            if any(self.freq.get(b, 0) >= TYPO_RATIO * c
                   and edit_cost(w, b, mater=1.0) <= 0.5 for b in near):
                continue
            added.append(w)
        for w in added:
            # Short words: standalone only, else they turn junk into "prefix+word".
            self.lexicon[w] = PS_ALL if len(w) >= 3 else PS_STANDALONE
        return len(added)

    # ---- analysis -------------------------------------------------------
    def analyze(self, word: str) -> list[tuple[str, str]]:
        """All legal (prefix, base) splits of `word`, mirroring hspell_check_word."""
        splits = []
        for i in range(0, min(MAX_PREFIX_LEN, len(word) - 1) + 1):
            prefix, rest = word[:i], word[i:]
            pmask = PREFIXES.get(prefix)
            if pmask is None:
                if prefix.endswith('"'):  # ה"שטיח": quote after prefix
                    pmask = PREFIXES.get(prefix[:-1])
                if pmask is None:
                    continue
            rest = rest.lstrip('"')
            if prefix and rest.startswith("ו") and not prefix.endswith("ו"):
                # Academy rule: initial waw is doubled after a prefix.
                if rest.startswith("וו") and not rest.startswith("ווו") \
                        and self.lexicon.get(rest[1:], 0) & pmask:
                    splits.append((prefix, rest[1:]))
                elif rest.startswith("וו") and self.lexicon.get(rest, 0) & pmask:
                    splits.append((prefix, rest))
                continue
            if self.lexicon.get(rest, 0) & pmask:
                splits.append((prefix, rest))
        return splits

    def is_valid(self, word: str) -> bool:
        if not any(_is_hebrew(c) for c in word):
            return True
        # prefix followed by a non-word (number, maqaf...), e.g. "ב-2000"
        head = word.split("-")[0]
        if head != word and head in PREFIXES:
            return True
        return bool(self.analyze(word))

    # ---- suggestions ----------------------------------------------------
    def suggest(self, word: str, n: int = 5) -> list[str]:
        if self._suggester is None:
            from engine.suggest import Suggester
            self._suggester = Suggester(self)
        return self._suggester.suggest(word, n)
