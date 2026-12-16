"""Export the engine lexicon (Hspell + corpus supplement) as a binary trie
for the Android app: app/src/main/assets/hebrew/lexicon.bin (gzip data; no .gz
extension because the Android packager handles .gz assets specially)

Format (big-endian, gzip-compressed):
  magic "HEB1", int32 nodeCount, then per-node arrays in BFS order:
  u16 char[n], int32 firstChild[n] (-1 = none), u16 childCount[n],
  u8 mask[n] (0 = not a word end), u8 freq[n] (round(20*log10(1+count)), 0..255)
Node 0 is the root (char 0). Children of a node are contiguous and sorted.

Also writes, for the agreement checker:
  morph.bin (gzip data): magic "HEM1", int32 readingCount, then int32 arrays
    node[n] (lexicon trie node of the form), tags[n] (engine.morph.encode),
    lexeme[n] (lexeme index); sorted by lexeme, so the forms of one lexeme
    (its siblings) are contiguous.
  agreement_words.txt: copy of engine/agreement_words.txt.

Run after tools/build_data.py:  python tools/export_asset.py
"""
import gzip
import math
import shutil
import struct
import sys
from array import array
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from engine import Engine  # noqa: E402
from engine.morph import Morph, encode  # noqa: E402

ASSETS = ROOT / "app" / "src" / "main" / "assets" / "hebrew"
OUT = ASSETS / "lexicon.bin"
MORPH_OUT = ASSETS / "morph.bin"
WORDS_SRC = ROOT / "engine" / "agreement_words.txt"


def main():
    e = Engine.load()
    words = sorted(e.lexicon)
    # Build a dict-of-dicts trie, then flatten breadth-first so siblings are contiguous.
    root: dict = {}
    for w in words:
        node = root
        for c in w:
            node = node.setdefault(c, {})
        node[""] = w  # word-end marker
    chars, first, count, mask, freq = (array("H"), array("i"), array("H"),
                                       array("B"), array("B"))
    queue = [("\0", root)]
    head = 0
    node_of: dict[str, int] = {}
    while head < len(queue):
        c, node = queue[head]
        head += 1
        kids = sorted(k for k in node if k)
        chars.append(ord(c))
        first.append(len(queue) if kids else -1)
        count.append(len(kids))
        w = node.get("")
        if w:
            node_of[w] = head - 1
        mask.append(e.lexicon[w] if w else 0)
        freq.append(min(255, round(20 * math.log10(1 + e.freq.get(w, 0)))) if w else 0)
        queue.extend((k, node[k]) for k in kids)
    n = len(chars)
    for a in (chars, first, count):
        if sys.byteorder == "little":
            a.byteswap()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT, "wb") as raw, gzip.GzipFile(fileobj=raw, mode="wb", compresslevel=9, mtime=0) as f:
        f.write(b"HEB1" + struct.pack(">i", n))
        for a in (chars, first, count, mask, freq):
            f.write(a.tobytes())
    print(f"{len(words)} words, {n} nodes -> {OUT.relative_to(ROOT)} "
          f"({OUT.stat().st_size / 1e6:.1f} MB)")
    export_morph(node_of)
    shutil.copyfile(WORDS_SRC, ASSETS / WORDS_SRC.name)


def export_morph(node_of: dict[str, int]) -> None:
    m = Morph.load()
    lexemes: dict[str, int] = {}
    rows = []  # (lexeme index, order, node, tags)
    missing = 0
    for lex, forms in m.lexemes.items():
        li = lexemes.setdefault(lex, len(lexemes))
        for w, r in forms:
            node = node_of.get(w)
            if node is None:
                missing += 1  # not in the lexicon (e.g. a dropped Hspell form)
                continue
            rows.append((li, len(rows), node, encode(r)))
    rows.sort()
    nodes, tags, lexs = array("i"), array("i"), array("i")
    for li, _, node, t in rows:
        nodes.append(node)
        tags.append(t)
        lexs.append(li)
    for a in (nodes, tags, lexs):
        if sys.byteorder == "little":
            a.byteswap()
    with open(MORPH_OUT, "wb") as raw, gzip.GzipFile(fileobj=raw, mode="wb", compresslevel=9, mtime=0) as f:
        f.write(b"HEM1" + struct.pack(">i", len(rows)))
        for a in (nodes, tags, lexs):
            f.write(a.tobytes())
    print(f"{len(rows)} readings ({missing} forms not in lexicon) -> "
          f"{MORPH_OUT.relative_to(ROOT)} ({MORPH_OUT.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
