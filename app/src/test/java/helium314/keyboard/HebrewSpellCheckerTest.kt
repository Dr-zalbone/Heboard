// SPDX-License-Identifier: GPL-3.0-only
package helium314.keyboard

import android.view.inputmethod.InputMethodSubtype
import android.view.textservice.SuggestionsInfo
import android.view.textservice.TextInfo
import helium314.keyboard.latin.settings.Settings
import helium314.keyboard.latin.spellcheck.AndroidSpellCheckerService
import helium314.keyboard.latin.spellcheck.AndroidSpellCheckerSession
import org.junit.runner.RunWith
import org.robolectric.Robolectric
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config
import org.robolectric.annotation.Implementation
import org.robolectric.annotation.Implements
import org.robolectric.shadows.ShadowInputMethodManager
import android.view.inputmethod.InputMethodManager
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertTrue

@Implements(InputMethodManager::class)
class ShadowHebrewInputMethodManager : ShadowInputMethodManager() {
    @Implementation
    override fun getCurrentInputMethodSubtype(): InputMethodSubtype =
        InputMethodSubtype.InputMethodSubtypeBuilder().setSubtypeLocale("iw").build()
}

/** The system spell checker must use the Hebrew engine: valid words are not underlined. */
@RunWith(RobolectricTestRunner::class)
@Config(shadows = [ShadowHebrewInputMethodManager::class, ShadowBinaryDictionaryUtils::class])
class HebrewSpellCheckerTest {
    private val service = Robolectric.setupService(AndroidSpellCheckerService::class.java).also {
        Settings.getInstance().loadSettings(it) // done by the keyboard process on a device
    }
    private val checker = AndroidSpellCheckerSession(service).apply { onCreate() }

    private fun attrs(word: String) = checker.onGetSuggestions(TextInfo(word), 5).suggestionsAttributes

    @Test fun validWordsAreInDictionary() {
        for (w in listOf("שלום", "המקלדת", "ומכמה", "וכשאני", "הבנות", "משחקים", "בעיות", "כטעות"))
            assertEquals(SuggestionsInfo.RESULT_ATTR_IN_THE_DICTIONARY, attrs(w), w)
    }

    @Test fun typoIsFlagged() {
        val r = checker.onGetSuggestions(TextInfo("בעיוע"), 5)
        assertTrue(r.suggestionsAttributes and SuggestionsInfo.RESULT_ATTR_LOOKS_LIKE_TYPO != 0)
        assertTrue((0 until r.suggestionsCount).any { r.getSuggestionAt(it) == "בעיות" })
    }
}

