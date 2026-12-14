"""Correction candidates: fix the base, keep the typed prefix.

Ranking = Hebrew-aware weighted edit distance - ALPHA * log10(frequency).
"""
import math
from collections import defaultdict

from engine.prefixes import PREFIXES, MAX_PREFIX_LEN

MAX_COST = 2.0
ALPHA = 0.15
SURFACE_BONUS = 0.5

# Hebrew SI-1452 layout (what Gboard/HeliBoard use), with row stagger.
_ROWS = [("/'קראטוןםפ", 0.0), ("שדגכעיחלךף", 0.25), ("זסבהנמצתץ", 0.75)]
_POS = {c: (x + off, y) for y, (row, off) in enumerate(_ROWS) for x, c in enumerate(row)}

_FINALS = {"ך": "כ", "ם": "מ", "ן": "נ", "ף": "פ", "ץ": "צ"}
_CONFUSED = {frozenset(p) for p in
             ["כח", "טת", "קכ", "אע", "וב", "סש", "אה", "כך", "צס"]}
_MATER = set("וי")  # ktiv male / haser letters


def _base(c: str) -> str:
    return _FINALS.get(c, c)


def sub_cost(a: str, b: str) -> float:
    if a == b:
        return 0.0
    if _base(a) == _base(b):
        return 0.1
    if frozenset((_base(a), _base(b))) in _CONFUSED or frozenset((a, b)) in _CONFUSED:
        return 0.4
    pa, pb = _POS.get(a), _POS.get(b)
    if pa and pb and math.dist(pa, pb) < 1.3:
        return 0.5
    return 1.0


def indel_cost(c: str, mater: float = 0.3) -> float:
    return mater if c in _MATER else 1.0


def _extra_key_cost(s: str, i: int, mater: float = 0.3) -> float:
    """Cost of a typed letter s[i] that is not in the intended word.
    Cheaper when it sits next to a neighbouring typed key (fat finger) or
    repeats it (double tap)."""
    c = indel_cost(s[i], mater)
    for j in (i - 1, i + 1):
        if 0 <= j < len(s) and (s[j] == s[i] or sub_cost(s[i], s[j]) <= 0.5):
            return min(c, 0.5)
    return c


def edit_cost(s: str, t: str, mater: float = 0.3) -> float:
    """Weighted optimal-string-alignment distance from typed s to intended t.
    `mater`: cost of adding/dropping a yod or waw (ktiv male vs haser)."""
    n, m = len(s), len(t)
    extra = [_extra_key_cost(s, i, mater) for i in range(n)]
    d = [[0.0] * (m + 1) for _ in range(n + 1)]
    for i in range(1, n + 1):
        d[i][0] = d[i - 1][0] + extra[i - 1]
    for j in range(1, m + 1):
        d[0][j] = d[0][j - 1] + indel_cost(t[j - 1], mater)
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            v = min(d[i - 1][j] + extra[i - 1],
                    d[i][j - 1] + indel_cost(t[j - 1], mater),
                    d[i - 1][j - 1] + sub_cost(s[i - 1], t[j - 1]))
            if i > 1 and j > 1 and s[i - 1] == t[j - 2] and s[i - 2] == t[j - 1]:
                v = min(v, d[i - 2][j - 2] + 0.6)
            d[i][j] = v
    return d[n][m]


def _deletes(word: str, depth: int) -> set[str]:
    out, frontier = {word}, {word}
    for _ in range(depth):
        frontier = {w[:i] + w[i + 1:] for w in frontier for i in range(len(w))}
        out |= frontier
    return out


class Suggester:
    def __init__(self, engine):
        self.e = engine
        idx = defaultdict(list)
        for w in engine.lexicon:
            for k in _deletes(w, 1):
                idx[k].append(w)
        self.index = idx

    def _surface(self, prefix: str, base: str) -> str:
        if prefix and base.startswith("ו") and not base.startswith("וו") \
                and not prefix.endswith("ו"):
            return prefix + "ו" + base
        return prefix + base

    def _log_freq(self, surface: str, base: str) -> float:
        # P(surface) ~ P(base): the corpus rarely holds every prefixed form,
        # so the base carries the weight; a seen surface form gets a bonus.
        lf = math.log10(1 + self.e.freq.get(base, 0))
        if surface != base and surface in self.e.freq:
            lf += SURFACE_BONUS
        return lf

    def scored(self, word: str) -> list[tuple[float, float, str]]:
        """(score, edit cost, surface) for every candidate, best first."""
        best: dict[str, tuple[float, float]] = {}
        for i in range(0, min(MAX_PREFIX_LEN, len(word) - 1) + 1):
            prefix, rest = word[:i], word[i:]
            pmask = PREFIXES.get(prefix)
            if pmask is None:
                continue
            seen = set()
            for k in _deletes(rest, 2):
                for base in self.index.get(k, ()):
                    if base in seen or not self.e.lexicon[base] & pmask:
                        continue
                    seen.add(base)
                    target = self._surface(prefix, base)[len(prefix):]
                    cost = edit_cost(rest, target)
                    if cost > MAX_COST:
                        continue
                    surface = prefix + target
                    score = cost - ALPHA * self._log_freq(surface, base)
                    if surface not in best or score < best[surface][0]:
                        best[surface] = (score, cost)
        return sorted((s, c, w) for w, (s, c) in best.items())

    def suggest(self, word: str, n: int = 5) -> list[str]:
        if self.e.is_valid(word):
            return []
        return [w for _, _, w in self.scored(word)[:n]]
