// SPDX-License-Identifier: GPL-3.0-only
package helium314.keyboard.latin.hebrew

import kotlin.math.hypot
import kotlin.math.min

/**
 * Prefix-aware Hebrew spell engine (port of the Python prototype in engine/).
 * - [isValid]: a word is valid if some legal prefix + base split exists.
 * - [suggest]: corrections fix the base and keep the typed prefix; ranked by a
 *   Hebrew-aware weighted edit distance minus ALPHA * log10(frequency).
 */
class HebrewEngine(val lexicon: HebrewLexicon) {

    data class Candidate(val word: String, val cost: Float, val rank: Float, val isCompletion: Boolean)

    // ---- analysis ---------------------------------------------------------

    /** All legal (prefix, base) splits, mirroring hspell_check_word. */
    fun analyze(word: String): List<Pair<String, String>> {
        val out = ArrayList<Pair<String, String>>(2)
        for (i in 0..min(HebrewPrefixes.maxLength, word.length - 1)) {
            val prefix = word.substring(0, i)
            val pmask = HebrewPrefixes.masks[prefix] ?: continue
            var rest = word.substring(i)
            if (rest.startsWith('"')) rest = rest.trimStart('"')
            if (rest.isEmpty()) continue
            if (prefix.isNotEmpty() && rest[0] == 'ו' && !prefix.endsWith('ו')) {
                // Academy rule: an initial waw is doubled after a prefix.
                if (rest.startsWith("וו")) {
                    if (!rest.startsWith("ווו") && lexicon.maskOf(rest, 1) and pmask != 0)
                        out.add(prefix to rest.substring(1))
                    else if (lexicon.maskOf(rest) and pmask != 0)
                        out.add(prefix to rest)
                }
                continue
            }
            if (lexicon.maskOf(rest) and pmask != 0) out.add(prefix to rest)
        }
        return out
    }

    fun isValid(word: String): Boolean {
        if (word.none { isHebrew(it) }) return true
        val dash = word.indexOf('-')
        if (dash > 0 && HebrewPrefixes.masks.containsKey(word.substring(0, dash))) return true
        return analyze(word).isNotEmpty()
    }

    // ---- suggestions ------------------------------------------------------

    fun suggest(word: String, max: Int = 5): List<Candidate> {
        if (word.isEmpty() || word.any { !isHebrew(it) && it != '"' && it != '\'' }) return emptyList()
        val best = HashMap<String, Candidate>()
        fun offer(surface: String, cost: Float, node: Int, completion: Boolean) {
            if (surface == word) return
            val rank = cost - ALPHA * lexicon.freqOf(node) / 20f
            val old = best[surface]
            if (old == null || rank < old.rank) best[surface] = Candidate(surface, cost, rank, completion)
        }
        for (i in 0..min(HebrewPrefixes.maxLength, word.length - 1)) {
            val prefix = word.substring(0, i)
            val pmask = HebrewPrefixes.masks[prefix] ?: continue
            val rest = word.substring(i)
            val doubling = prefix.isNotEmpty() && !prefix.endsWith('ו')
            search(rest, pmask) { base, cost, node, completion ->
                if (doubling && base[0] == 'ו' && (base.length == 1 || base[1] != 'ו'))
                    offer(prefix + "ו" + base, cost + 0.3f, node, completion) // waw doubling not typed
                else offer(prefix + base, cost, node, completion)
            }
            if (doubling && rest.length > 2 && rest.startsWith("וו") && rest[2] != 'ו') {
                // doubled waw typed: match the remainder against single-waw bases
                search(rest.substring(1), pmask) { base, cost, node, completion ->
                    if (base[0] == 'ו' && (base.length == 1 || base[1] != 'ו'))
                        offer(prefix + "ו" + base, cost, node, completion)
                }
            }
        }
        // corrections first (the top one may autocorrect), then completions
        val (completions, corrections) = best.values.partition { it.isCompletion }
        return corrections.sortedBy { it.rank }.take(max) + completions.sortedBy { it.rank }.take(max)
    }

    private fun interface Sink { fun accept(base: String, cost: Float, node: Int, completion: Boolean) }

    /** Trie DFS with a weighted edit-distance DP row per depth; prunes above MAX_COST. */
    private fun search(typed: String, pmask: Int, sink: Sink) {
        val n = typed.length
        val extra = FloatArray(n) { extraKeyCost(typed, it) }
        val maxDepth = n + MAX_COMPLETION + 3
        val rows = Array(maxDepth + 1) { FloatArray(n + 1) }
        val comp = FloatArray(maxDepth + 1)
        val compExt = IntArray(maxDepth + 1)
        val path = CharArray(maxDepth)
        for (i in 1..n) rows[0][i] = rows[0][i - 1] + extra[i - 1]
        comp[0] = INF
        val allowCompletion = n >= 2

        fun visit(node: Int, depth: Int) {
            if (depth >= maxDepth) return
            val first = lexicon.firstChild[node]
            if (first < 0) return
            val count = lexicon.childCount[node].toInt() and 0xFFFF
            val prev = rows[depth]
            val cur = rows[depth + 1]
            for (child in first until first + count) {
                val c = lexicon.chars[child]
                val ins = indelCost(c)
                cur[0] = prev[0] + ins
                var rowMin = cur[0]
                for (i in 1..n) {
                    val s = typed[i - 1]
                    var v = min(prev[i] + ins, cur[i - 1] + extra[i - 1])
                    v = min(v, prev[i - 1] + subCost(s, c))
                    if (i > 1 && depth > 0 && s == path[depth - 1] && typed[i - 2] == c)
                        v = min(v, rows[depth - 1][i - 2] + 0.6f)
                    cur[i] = v
                    if (v < rowMin) rowMin = v
                }
                // completion: typed word fully consumed, extend cheaply up to MAX_COMPLETION chars
                var cv = INF
                var ce = 0
                if (allowCompletion && comp[depth] + COMPLETION_STEP < cur[n] && compExt[depth] < MAX_COMPLETION) {
                    cv = comp[depth] + COMPLETION_STEP; ce = compExt[depth] + 1
                }
                // only near-exact typed prefixes may start a completion (keeps the search small)
                val start = if (cur[n] <= MAX_COMPLETION_START) cur[n] else INF
                comp[depth + 1] = if (cv < start) cv else start
                compExt[depth + 1] = if (cv < start) ce else 0
                if (rowMin > MAX_COST && comp[depth + 1] > MAX_COST) continue
                path[depth] = c
                val m = lexicon.mask[child].toInt() and 0xFF
                if (m and pmask != 0) {
                    val exact = cur[n]
                    val completion = comp[depth + 1] < exact
                    val cost = if (completion) comp[depth + 1] else exact
                    if (cost <= MAX_COST) sink.accept(String(path, 0, depth + 1), cost, child, completion)
                }
                visit(child, depth + 1)
            }
        }
        visit(0, 0)
    }

    companion object {
        const val MAX_COST = 1.6f
        const val ALPHA = 0.15f
        const val COMPLETION_STEP = 0.05f
        const val MAX_COMPLETION = 4
        const val MAX_COMPLETION_START = 0.6f
        private const val INF = 1e9f

        fun isHebrew(c: Char) = c in 'א'..'ת'

        // Hebrew SI-1452 layout with row stagger
        private val POS: Map<Char, Pair<Float, Float>> = buildMap {
            listOf("/'קראטוןםפ" to 0f, "שדגכעיחלךף" to 0.25f, "זסבהנמצתץ" to 0.75f)
                .forEachIndexed { y, (row, off) -> row.forEachIndexed { x, c -> put(c, (x + off) to y.toFloat()) } }
        }
        private val FINALS = mapOf('ך' to 'כ', 'ם' to 'מ', 'ן' to 'נ', 'ף' to 'פ', 'ץ' to 'צ')
        private val CONFUSED = listOf("כח", "טת", "קכ", "אע", "וב", "סש", "אה", "כך", "צס")
            .map { setOf(it[0], it[1]) }.toSet()

        private fun base(c: Char) = FINALS[c] ?: c

        private const val FIRST = 'א'
        private const val LETTERS = 'ת' - 'א' + 1
        private val SUB = FloatArray(LETTERS * LETTERS) { k ->
            slowSubCost(FIRST + k / LETTERS, FIRST + k % LETTERS)
        }

        fun subCost(a: Char, b: Char): Float {
            val ia = a - FIRST; val ib = b - FIRST
            if (ia in 0 until LETTERS && ib in 0 until LETTERS) return SUB[ia * LETTERS + ib]
            return slowSubCost(a, b)
        }

        private fun slowSubCost(a: Char, b: Char): Float {
            if (a == b) return 0f
            val ba = base(a); val bb = base(b)
            if (ba == bb) return 0.1f
            if (setOf(ba, bb) in CONFUSED || setOf(a, b) in CONFUSED) return 0.4f
            val pa = POS[a]; val pb = POS[b]
            if (pa != null && pb != null && hypot(pa.first - pb.first, pa.second - pb.second) < 1.3f) return 0.5f
            return 1f
        }

        fun indelCost(c: Char) = if (c == 'ו' || c == 'י') 0.3f else 1f

        /** Cost of a typed letter that is not in the intended word: cheaper next to a neighbour key or a repeat. */
        fun extraKeyCost(s: String, i: Int): Float {
            val c = indelCost(s[i])
            for (j in intArrayOf(i - 1, i + 1)) {
                if (j in s.indices && (s[j] == s[i] || subCost(s[i], s[j]) <= 0.5f)) return min(c, 0.5f)
            }
            return c
        }
    }
}
