// SPDX-License-Identifier: GPL-3.0-only
package helium314.keyboard.latin.hebrew

import android.content.Context
import helium314.keyboard.latin.NgramContext
import helium314.keyboard.latin.SuggestedWords.SuggestedWordInfo
import helium314.keyboard.latin.common.ComposedData
import helium314.keyboard.latin.dictionary.Dictionary
import helium314.keyboard.latin.settings.SettingsValuesForSuggestion
import helium314.keyboard.latin.utils.Log
import java.util.Locale
import kotlin.math.max
import kotlin.math.min

/**
 * Main dictionary for Hebrew backed by [HebrewEngine] (Hspell lexicon + prefix logic).
 *
 * Scores follow HeliBoard's conventions: autocorrect needs the
 * KIND_FLAG_APPROPRIATE_FOR_AUTO_CORRECTION flag and a normalized score
 * (score / 1e6 * (1 - editDistance / length)) above the user's threshold,
 * so the top correction's score is chosen to make its normalized score equal
 * our confidence.
 *
 * A valid word that disagrees with the previous words ("הבנות משחקים") gets
 * an agreement fix from [HebrewAgreement]: an automatic one replaces the
 * typed word in the results (HeliBoard does not autocorrect away from a
 * valid typed word with a good score), a suggestion-only one comes right
 * after it.
 */
class HebrewDictionary(
    private val engine: HebrewEngine, private val agreement: HebrewAgreement?, locale: Locale
) : Dictionary(TYPE_MAIN, locale) {

    override fun getSuggestions(
        composedData: ComposedData, ngramContext: NgramContext, proximityInfoHandle: Long,
        settingsValuesForSuggestion: SettingsValuesForSuggestion, sessionId: Int,
        weightForLocale: Float, inOutWeightOfLangModelVsSpatialModel: FloatArray?
    ): ArrayList<SuggestedWordInfo> {
        val out = ArrayList<SuggestedWordInfo>()
        val typed = composedData.mTypedWord
        if (composedData.mIsBatchMode || typed.isEmpty() || typed.none { HebrewEngine.isHebrew(it) }) return out
        val valid = engine.isValid(typed)
        var lastScore = if (valid) VALID_SCORE else Int.MAX_VALUE
        val fix = if (valid) agreementFix(ngramContext, typed) else null
        if (fix != null && fix.auto && autoWeight(typed, fix.word) > 0f) {
            // Leave the typed word out so HeliBoard may autocorrect away from it.
            lastScore = (1_000_000f / autoWeight(typed, fix.word)).toInt()
            out += info(fix.word, lastScore, SuggestedWordInfo.KIND_CORRECTION
                    or SuggestedWordInfo.KIND_FLAG_APPROPRIATE_FOR_AUTO_CORRECTION)
        } else {
            if (valid) out += info(typed, VALID_SCORE, SuggestedWordInfo.KIND_CORRECTION or SuggestedWordInfo.KIND_FLAG_EXACT_MATCH)
            if (fix != null) {
                lastScore = VALID_SCORE - 1
                out += info(fix.word, lastScore, SuggestedWordInfo.KIND_CORRECTION)
                fix.also?.let {
                    lastScore = VALID_SCORE - 2
                    out += info(it, lastScore, SuggestedWordInfo.KIND_CORRECTION)
                }
            }
        }

        val cands = engine.suggest(typed, MAX_SUGGESTIONS)
        cands.forEachIndexed { i, c ->
            if (valid && !c.isCompletion) return@forEachIndexed // never offer to "fix" a valid word
            var kind = if (c.isCompletion) SuggestedWordInfo.KIND_COMPLETION else SuggestedWordInfo.KIND_CORRECTION
            var score: Int
            if (i == 0 && !valid && !c.isCompletion) {
                var conf = max(0f, 1f - c.cost / FULL_CONFIDENCE_COST)
                val second = cands.getOrNull(1)
                if (second != null && second.rank - c.rank < AMBIGUOUS_MARGIN) conf *= 0.5f
                val weight = 1f - damerau(typed, c.word).toFloat() / c.word.length
                score = if (weight > 0f) (conf * 1_000_000f / weight).toInt() else (conf * 1_000_000f).toInt()
                if (conf > 0f) kind = kind or SuggestedWordInfo.KIND_FLAG_APPROPRIATE_FOR_AUTO_CORRECTION
            } else {
                score = ((1f - c.cost / HebrewEngine.MAX_COST) * 500_000f).toInt()
            }
            score = max(1, min(score, lastScore - 1)) // keep our ranking order
            lastScore = score
            out += info(c.word, score, kind)
        }
        return out
    }

    private fun agreementFix(ngramContext: NgramContext, typed: String): HebrewAgreement.Fix? {
        val a = agreement ?: return null
        // Oldest word first; a sentence start or an empty slot cuts the context.
        val prev = ArrayList<String>(3)
        for (n in ngramContext.prevWordCount downTo 1) {
            val w = ngramContext.getNthPrevWord(n)
            if (w.isNullOrEmpty() || ngramContext.isNthPrevWordBeginningOfSentence(n)) prev.clear()
            else prev += w.toString()
        }
        return try {
            a.check(prev, typed)
        } catch (e: Exception) {
            Log.e(TAG, "agreement check failed", e)
            null
        }
    }

    private fun info(word: String, score: Int, kind: Int) = SuggestedWordInfo(
        word, "", score, kind, this, SuggestedWordInfo.NOT_AN_INDEX, SuggestedWordInfo.NOT_A_CONFIDENCE
    )

    override fun isInDictionary(word: String): Boolean =
        word.any { HebrewEngine.isHebrew(it) } && engine.isValid(word)

    companion object {
        private const val TAG = "HebrewDictionary"
        private const val ASSET = "hebrew/lexicon.bin"
        private const val MORPH_ASSET = "hebrew/morph.bin"
        private const val WORDS_ASSET = "hebrew/agreement_words.txt"
        private const val MAX_SUGGESTIONS = 8
        private const val VALID_SCORE = 1_500_000
        /** Edit cost at which confidence reaches 0 (one plain non-adjacent substitution is 1.0). */
        private const val FULL_CONFIDENCE_COST = 1.2f
        private const val AMBIGUOUS_MARGIN = 0.15f

        @Volatile private var engine: HebrewEngine? = null
        @Volatile private var agreement: HebrewAgreement? = null

        fun isHebrew(locale: Locale) = locale.language == "he" || locale.language == "iw"

        /** Loads the engine once per process (~0.2 s); null if the asset is missing. */
        fun create(context: Context, locale: Locale): HebrewDictionary? {
            val e = engine ?: synchronized(this) {
                engine ?: try {
                    val t = System.currentTimeMillis()
                    HebrewEngine(context.assets.open(ASSET).use { HebrewLexicon.load(it) }).also {
                        Log.i(TAG, "loaded ${it.lexicon.nodeCount} nodes in ${System.currentTimeMillis() - t} ms")
                        agreement = loadAgreement(context, it)
                    }
                } catch (e: Exception) {
                    Log.e(TAG, "could not load Hebrew lexicon", e)
                    null
                }.also { engine = it }
            } ?: return null
            return HebrewDictionary(e, agreement, locale)
        }

        /** Agreement checker; null (feature off) if its assets can't be loaded. */
        private fun loadAgreement(context: Context, e: HebrewEngine): HebrewAgreement? = try {
            val t = System.currentTimeMillis()
            val morph = context.assets.open(MORPH_ASSET).use { HebrewMorph.load(it, e.lexicon) }
            val words = context.assets.open(WORDS_ASSET).bufferedReader().useLines { HebrewAgreement.parseWords(it.toList().asSequence()) }
            HebrewAgreement(e, morph, words).also {
                Log.i(TAG, "loaded agreement data in ${System.currentTimeMillis() - t} ms")
            }
        } catch (ex: Exception) {
            Log.e(TAG, "could not load Hebrew agreement data", ex)
            null
        }

        /** HeliBoard's normalized-score weight; a fix needs > 0 to autocorrect. */
        fun autoWeight(typed: String, fix: String) = 1f - damerau(typed, fix).toFloat() / fix.length

        /** Plain Damerau-Levenshtein (OSA) distance, matching what HeliBoard's native code uses. */
        fun damerau(a: String, b: String): Int {
            val d = Array(a.length + 1) { IntArray(b.length + 1) }
            for (i in 0..a.length) d[i][0] = i
            for (j in 0..b.length) d[0][j] = j
            for (i in 1..a.length) for (j in 1..b.length) {
                val cost = if (a[i - 1] == b[j - 1]) 0 else 1
                var v = min(min(d[i - 1][j] + 1, d[i][j - 1] + 1), d[i - 1][j - 1] + cost)
                if (i > 1 && j > 1 && a[i - 1] == b[j - 2] && a[i - 2] == b[j - 1]) v = min(v, d[i - 2][j - 2] + 1)
                d[i][j] = v
            }
            return d[a.length][b.length]
        }
    }
}
