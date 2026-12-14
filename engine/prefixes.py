"""Hebrew prefix table, a direct port of Hspell's genprefixes.pl / PrefixBits.pl.

Each prefix gets a bitmask; a split prefix+base is legal when
mask(prefix) & mask(base) != 0, where mask(base) comes from the Hspell lexicon.
"""

PS_B = 1        # only prefixes ending in bet (e.g. "ב", "וב", "שב")
PS_L = 2        # prefixes ending in bet/kaf/lamed/mem
PS_VERB = 4     # prefixes allowed before inflected verbs (ו, ש, כש...)
PS_NONDEF = 8   # prefixes without he hayedia
PS_IMPER = 16   # only "" or "ו" (imperatives)
PS_MISC = 32
PS_ALL = 63
PS_STANDALONE = 64  # ours, not Hspell's: word valid only without a prefix


def _mask(prefix: str, k: str, b: str) -> int:
    mask = PS_MISC
    if b and b[-1] in "בכלמ":
        mask |= PS_L
    if prefix in ("ב", "וב", "שב", "ושב"):
        mask |= PS_B
    if k == "" and b == "":
        mask |= PS_VERB
    if not b.endswith("ה"):
        mask |= PS_NONDEF
    return mask


def _build(inquisitive_he: bool = False) -> dict[str, int]:
    out: dict[str, int] = {}
    ss = ("", "ה", "ש") if inquisitive_he else ("", "ש")
    for w in ("", "ו"):
        for s in ss:
            for kk in ("", "כש", "מש", "לכש"):
                for k in ("", "כ"):
                    for b in ("", "ב", "ה", "כ", "ל", "מ", "מה"):
                        if k == "כ" and b == "ה":
                            continue
                        p = w + s + kk + k + b
                        out[p] = out.get(p, 0) | _mask(p, k, b)
                for b in ("", "ב", "ל", "מ"):
                    for k in ("", "כ"):
                        p = w + s + kk + b + k
                        out[p] = out.get(p, 0) | _mask(p, k, b)
    for b in ("ב", "ל"):
        p = "מ" + b
        out[p] = out.get(p, 0) | _mask(p, "x", b)  # k="x": never PS_VERB
    out[""] |= PS_IMPER | PS_STANDALONE
    out["ו"] |= PS_IMPER
    return out


PREFIXES: dict[str, int] = _build()
MAX_PREFIX_LEN = max(map(len, PREFIXES))
