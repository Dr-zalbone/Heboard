"""Objective numbers for the engine.

1. False alarms: of the most frequent corpus words, how many does the engine
   reject? (Corpus = movie subtitles, so names/slang/typos inflate this.)
2. Synthetic typos: take frequent valid words, inject one realistic error,
   measure top-1 / top-3 accuracy and time per suggestion.

Run: python tools/benchmark.py [--words 20000] [--typos 1000] [--seed 1]
"""
import argparse
import random
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from engine import Engine  # noqa: E402
from engine.suggest import _POS, _CONFUSED  # noqa: E402

import math  # noqa: E402

NEIGHBOURS = {a: [b for b in _POS if b != a and "א" <= b <= "ת"
                  and math.dist(_POS[a], _POS[b]) < 1.3] for a in _POS}
CONFUSIONS = {}
for pair in _CONFUSED:
    a, b = tuple(pair)
    CONFUSIONS.setdefault(a, []).append(b)
    CONFUSIONS.setdefault(b, []).append(a)


def corrupt(word: str, rng: random.Random) -> str:
    i = rng.randrange(len(word))
    c = word[i]
    kind = rng.choices(["adj", "del", "ins", "swap", "conf"], [45, 15, 20, 10, 10])[0]
    if kind == "adj" and NEIGHBOURS.get(c):
        return word[:i] + rng.choice(NEIGHBOURS[c]) + word[i + 1:]
    if kind == "del" and len(word) > 2:
        return word[:i] + word[i + 1:]
    if kind == "ins" and NEIGHBOURS.get(c):
        return word[:i] + rng.choice(NEIGHBOURS[c] + [c]) + word[i:]
    if kind == "swap" and i + 1 < len(word):
        return word[:i] + word[i + 1] + word[i] + word[i + 2:]
    if kind == "conf" and CONFUSIONS.get(c):
        return word[:i] + rng.choice(CONFUSIONS[c]) + word[i + 1:]
    return corrupt(word, rng)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--words", type=int, default=20000)
    ap.add_argument("--typos", type=int, default=1000)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--corpus-min", type=int, default=None,
                    help="accept corpus words with this count (0 = Hspell only)")
    args = ap.parse_args()
    rng = random.Random(args.seed)

    t = time.perf_counter()
    e = Engine.load() if args.corpus_min is None else Engine.load(corpus_min=args.corpus_min)
    e.suggest("א")  # build the index
    print(f"load + index: {time.perf_counter() - t:.1f}s")

    top = [w for w in e.freq if len(w) > 1 and '"' not in w and "'" not in w][:args.words]
    rejected = [w for w in top if not e.is_valid(w)]
    print(f"\n[false alarms] rejected {len(rejected)}/{len(top)} "
          f"({100 * len(rejected) / len(top):.1f}%) of the top corpus words")
    print("  most frequent rejected:", " ".join(rejected[:40]))
    multi = [w for w in top if e.is_valid(w) and all(len(p) >= 2 for p, _ in e.analyze(w))]
    print(f"  accepted words that need a 2+ letter prefix: {len(multi)}, e.g. {' '.join(multi[:15])}")

    pool = [w for w in top if len(w) >= 3 and e.is_valid(w)]
    hit1 = hit3 = skipped = 0
    misses = []
    times = []
    n = 0
    while n < args.typos:
        w = rng.choice(pool)
        typo = corrupt(w, rng)
        if e.is_valid(typo):
            skipped += 1  # typo happens to be a real word: can't be caught
            continue
        n += 1
        t = time.perf_counter()
        sug = e.suggest(typo, 3)
        times.append(time.perf_counter() - t)
        hit1 += sug[:1] == [w]
        hit3 += w in sug
        if sug[:1] != [w] and len(misses) < 15:
            misses.append(f"{typo}->{sug[:1]} (want {w})")
    times.sort()
    print(f"\n[typos] {n} typos ({skipped} more produced real words and were skipped)")
    print(f"  top-1 {100 * hit1 / n:.1f}%   top-3 {100 * hit3 / n:.1f}%")
    print(f"  suggest time: median {1000 * times[len(times) // 2]:.1f}ms, "
          f"p95 {1000 * times[int(len(times) * 0.95)]:.1f}ms (Python)")
    print("  sample misses:", "; ".join(misses))


if __name__ == "__main__":
    main()
