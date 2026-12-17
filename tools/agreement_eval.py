"""Measure the agreement checker on correct sentences (step 3 of the plan).

- False alarms: firings on sentences from the Hebrew UD treebanks, which are
  presumed correct. Targets: auto tier < 1 in 5,000 sentences,
  suggest tier < 1 in 1,000.
- Recall: in the same sentences, an agreeing verb/adjective is swapped for a
  sibling form with other gender/number; how often is it caught and restored?

Corpus: git-ignored third_party/ud/*.conllu (UD_Hebrew-HTB and
UD_Hebrew-IAHLTwiki from github.com/UniversalDependencies, CC BY-NC-SA 4.0
and CC BY-SA 4.0).
Run: python tools/agreement_eval.py [-v] [--dump]
  --dump writes third_party/agreement_parity.tsv: every decision (context,
  word, result), which HebrewAgreementTest compares with the Kotlin port.
"""
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from engine import Engine  # noqa: E402
from engine.agreement import Agreement, agrees  # noqa: E402
from engine.morph import Morph  # noqa: E402

UD = Path(__file__).resolve().parent.parent / "third_party" / "ud"
DUMP = UD.parent / "agreement_parity.tsv"
STRIP = "\"'()[]{}«»“”„-–—…"


def sentences():
    for f in sorted(UD.glob("*.conllu")):
        for line in f.read_text(encoding="utf-8").splitlines():
            if line.startswith("# text = "):
                yield line[len("# text = "):]


def tokens(text: str) -> list[str]:
    """Strip quotes/brackets; keep trailing sentence punctuation on a token
    so the checker sees clause boundaries."""
    out = []
    for t in text.split():
        t = t.strip(STRIP)
        if t:
            out.append(t)
    return out


def bare(t: str) -> str:
    return t.rstrip(".,!?;:")


def main(verbose: bool, dump: bool) -> None:
    agr = Agreement(Engine.load(), Morph.load())
    rows = []

    def check(ctx, w):
        fix = agr.check(ctx, w)
        if dump:
            rows.append(f"{' '.join(ctx[-3:])}\t{w}\t{fix.word + '/' + fix.tier + ('+' + fix.also if fix.also else '') if fix else 'none'}")
        return fix

    rng = random.Random(1)
    n = 0
    fires = {"auto": [], "suggest": []}
    swaps = caught = restored = 0
    by_tier = {"auto": 0, "suggest": 0}
    for text in sentences():
        n += 1
        toks = tokens(text)
        for i in range(1, len(toks)):
            word = bare(toks[i])
            if not word or not ("א" <= word[0] <= "ת"):
                continue
            ctx = toks[:i]
            fix = check(ctx, word)
            if fix:
                fires[fix.tier].append(f"{' '.join(ctx[-3:])} [{word} → {fix.word}]  ‖ {text}")
                continue
            # recall: swap an agreeing form for a disagreeing sibling
            c = agr._controller(ctx)
            if c is None or len(c[0]) != 1:
                continue
            for p, b in agr.engine.analyze(word):
                if p:
                    continue
                for r in agr.morph.readings.get(b, ()):
                    if r.pos == "noun" or r.construct or r.tense in ("inf", "imper") \
                            or not agrees(c[0][0], r):
                        continue
                    wrong = [w for w, s in agr.morph.siblings(r)
                             if not agrees(c[0][0], s) and w != word]
                    if not wrong:
                        continue
                    bad = rng.choice(wrong)
                    swaps += 1
                    got = check(ctx, bad)
                    caught += got is not None
                    restored += got is not None and got.word == word
                    if got is not None and got.word == word:
                        by_tier[got.tier] += 1
                    break
                else:
                    continue
                break

    print(f"sentences: {n}")
    for tier, target in (("auto", 5000), ("suggest", 1000)):
        k = len(fires[tier])
        rate = n / k if k else float("inf")
        print(f"false alarms, {tier}: {k} (1 in {rate:.0f} sentences; target 1 in {target})")
    if swaps:
        print(f"recall on swapped forms: {swaps} swaps, caught {caught / swaps:.1%}, "
              f"restored exactly {restored / swaps:.1%} "
              f"(auto {by_tier['auto'] / swaps:.1%}, suggest {by_tier['suggest'] / swaps:.1%})")
    if dump:
        DUMP.write_text("\n".join(rows) + "\n", encoding="utf-8")
        print(f"wrote {len(rows)} decisions to {DUMP}")
    if verbose:
        for tier in fires:
            print(f"\n--- {tier} ---")
            for line in fires[tier]:
                print(line)


if __name__ == "__main__":
    main("-v" in sys.argv, "--dump" in sys.argv)
