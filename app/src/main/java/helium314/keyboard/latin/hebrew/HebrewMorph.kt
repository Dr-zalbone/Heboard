// SPDX-License-Identifier: GPL-3.0-only
package helium314.keyboard.latin.hebrew

import java.io.DataInputStream
import java.io.InputStream
import java.nio.ByteBuffer
import java.util.zip.GZIPInputStream

/**
 * Hspell morphology (port of engine/morph.py): the readings of each lexicon
 * word and the forms of each lexeme. Built by tools/export_asset.py
 * (morph.bin); rows refer to nodes of [lexicon] and are sorted by lexeme,
 * so the forms of one lexeme are contiguous.
 */
class HebrewMorph private constructor(
    val lexicon: HebrewLexicon,
    private val rowNode: IntArray,
    private val rowTags: IntArray,
    private val rowLexeme: IntArray,
) {
    /** One analysis of a form; fields decoded from the tag bits of engine.morph.encode. */
    class Reading(val lexeme: Int, val tags: Int) {
        val pos get() = tags and 3
        val gender get() = (tags shr 2) and 3
        val number get() = (tags shr 4) and 3
        val person get() = (tags shr 6) and 3
        val tense get() = (tags shr 8) and 7
        val construct get() = (tags shr 11) and 1 == 1
        val proper get() = (tags shr 12) and 1 == 1
        val suffix get() = (tags shr 13) and 31

        /** Everything except the agreement features: siblings share it. */
        fun sameFrame(o: Reading) = lexeme == o.lexeme && (tags and FRAME_MASK) == (o.tags and FRAME_MASK)
    }

    // Row indices sorted by node, for word -> readings lookup.
    private val byNodeKeys: IntArray
    private val byNodeRows: IntArray
    // Parent of each trie node, to spell out the word of a row.
    private val parent: IntArray

    init {
        val n = rowNode.size
        val packed = LongArray(n) { (rowNode[it].toLong() shl 32) or it.toLong() }
        packed.sort()
        byNodeKeys = IntArray(n) { (packed[it] ushr 32).toInt() }
        byNodeRows = IntArray(n) { packed[it].toInt() }
        parent = IntArray(lexicon.nodeCount) { -1 }
        for (node in 0 until lexicon.nodeCount) {
            val first = lexicon.firstChild[node]
            if (first < 0) continue
            val count = lexicon.childCount[node].toInt() and 0xFFFF
            for (c in first until first + count) parent[c] = node
        }
    }

    /** All readings of [word] (a base, without prefixes); empty if none. */
    fun readings(word: CharSequence): List<Reading> {
        val node = lexicon.find(word)
        if (node < 0 || lexicon.mask[node].toInt() == 0) return emptyList()
        var i = lowerBound(byNodeKeys, node)
        if (i >= byNodeKeys.size || byNodeKeys[i] != node) return emptyList()
        val out = ArrayList<Reading>(4)
        while (i < byNodeKeys.size && byNodeKeys[i] == node) {
            val row = byNodeRows[i++]
            out += Reading(rowLexeme[row], rowTags[row])
        }
        return out
    }

    /** Forms of [r]'s lexeme with the same frame: (word, reading, trie node). */
    fun siblings(r: Reading): List<Triple<String, Reading, Int>> {
        var i = lowerBound(rowLexeme, r.lexeme)
        val out = ArrayList<Triple<String, Reading, Int>>()
        while (i < rowLexeme.size && rowLexeme[i] == r.lexeme) {
            val s = Reading(rowLexeme[i], rowTags[i])
            if (s.sameFrame(r)) out += Triple(wordOf(rowNode[i]), s, rowNode[i])
            i++
        }
        return out
    }

    private fun wordOf(node: Int): String {
        val sb = StringBuilder()
        var n = node
        while (n > 0) {
            sb.append(lexicon.chars[n])
            n = parent[n]
        }
        return sb.reverse().toString()
    }

    companion object {
        const val NOUN = 0; const val ADJ = 1; const val VERB = 2; const val FUNC = 3
        const val NONE = 0
        const val MASC = 1; const val FEM = 2
        const val SING = 1; const val PLUR = 2
        const val PRESENT = 1; const val PAST = 2; const val FUTURE = 3; const val INF = 4; const val IMPER = 5
        // pos, tense, construct and suffix bits
        private const val FRAME_MASK = 3 or (7 shl 8) or (1 shl 11) or (31 shl 13)

        private fun lowerBound(a: IntArray, key: Int): Int {
            var lo = 0
            var hi = a.size
            while (lo < hi) {
                val mid = (lo + hi) ushr 1
                if (a[mid] < key) lo = mid + 1 else hi = mid
            }
            return lo
        }

        fun load(gzipped: InputStream, lexicon: HebrewLexicon): HebrewMorph {
            val bytes = DataInputStream(GZIPInputStream(gzipped, 1 shl 16)).use { it.readBytes() }
            val buf = ByteBuffer.wrap(bytes) // big-endian
            val magic = ByteArray(4).also { buf.get(it) }
            require(String(magic, Charsets.US_ASCII) == "HEM1") { "bad Hebrew morphology file" }
            val n = buf.int
            val ints = buf.asIntBuffer()
            val node = IntArray(n).also { ints.get(it) }
            val tags = IntArray(n).also { ints.get(it) }
            val lexeme = IntArray(n).also { ints.get(it) }
            return HebrewMorph(lexicon, node, tags, lexeme)
        }
    }
}
