// SPDX-License-Identifier: GPL-3.0-only
package helium314.keyboard.latin.hebrew

import java.io.DataInputStream
import java.io.InputStream
import java.nio.ByteBuffer
import java.util.zip.GZIPInputStream

/**
 * Read-only trie of Hebrew base words with Hspell prefix masks and log frequencies.
 * Built by tools/export_asset.py; see the format description there.
 */
class HebrewLexicon private constructor(
    val chars: CharArray,
    val firstChild: IntArray,
    val childCount: ShortArray,
    val mask: ByteArray,
    val freq: ByteArray,
) {
    val nodeCount get() = chars.size

    /** Child of [node] with character [c], or -1. Children are sorted: binary search. */
    fun child(node: Int, c: Char): Int {
        var lo = firstChild[node]
        if (lo < 0) return -1
        var hi = lo + (childCount[node].toInt() and 0xFFFF) - 1
        while (lo <= hi) {
            val mid = (lo + hi) ushr 1
            val mc = chars[mid]
            when {
                mc < c -> lo = mid + 1
                mc > c -> hi = mid - 1
                else -> return mid
            }
        }
        return -1
    }

    /** Node for [word] (or a range of it), or -1. */
    fun find(word: CharSequence, start: Int = 0, end: Int = word.length): Int {
        var node = 0
        for (i in start until end) {
            node = child(node, word[i])
            if (node < 0) return -1
        }
        return node
    }

    /** Prefix mask of [word] (0 if not a word). */
    fun maskOf(word: CharSequence, start: Int = 0, end: Int = word.length): Int {
        val node = find(word, start, end)
        return if (node < 0) 0 else mask[node].toInt() and 0xFF
    }

    /** 20 * log10(1 + corpus count), 0..255. */
    fun freqOf(node: Int): Int = freq[node].toInt() and 0xFF

    companion object {
        fun load(gzipped: InputStream): HebrewLexicon {
            val bytes = DataInputStream(GZIPInputStream(gzipped, 1 shl 16)).use { it.readBytes() }
            val buf = ByteBuffer.wrap(bytes) // big-endian
            val magic = ByteArray(4).also { buf.get(it) }
            require(String(magic, Charsets.US_ASCII) == "HEB1") { "bad Hebrew lexicon file" }
            val n = buf.int
            val chars = CharArray(n).also { buf.asCharBuffer().get(it) }
            buf.position(buf.position() + 2 * n)
            val first = IntArray(n).also { buf.asIntBuffer().get(it) }
            buf.position(buf.position() + 4 * n)
            val count = ShortArray(n).also { buf.asShortBuffer().get(it) }
            buf.position(buf.position() + 2 * n)
            val mask = ByteArray(n).also { buf.get(it) }
            val freq = ByteArray(n).also { buf.get(it) }
            return HebrewLexicon(chars, first, count, mask, freq)
        }
    }
}
