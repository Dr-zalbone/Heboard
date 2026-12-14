// SPDX-License-Identifier: GPL-3.0-only
package helium314.keyboard.latin.hebrew

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/** Runs the shared test cases (tests/cases.tsv, also used by the Python prototype). */
class HebrewEngineTest {
    companion object {
        val engine: HebrewEngine by lazy {
            HebrewEngine(File("src/main/assets/hebrew/lexicon.trie.gz").inputStream().use { HebrewLexicon.load(it) })
        }
    }

    @Test
    fun sharedCases() {
        val failures = mutableListOf<String>()
        var gaps = 0
        File("../tests/cases.tsv").readLines().forEach { line ->
            if (line.isEmpty() || line.startsWith("#") || line.startsWith("input\t")) return@forEach
            val (word, valid, top, status, note) = line.split("\t")
            val problems = mutableListOf<String>()
            if (engine.isValid(word) != (valid == "1")) problems += "valid=${engine.isValid(word)}"
            if (top.isNotEmpty()) {
                val got = engine.suggest(word).firstOrNull { !it.isCompletion }?.word
                if (got != top) problems += "top=$got want $top"
            }
            if (problems.isNotEmpty()) {
                if (status == "gap") gaps++ else failures += "$word ($note): ${problems.joinToString()}"
            }
        }
        println("known gaps: $gaps")
        assertTrue(failures.joinToString("\n"), failures.isEmpty())
    }

    @Test
    fun prefixTableMatchesHspell() {
        assertEquals(true, "ומ" in HebrewPrefixes.masks)
        assertEquals(true, "וכשה" in HebrewPrefixes.masks)
        assertFalse("הה" in HebrewPrefixes.masks)
    }

    @Test
    fun completions() {
        val s = engine.suggest("ומכמ").map { it.word }
        assertTrue(s.toString(), "ומכמה" in s)
    }

    @Test
    fun speed() {
        val words = listOf("ומכמע", "וכשהגעטי", "ואינטרפולצייה", "שבביתט", "כמע", "והתכוננתנו", "ושלחנתי", "מחשבב")
        repeat(20) { words.forEach { engine.suggest(it) } } // JIT warm-up
        val t = System.nanoTime()
        repeat(10) { words.forEach { engine.suggest(it) } }
        val ms = (System.nanoTime() - t) / 1e6 / (10 * words.size)
        println("suggest: %.2f ms/word (JVM)".format(ms))
        assertTrue("too slow: $ms ms", ms < 50)
    }
}
