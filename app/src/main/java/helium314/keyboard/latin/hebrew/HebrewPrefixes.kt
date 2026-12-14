// SPDX-License-Identifier: GPL-3.0-only
package helium314.keyboard.latin.hebrew

/**
 * Hebrew prefix table, a port of Hspell's genprefixes.pl / PrefixBits.pl
 * (same logic as engine/prefixes.py in the Python prototype).
 * A split prefix+base is legal when mask(prefix) and mask(base) share a bit.
 */
object HebrewPrefixes {
    const val PS_B = 1
    const val PS_L = 2
    const val PS_VERB = 4
    const val PS_NONDEF = 8
    const val PS_IMPER = 16
    const val PS_MISC = 32
    const val PS_ALL = 63
    const val PS_STANDALONE = 64 // ours: word valid only without a prefix

    val masks: Map<String, Int> = build()
    val maxLength: Int = masks.keys.maxOf { it.length }

    private fun mask(prefix: String, k: String, b: String): Int {
        var m = PS_MISC
        if (b.isNotEmpty() && b.last() in "בכלמ") m = m or PS_L
        if (prefix == "ב" || prefix == "וב" || prefix == "שב" || prefix == "ושב") m = m or PS_B
        if (k.isEmpty() && b.isEmpty()) m = m or PS_VERB
        if (!b.endsWith("ה")) m = m or PS_NONDEF
        return m
    }

    private fun build(): Map<String, Int> {
        val out = HashMap<String, Int>()
        fun add(p: String, m: Int) { out[p] = (out[p] ?: 0) or m }
        for (w in listOf("", "ו")) for (s in listOf("", "ש")) for (kk in listOf("", "כש", "מש", "לכש")) {
            for (k in listOf("", "כ")) for (b in listOf("", "ב", "ה", "כ", "ל", "מ", "מה")) {
                if (k == "כ" && b == "ה") continue
                val p = w + s + kk + k + b
                add(p, mask(p, k, b))
            }
            for (b in listOf("", "ב", "ל", "מ")) for (k in listOf("", "כ")) {
                val p = w + s + kk + b + k
                add(p, mask(p, k, b))
            }
        }
        for (b in listOf("ב", "ל")) add("מ$b", mask("מ$b", "x", b))
        add("", PS_IMPER or PS_STANDALONE)
        add("ו", PS_IMPER)
        return out
    }
}
