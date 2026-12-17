// SPDX-License-Identifier: GPL-3.0-only
package helium314.keyboard.latin.hebrew

import helium314.keyboard.latin.hebrew.HebrewMorph.Companion.FEM
import helium314.keyboard.latin.hebrew.HebrewMorph.Companion.FUNC
import helium314.keyboard.latin.hebrew.HebrewMorph.Companion.FUTURE
import helium314.keyboard.latin.hebrew.HebrewMorph.Companion.IMPER
import helium314.keyboard.latin.hebrew.HebrewMorph.Companion.INF
import helium314.keyboard.latin.hebrew.HebrewMorph.Companion.MASC
import helium314.keyboard.latin.hebrew.HebrewMorph.Companion.NOUN
import helium314.keyboard.latin.hebrew.HebrewMorph.Companion.PLUR
import helium314.keyboard.latin.hebrew.HebrewMorph.Companion.PAST
import helium314.keyboard.latin.hebrew.HebrewMorph.Companion.PRESENT
import helium314.keyboard.latin.hebrew.HebrewMorph.Companion.SING
import helium314.keyboard.latin.hebrew.HebrewMorph.Companion.VERB
import helium314.keyboard.latin.hebrew.HebrewMorph.Reading

/**
 * Sentence-level agreement (gender / number / person) between the word being
 * typed and the word before it. Port of engine/agreement.py; both run the
 * shared tests/agreement_cases.tsv. See the Python file for the reasoning
 * behind each rule.
 */
class HebrewAgreement(private val engine: HebrewEngine, private val morph: HebrewMorph, words: Map<String, Set<String>>) {

    /** [also]: a suggestion for another reading of an ambiguous controller ("המורה": אמר and אמרה); never with [auto]. */
    data class Fix(val word: String, val auto: Boolean, val also: String? = null)

    /** Agreement features; 0 = either. */
    private data class Feats(val person: Int, val gender: Int, val number: Int)

    private class Controller(
        val feats: List<Feats>, val pronoun: Boolean, val definite: Boolean, val ambiguousPronoun: Boolean,
        /** Likely-definite noun subject opening the clause: a past verb after it is its predicate. */
        val opens: Boolean = false,
    )

    private val skip = words["SKIP"].orEmpty()
    private val governors = words["GOVERNORS"].orEmpty()
    private val notControllers = words["NOT_CONTROLLERS"].orEmpty()
    private val timeWords = words["TIME_WORDS"].orEmpty()
    private val slang = words["SLANG"].orEmpty()
    private val notTargets = words["NOT_TARGETS"].orEmpty()
    private val dualGender = words["DUAL_GENDER"].orEmpty()

    // ---- controller -------------------------------------------------------

    private fun controller(prevWords: List<String>): Controller? {
        val words = prevWords.toMutableList()
        if (words.isEmpty()) return null
        var ctrl = words.removeAt(words.lastIndex)
        if (endsWithPunct(ctrl)) return null
        if (ctrl in skip) {
            if (words.isEmpty()) return null
            ctrl = words.removeAt(words.lastIndex)
            if (endsWithPunct(ctrl)) return null
        }
        var before = words.lastOrNull()
        if (before != null && endsWithPunct(before)) before = null
        if (before != null && (before in governors || before.any { it.isDigit() })) return null
        if (ctrl in timeWords || ctrl in slang || ctrl in notControllers || '"' in ctrl) return null
        if (before != null && isContent(before)) return null
        PRONOUNS[ctrl]?.let { return Controller(listOf(it), true, false, ctrl == "את") }

        val splits = engine.analyze(ctrl)
        if (splits.isEmpty() || splits.any { it.first !in CONTROLLER_PREFIXES }) return null
        val feats = LinkedHashSet<Feats>()
        var definite = false
        var hasNoun = false
        for ((prefix, base) in splits) {
            val readings = morph.readings(base)
            if (readings.isEmpty()) return null
            if (prefix.endsWith('ה')) definite = true
            val common = readings.any { !it.proper }
            for (r in readings) {
                if (impossibleAfterArticle(prefix, r)) continue
                // A name that is also a common noun, with the article, is the common noun ("השופטים").
                if (r.proper && common && prefix.endsWith('ה')) continue
                // A participle after the article is nominal ("המורה" = the one who teaches).
                if (r.pos == VERB && prefix.endsWith('ה') && !r.proper && r.suffix == 0) {
                    feats += Feats(3, r.gender, r.number)
                    continue
                }
                if (r.pos == VERB || r.pos == FUNC || r.proper || r.suffix != 0) return null
                if (r.construct) continue
                if (r.pos == NOUN) hasNoun = true
                if (base in dualGender) {
                    feats += Feats(3, MASC, r.number)
                    feats += Feats(3, FEM, r.number)
                } else {
                    feats += Feats(3, r.gender, r.number)
                }
            }
        }
        if (!hasNoun || feats.isEmpty()) return null
        // The article parse must be the likely one: "הבנות" is ה+בנות more often
        // than הבנות (understandings), but "השלכות" is not ה+שלכות.
        val defFreq = splits.filter { it.first.endsWith('ה') }.maxOfOrNull { freq(it.second) } ?: -1
        val bareFreq = splits.filterNot { it.first.endsWith('ה') }.maxOfOrNull { freq(it.second) } ?: -1
        return Controller(feats.toList(), false, definite, false, before == null && defFreq > bareFreq)
    }

    private fun freq(w: String): Int = morph.lexicon.find(w).let { if (it < 0) 0 else morph.lexicon.freqOf(it) }

    private fun isContent(w: String): Boolean {
        val splits = engine.analyze(w)
        if (splits.isEmpty()) return true
        return splits.any { (_, b) -> morph.readings(b).let { rs -> rs.isEmpty() || rs.any { it.pos != FUNC } } }
    }

    // ---- current word -----------------------------------------------------

    fun check(prevWords: List<String>, word: String): Fix? {
        val c = controller(prevWords) ?: return null
        val allowed = if (c.pronoun) PRONOUN_TARGET_PREFIXES else NOUN_TARGET_PREFIXES
        if (word in slang || word in notTargets || '"' in word) return null

        val allSplits = engine.analyze(word)
        for ((p, b) in allSplits) {
            val rs = morph.readings(b)
            if (rs.isEmpty() || (p != "ה" && rs.any { it.pos == FUNC })) return null
            if (p !in allowed && rs.any { it.pos == VERB && it.tense != IMPER }) return null
            if (c.pronoun && p.endsWith('ה') && rs.any { it.pos == NOUN }) return null
        }
        val splits = allSplits.filter { it.first in allowed }
        if (splits.isEmpty()) return null

        var demote = false
        val targets = ArrayList<Pair<String, Reading>>()
        for ((prefix, base) in splits) {
            if ('ה' in prefix && !c.definite) return null
            val readings = morph.readings(base)
            if (readings.isEmpty()) return null
            for (r in readings) {
                if (impossibleAfterArticle(prefix, r)) continue
                if (r.tense == INF || r.proper) return null
                if (r.tense == IMPER) continue
                if (r.pos == NOUN) {
                    if (c.pronoun) {
                        if (c.ambiguousPronoun) return null // "את" + noun: object marker
                        demote = true // could be a nominal sentence ("היא חברתי")
                    } else if (!c.definite) {
                        return null // construct or apposition ("טרשת עורקים")
                    }
                    continue
                }
                if (r.construct) continue
                if (r.pos == VERB && !c.pronoun && r.tense != PRESENT) {
                    if (c.feats.any { agrees(it, r) }) return null
                    if (!(c.opens && r.tense == PAST)) continue
                }
                if (c.feats.any { agrees(it, r) }) return null
                targets += prefix to r
            }
        }
        if (targets.isEmpty()) return null
        // Past after an opening subject: suggestion only.
        if (!c.pronoun && targets.all { it.second.pos == VERB && it.second.tense == PAST }) demote = true

        val cands = HashMap<String, Int>()
        val fits = HashMap<String, MutableSet<Feats>>() // controller features each candidate agrees with
        for ((prefix, r) in targets) {
            for ((sib, s, node) in morph.siblings(r)) {
                if (c.feats.none { agrees(it, s) }) continue
                val surface = withPrefix(prefix, sib)
                if (surface == word) continue
                val f = morph.lexicon.freqOf(node)
                if (f > (cands[surface] ?: -1)) cands[surface] = f
                fits.getOrPut(surface) { HashSet() }.addAll(c.feats.filter { agrees(it, s) })
            }
        }
        if (cands.isEmpty()) return null
        val ranked = cands.entries.sortedWith(compareBy({ -it.value }, { it.key }))
        val best = ranked[0]
        val dominant = ranked.size == 1 || best.value - ranked[1].value >= DOMINANCE
        val safeController = (c.pronoun && !c.ambiguousPronoun) || (!c.pronoun && c.definite)
        if (safeController && !demote && c.feats.size == 1 && dominant) return Fix(best.key, true)
        // The best form for a controller reading the first one doesn't cover.
        val bestFits = fits.getValue(best.key)
        val also = ranked.drop(1).firstOrNull { !bestFits.containsAll(fits.getValue(it.key)) }?.key
        return Fix(best.key, false, also)
    }

    private fun agrees(ctrl: Feats, r: Reading): Boolean {
        var gender = r.gender
        // Modern Hebrew uses the masculine plural future for הן/אתן too.
        if (r.tense == FUTURE && ctrl.number == PLUR && ctrl.gender == FEM) gender = 0
        return ok(ctrl.person, r.person) && ok(ctrl.gender, gender) && ok(ctrl.number, r.number)
    }

    companion object {
        private const val END_PUNCT = ".!?;:,"
        /** 10 times more frequent, in units of HebrewLexicon.freqOf (20*log10). */
        private const val DOMINANCE = 20
        private val CONTROLLER_PREFIXES = setOf("", "ה", "ש", "שה", "כש", "כשה")
        private val NOUN_TARGET_PREFIXES = setOf("", "ה")
        private val PRONOUN_TARGET_PREFIXES = setOf("")
        private val PRONOUNS = mapOf(
            "אני" to Feats(1, 0, SING), "אנחנו" to Feats(1, 0, PLUR), "אנו" to Feats(1, 0, PLUR),
            "אתה" to Feats(2, MASC, SING), "את" to Feats(2, FEM, SING),
            "אתם" to Feats(2, MASC, PLUR), "אתן" to Feats(2, FEM, PLUR),
            "הוא" to Feats(3, MASC, SING), "היא" to Feats(3, FEM, SING),
            "הם" to Feats(3, MASC, PLUR), "הן" to Feats(3, FEM, PLUR),
        )

        private fun ok(c: Int, x: Int) = c == 0 || x == 0 || c == x
        private fun endsWithPunct(w: String) = w.isNotEmpty() && w.last() in END_PUNCT

        /** After the article ה a verb can only be a present participle. */
        /** After the article: only a present participle among verbs, and no possessive form ("המורה" is not ה + her myrrh). */
        private fun impossibleAfterArticle(prefix: String, r: Reading) =
            prefix.endsWith('ה') && ((r.pos == VERB && r.tense != PRESENT) || r.suffix != 0)

        private fun withPrefix(prefix: String, base: String) =
            if (prefix.isNotEmpty() && base.startsWith('ו') && !base.startsWith("וו") && !prefix.endsWith('ו'))
                prefix + "ו" + base
            else prefix + base

        /** Sections of agreement_words.txt (see engine/agreement_words.txt). */
        fun parseWords(lines: Sequence<String>): Map<String, Set<String>> {
            val out = HashMap<String, MutableSet<String>>()
            var section: MutableSet<String>? = null
            for (raw in lines) {
                val line = raw.trim()
                if (line.isEmpty() || line.startsWith("#")) continue
                if (line.startsWith("[") && line.endsWith("]"))
                    section = out.getOrPut(line.substring(1, line.length - 1)) { HashSet() }
                else section?.add(line)
            }
            return out
        }
    }
}
