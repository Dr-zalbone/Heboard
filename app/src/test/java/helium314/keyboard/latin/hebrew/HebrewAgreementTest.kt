// SPDX-License-Identifier: GPL-3.0-only
package helium314.keyboard.latin.hebrew

import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/** Runs the shared agreement cases (tests/agreement_cases.tsv, also used by the Python prototype). */
class HebrewAgreementTest {
    companion object {
        val agreement: HebrewAgreement by lazy {
            val engine = HebrewEngineTest.engine
            val morph = File("src/main/assets/hebrew/morph.bin").inputStream().use { HebrewMorph.load(it, engine.lexicon) }
            val words = HebrewAgreement.parseWords(File("src/main/assets/hebrew/agreement_words.txt").readLines().asSequence())
            HebrewAgreement(engine, morph, words)
        }
    }

    @Test
    fun sharedCases() {
        val failures = mutableListOf<String>()
        var gaps = 0
        var cases = 0
        File("../tests/agreement_cases.tsv").readLines().forEach { line ->
            if (line.isEmpty() || line.startsWith("#") || line.startsWith("context\t")) return@forEach
            val (context, word, fix, tier, status, note) = line.split("\t").let { it + List(6 - it.size) { "" } }
            cases++
            val got = agreement.check(context.split(" ").filter { it.isNotEmpty() }, word)
            val gotText = got?.let { "${it.word}/${if (it.auto) "auto" else "suggest"}" } ?: "none"
            val want = if (fix.isEmpty()) "none" else "$fix/$tier"
            if (gotText != want) {
                if (status == "gap") gaps++ else failures += "$context|$word ($note): got $gotText, want $want"
            }
        }
        println("agreement cases: $cases, known gaps: $gaps")
        assertTrue(failures.joinToString("\n"), failures.isEmpty())
    }

    /** Every decision of the Python prototype on the UD corpus (python tools/agreement_eval.py --dump). */
    @Test
    fun parityWithPython() {
        val dump = File("../third_party/agreement_parity.tsv")
        if (!dump.exists()) {
            println("skipped: ${dump.path} not found (run tools/agreement_eval.py --dump)")
            return
        }
        var n = 0
        val diffs = mutableListOf<String>()
        dump.forEachLine { line ->
            if (line.isEmpty()) return@forEachLine
            val (context, word, want) = line.split("\t")
            n++
            val got = agreement.check(context.split(" ").filter { it.isNotEmpty() }, word)
                ?.let { "${it.word}/${if (it.auto) "auto" else "suggest"}" + (it.also?.let { a -> "+$a" } ?: "") } ?: "none"
            if (got != want) diffs += "$context|$word: kotlin $got, python $want"
        }
        println("parity: $n decisions, ${diffs.size} differ")
        assertTrue(diffs.take(30).joinToString("\n"), diffs.isEmpty())
    }

    @Test
    fun speed() {
        val inputs = listOf(listOf("הבנות") to "משחקים", listOf("היא") to "הלכתי", listOf("הבית") to "הגדולה",
            listOf("אמרתי", "לו") to "שהוא", listOf("הילדים", "לא") to "משחקות")
        repeat(50) { inputs.forEach { (c, w) -> agreement.check(c, w) } } // JIT warm-up
        val t = System.nanoTime()
        repeat(100) { inputs.forEach { (c, w) -> agreement.check(c, w) } }
        val ms = (System.nanoTime() - t) / 1e6 / (100 * inputs.size)
        println("agreement check: %.3f ms/word (JVM)".format(ms))
        assertTrue("too slow: $ms ms", ms < 5)
    }
}

private operator fun <T> List<T>.component6() = this[5]
