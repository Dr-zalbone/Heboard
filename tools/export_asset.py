"""Export the engine lexicon (Hspell + corpus supplement) as a binary trie
for the Android app: app/src/main/assets/hebrew/lexicon.bin (gzip data; no .gz
extension because the Android packager handles .gz assets specially)

Format (big-endian, gzip-compressed):
  magic "HEB1", int32 nodeCount, then per-node arrays in BFS order:
  u16 char[n], int32 firstChild[n] (-1 = none), u16 childCount[n],
  u8 mask[n] (0 = not a word end), u8 freq[n] (round(20*log10(1+count)), 0..255)
Node 0 is the root (char 0). Children of a node are contiguous and sorted.

Run after tools/build_data.py:  python tools/export_asset.py
"""
import gzip
import math
import struct
import sys
from array import array
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from engine import Engine  # noqa: E402

OUT = ROOT / "app" / "src" / "main" / "assets" / "hebrew" / "lexicon.bin"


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
    while head < len(queue):
        c, node = queue[head]
        head += 1
        kids = sorted(k for k in node if k)
        chars.append(ord(c))
        first.append(len(queue) if kids else -1)
        count.append(len(kids))
        w = node.get("")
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


if __name__ == "__main__":
    main()
