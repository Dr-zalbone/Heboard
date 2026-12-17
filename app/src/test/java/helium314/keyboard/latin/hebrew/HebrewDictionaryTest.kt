// SPDX-License-Identifier: GPL-3.0-only
package helium314.keyboard.latin.hebrew

import helium314.keyboard.latin.NgramContext
import helium314.keyboard.latin.NgramContext.WordInfo
import helium314.keyboard.latin.SuggestedWords.SuggestedWordInfo
import helium314.keyboard.latin.common.ComposedData
import helium314.keyboard.latin.common.InputPointers
import helium314.keyboard.latin.settings.SettingsValuesForSuggestion
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.util.Locale

/**
 * The decision path from an agreement fix to what HeliBoard's Suggest sees:
 * an automatic fix must replace the typed word and carry the autocorrect flag
 * with a normalized score of 1; a suggestion must come right after the typed word.
 */
class HebrewDictionaryTest {
    private val dict = HebrewDictionary(HebrewEngineTest.engine, HebrewAgreementTest.agreement, Locale("he"))

    /** [prev] oldest first, as typed. */
    private fun suggest(typed: String, vararg prev: WordInfo): List<SuggestedWordInfo> =
        dict.getSuggestions(
            ComposedData(InputPointers(16), false, typed), NgramContext(*prev.reversedArray()),
            0L, SettingsValuesForSuggestion(false, false), 0, 1f, null
        )

    private fun w(s: String) = WordInfo(s)
    private val SuggestedWordInfo.auto get() = isKindOf(SuggestedWordInfo.KIND_CORRECTION) && isAppropriateForAutoCorrection

    @Test
    fun autoFixReplacesTypedWord() {
        val s = suggest("משחקים", w("הבנות"))
        assertEquals("משחקות", s[0].mWord)
        assertTrue(s[0].auto)
        assertFalse(s.any { it.mWord == "משחקים" })
        // Suggest.kt autocorrects when score / 1e6 * (1 - editDistance / length) >= threshold.
        val normalized = s[0].mScore / 1e6f * HebrewDictionary.autoWeight("משחקים", "משחקות")
        assertEquals(1f, normalized, 0.01f)
    }

    @Test
    fun suggestionComesAfterTypedWord() {
        val s = suggest("הולך", w("את"))
        assertEquals(listOf("הולך", "הולכת"), s.take(2).map { it.mWord })
        assertFalse(s[1].isAppropriateForAutoCorrection)
    }

    @Test
    fun ambiguousControllerOffersBothForms() {
        // מורה is a man or a woman: offer אמר and אמרה after the typed word, never autocorrect.
        val s = suggest("אמרו", w("המורה"))
        assertEquals(listOf("אמרו", "אמר", "אמרה"), s.take(3).map { it.mWord })
        assertFalse(s.any { it.isAppropriateForAutoCorrection })
    }

    @Test
    fun agreeingWordIsLeftAlone() {
        val s = suggest("משחקות", w("הבנות"))
        assertEquals("משחקות", s[0].mWord)
        assertFalse(s.any { it.isAppropriateForAutoCorrection })
    }

    @Test
    fun skipWordAndSentenceStart() {
        assertEquals("משחקות", suggest("משחקים", w("הבנות"), w("לא"))[0].mWord)
        // the controller opens the sentence
        assertEquals("משחקות", suggest("משחקים", WordInfo.BEGINNING_OF_SENTENCE_WORD_INFO, w("הבנות"))[0].mWord)
        // the previous sentence ended right before: no controller
        assertEquals("משחקים", suggest("משחקים", w("הבנות"), WordInfo.BEGINNING_OF_SENTENCE_WORD_INFO)[0].mWord)
    }

    @Test
    fun largeEditBecomesSuggestion() {
        // ילכו -> נלך: edit distance 3 of 3, HeliBoard's formula gives 0, so offer it instead.
        val s = suggest("ילכו", w("אנחנו"))
        assertEquals("ילכו", s[0].mWord)
        assertEquals("נלך", s[1].mWord)
    }
}
