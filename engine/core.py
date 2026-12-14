"""Engine: Hspell lexicon + prefix analysis + suggestions."""
from pathlib import Path

from engine.prefixes import PREFIXES, MAX_PREFIX_LEN

DATA = Path(__file__).resolve().parent.parent / "data"


def _is_hebrew(c: str) -> bool:
    return "א" <= c <= "ת"


class Engine:
    def __init__(self, lexicon: dict[str, int], freq: dict[str, int]):
        self.lexicon = lexicon   # base word -> Hspell prefix mask
        self.freq = freq         # surface word -> corpus count
        self._suggester = None

    @classmethod
    def load(cls, data_dir: Path = DATA) -> "Engine":
        def read(name):
            out = {}
            with open(data_dir / name, encoding="utf-8") as f:
                for line in f:
                    w, _, v = line.rstrip("\n").partition("\t")
                    out[w] = int(v)
            return out
        return cls(read("lexicon.tsv"), read("freq.tsv"))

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
