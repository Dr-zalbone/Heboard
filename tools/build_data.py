"""Download Hspell + a Hebrew frequency list and build the engine's data files.

Outputs (git-ignored):
  data/lexicon.tsv  word<TAB>prefix_mask   (Hspell, ~341k words)
  data/freq.tsv     word<TAB>count         (OpenSubtitles 2018, count >= MIN_COUNT)
  data/morph.tsv    word<TAB>lexeme<TAB>tags  (Hspell -d descriptions, one line per reading)

Needs perl (Git for Windows ships one), curl-free: uses urllib.
Run: python tools/build_data.py
"""
import io
import subprocess
import tarfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
THIRD = ROOT / "third_party"
DATA = ROOT / "data"

HSPELL_URL = "http://hspell.ivrix.org.il/hspell-1.4.tar.gz"
FREQ_URL = "https://raw.githubusercontent.com/hermitdave/FrequencyWords/master/content/2018/he/he_full.txt"
MIN_COUNT = 2

# Inflection files whose lines carry morphological descriptions.
MORPH_HIFS = ["milot.hif", "nouns.hif", "verbs.hif", "shemp.hif", "biza-nouns.hif",
              "biza-verbs.hif", "extrawords.hif"]

HIFS = ["milot.hif", "extrawords.hif", "biza-verbs.hif", "biza-nouns.hif",
        "nouns.hif", "verbs.hif", "shemp.hif"]


def download(url: str, dest: Path) -> Path:
    if not dest.exists():
        print(f"downloading {url}")
        dest.write_bytes(urllib.request.urlopen(url).read())
    return dest


def perl(args, cwd, stdin=None) -> bytes:
    return subprocess.run(["perl", "-I.", *args], cwd=cwd, input=stdin,
                          capture_output=True, check=True).stdout


def build_lexicon() -> None:
    src = THIRD / "hspell-1.4"
    if not src.exists():
        tgz = download(HSPELL_URL, THIRD / "hspell-1.4.tar.gz")
        with tarfile.open(tgz) as t:
            t.extractall(THIRD, filter="data")
    print("generating Hspell inflections (takes a minute)")
    (src / "nouns.hif").write_bytes(perl(["wolig.pl", "-d", "wolig.dat"], src))
    verbs = perl(["woo", "-d", "woo.dat"], src)  # also writes shemp.dat
    # Hspell default build drops "fatverb" lines (those containing '+').
    (src / "verbs.hif").write_bytes(b"".join(
        l for l in io.BytesIO(verbs) if b"+" not in l))
    (src / "shemp.hif").write_bytes(perl(["wolig.pl", "-d", "shemp.dat"], src))
    merged = b"".join((src / h).read_bytes() for h in HIFS)
    words = perl(["pmerge", "-p", "prefixes.bin"], src, stdin=merged)
    masks = (src / "prefixes.bin").read_bytes()
    lines = words.decode("iso-8859-8").splitlines()
    assert len(lines) == len(masks), (len(lines), len(masks))
    DATA.mkdir(exist_ok=True)
    with open(DATA / "lexicon.tsv", "w", encoding="utf-8", newline="\n") as f:
        for w, m in zip(lines, masks):
            f.write(f"{w}\t{m}\n")
    print(f"lexicon.tsv: {len(lines)} words")


def build_morph() -> None:
    """Keep Hspell's per-form descriptions (e.g. "פ,הווה,רבים,נ").
    Forms of one lexeme sit in one block between "-----" lines; the lexeme id
    is <file>:<block>, so siblings of a form share an id."""
    src = THIRD / "hspell-1.4"
    n = 0
    with open(DATA / "morph.tsv", "w", encoding="utf-8", newline="\n") as out:
        for name in MORPH_HIFS:
            block = 0
            text = (src / name).read_bytes().decode("iso-8859-8")
            for line in text.splitlines():
                line = line.strip()
                if line.startswith("---"):
                    block += 1
                    continue
                if not line or line.startswith("#"):
                    continue
                word, _, tags = line.partition(" ")
                if not tags.strip():
                    if name != "milot.hif":
                        continue  # bare word, no description
                    tags = "-"  # function word (particle, pronoun, preposition)
                out.write(f"{word}\t{name.removesuffix('.hif')}:{block}\t{tags}\n")
                n += 1
    print(f"morph.tsv: {n} readings")


def build_freq() -> None:
    raw = download(FREQ_URL, THIRD / "he_full.txt")
    n = 0
    with open(raw, encoding="utf-8") as fin, \
            open(DATA / "freq.tsv", "w", encoding="utf-8", newline="\n") as fout:
        for line in fin:
            word, _, count = line.rstrip("\n").rpartition(" ")
            if int(count) < MIN_COUNT:
                break  # file is sorted by count
            if all("א" <= c <= "ת" or c in "\"'" for c in word):
                fout.write(f"{word}\t{count}\n")
                n += 1
    print(f"freq.tsv: {n} words")


if __name__ == "__main__":
    THIRD.mkdir(exist_ok=True)
    DATA.mkdir(exist_ok=True)
    build_lexicon()
    build_morph()
    build_freq()
