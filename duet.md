# duet.md: סיכום הקשר להמשך עבודה

> בקשת המשתמש: בסוף כל הודעה Claude מעדכן את הקובץ הזה ועושה `git push`.
> עדכון אחרון: 2026-12-17, ענף `claude/gallant-hopper-zt4ujx`. הגרסה האחרונה היא **alpha3** (commit `adbff1a`).

## מה קרה בסשן הזה
1. **תיקון התאמה במשפט** (מין, מספר וגוף) נבנה מקצה לקצה: חוקים ב-Python, פורט ל-Kotlin, וחיבור למקלדת.
   מה הוא עושה: "הבנות משחקים" ← "משחקות", "הבית הגדולה" ← "הגדול", "היא אכלתי" ← "אכלה". (alpha2)
2. **מפתח debug משותף** (`app/heboard-debug.keystore`): בנייה מהבית, מה-CI או מהענן מותקנת מעל הגרסה הקודמת.
3. **alpha3, אחרי הסרטון מהטלפון:**
   - **הקו האדום מתחת לכל מילה** מגיע מבודק איות אחר שנבחר באנדרואיד (כנראה Gboard או Samsung), ולא מ-Heboard.
     נוספה בדיקה, `HebrewSpellCheckerTest`, שמריצה את בודק האיות של Heboard דרך השירות עצמו. התוצאה: שלום, המקלדת, ומכמה, וכשאני ו-כטעות תקינות,
     ו"בעיוע" מסומנת כשגיאה עם ההצעה "בעיות". **מה לעשות בטלפון:** הגדרות ← מערכת ← שפות וקלט ← בודק איות ←
     לבחור "בודק האיות של Heboard" (או לכבות את בודק האיות).
   - השמות בעברית בממשק תוקנו מ-HeliBoard ל-Heboard (`values-iw/strings.xml`). תוקן גם קריסה שקטה בבודק האיות כשאין הקשר.
   - **"הבנות משחקים" לפעמים כן ולפעמים לא:** בסרטון, "מתקן. הבנות משחקים" תוקן, אבל "כותב הבנות משחקים" (בלי נקודה) לא תוקן.
     זה בכוונה: כשיש פועל לפני הנושא, המילה שאחריו כמעט אף פעם לא הנשוא (למשל "נוסדה השמורה נאות קדומים", "כובש הארץ המוסלמי").
     ניסיתי לאפשר את זה, ומספר התיקונים האוטומטיים השגויים עלה מ-1 ל-8 (1 ל-1,398 משפטים, כשהיעד הוא 1 ל-5,000), אז השינוי בוטל.
     שני המקרים נוספו ל-`tests/agreement_cases.tsv`.

4. **`android_development.md`** (2026-12-17): סיכום מה שלמדנו על פיתוח אנדרואיד, בדיקות בלי אמולטור, אמולטור, חתימה, CI,
   ואיך להתחיל אפליקציה חדשה בצורה שנוחה ל-Claude.

## איך להוריד ולהתקין את alpha3
- **ה-APK:** https://github.com/Dr-zalbone/Heboard/actions/runs/49795216403, ושם artifact בשם `Heboard-debug`
  (קובץ zip עם ה-APK; צריך להיות מחוברים ל-GitHub). מתקינים מעל alpha2 **כעדכון רגיל**, באותו מפתח חתימה.
  ה-APK נבנה גם בענן ונבדק: חתימה `8e4794…4dde`, versionCode 4203.
- אי אפשר ליצור Release או tag מהסשן (403). אם רוצים Release, מהבית:
  ```
  git fetch origin claude/gallant-hopper-zt4ujx && git checkout claude/gallant-hopper-zt4ujx
  git tag -a v4.2-heboard-alpha3 -m "Heboard alpha3" adbff1a && git push origin v4.2-heboard-alpha3
  git push origin claude/gallant-hopper-zt4ujx:alpha
  gh release create v4.2-heboard-alpha3 --prerelease --title "Heboard alpha3" -F docs/releases/alpha3.md <path-to-apk>
  ```
- alpha1 נחתמה במפתח אחר. אם היא עדיין מותקנת, צריך להסיר אותה פעם אחת.

## מה כדאי לבדוק על הטלפון
- שתיקון ההתאמה **לא** קופץ במשפטים תקינים, וזה הכי חשוב. כל מקרה שגוי (הקשר, המילה, ומה קרה) נכנס ל-`tests/agreement_cases.tsv`.
- שתיקון אוטומטי באמת קורה ב"הבנות משחקים␣". סיכון שלא נבדק: מילון היסטוריית המשתמש של HeliBoard עלול להחזיר את המילה
  המוקלדת עם ציון גבוה ולחסום את התיקון. אם זה קורה, זה הכיוון לבדוק (`Suggest.shouldBeAutoCorrected`, הענף של
  "typed word is valid and has good score").
- זמן עלייה וזיכרון: נוסף `morph.bin` (כ-1.1 MB), ובזיכרון זה בערך 10 MB של מערכים.

## המספרים (`python tools/agreement_eval.py`, כ-11 אלף משפטים מ-UD Hebrew)
| | תוצאה | יעד מהתוכנית |
|---|---|---|
| תיקון אוטומטי שגוי | 1 ל-11,182 משפטים | 1 ל-5,000 |
| הצעה שגויה | 1 ל-1,398 | 1 ל-1,000 |
| צורה שהוחלפה בכוונה ושוחזרה | 63% (35% אוטומטית ו-28% כהצעה) | — |

Kotlin זהה ל-Python בכל 167,575 ההחלטות על הקורפוס (בדיקת `parityWithPython`). בדיקה אחת לוקחת כ-0.016 ms.

## עיקרי החוקים (פירוט בקוד: `engine/agreement.py`)
- **תיקון אוטומטי** רק אחרי כינוי גוף (חוץ מ"את") או שם עצם מיודע, כשאין שום קריאה של המילה שמתאימה ויש צורה אחת ברורה.
- **שם עצם** שולט רק בבינוני ובתואר. פועל בעבר או בעתיד בא הרבה פעמים לפני הנושא.
- **שקט כש:** לפני הנושא יש מילת תוכן (סמיכות או מושא), מילת יחס או כמות, מספר, תחילית ו' או תחילית יחס, צורה עם כינוי קניין, מילת זמן,
  סלנג, קיצור עם גרשיים, או נושא לא מיודע שאחריו מילה עם קריאה של שם עצם ("טרשת עורקים").
- **רק הצעה:** אחרי "את", ואחרי כינוי גוף כשלמילה יש גם קריאה של שם עצם ("הוא אמרה", "היא חברתי" = היא החברה שלי).
- **"הן יקראו"** מתקבל (עתיד רבים בזכר, כמו בעברית של היום).
- **רשימות המילים** נמצאות ב-`engine/agreement_words.txt`, ואפשר לערוך אותן. אחרי עריכה מריצים `python tools/export_asset.py`.
- **פערים ידועים** (status `gap`): "בנות גדולים" ו"ילדות גדולים" (נושא לא מיודע + תואר עם קריאה של שם עצם), ו"היא הלכתי" שמקבל רק הצעה.

## איפה הקוד
- Python: `engine/morph.py`, `engine/agreement.py`, `engine/agreement_words.txt`, `tools/agreement_eval.py`, `tests/agreement_cases.tsv`.
- Kotlin: `app/src/main/java/helium314/keyboard/latin/hebrew/HebrewMorph.kt`, `HebrewAgreement.kt`, והשינוי ב-`HebrewDictionary.kt`.
- בדיקות Kotlin: `HebrewAgreementTest`, `HebrewDictionaryTest`, ו-3 מקרים בעברית ב-`SuggestTest` (Robolectric, מקצה לקצה דרך `shouldBeAutoCorrected`), ו-`HebrewSpellCheckerTest` (בודק האיות של המערכת).
- נכסים: `app/src/main/assets/hebrew/{lexicon.bin, morph.bin, agreement_words.txt}`, שמיוצרים ב-`tools/export_asset.py`.

## סביבת הענן "Heboard"
- מתירה גישה ל-`dl.google.com`. ה-setup script מתקין Android SDK ב-`/opt/android-sdk` (עוד לא נבדק בסשן חדש לגמרי).
- אמולטור אין, כי אין KVM.
- Maven Central מחזיר 429 על `nativeruntime-dist-compat` של Robolectric. העקיפה המקומית ב-`~/.gradle/init.d/central-mirror.gradle` מחריגה
  את ה-JAR, ובלעדיו כל הבדיקות עדיין עוברות. הקובץ לא נשמר בריפו, ובסשן חדש צריך ליצור אותו שוב אם ה-429 חוזר.
- להרצת Robolectric צריך `LC_ALL=C.UTF-8` (שמות של בדיקות עם תווים לא-ASCII).
- הבדיקות המלאות של HeliBoard: 189 מתוך 196 עוברות. 5 נכשלות ב-XLinkTest (בודקות קישורים חיצוניים שחסומים בענן), ושתיים הן
  `*Fails` (אימוג'י וקוריאנית) שנכשלות גם ב-HeliBoard עצמו.

## הצעדים הבאים
1. **בדיקה על הטלפון** של alpha3: לבחור את בודק האיות של Heboard, ולוודא שהקו האדום נעלם ממילים תקינות. לאסוף מקרים שגויים לקובץ הבדיקות.
2. אם התיקון האוטומטי לא קופץ בגלל היסטוריית המשתמש, צריך לטפל בזה ב-`HebrewDictionary` או ב-`Suggest`.
3. לשפר את recall: נושא לא מיודע ("בנות גדולים"), ושם עצם עם פועל בעבר כשסדר המילים נושא-פועל ("המורה אמרו").
4. קורפוס שדומה יותר להקלדה בצ'אט (המדידה הנוכחית היא על עיתונות וויקיפדיה).
5. מהתוכנית הכללית: סלנג, עברית באותיות לטיניות, ומילון אישי.

## פקודות
```
python tools/build_data.py            # Hspell + שכיחויות + morph.tsv (צריך perl; אם hspell.ivrix.org.il חסום, ראו למטה)
python tools/export_asset.py          # lexicon.bin, morph.bin, agreement_words.txt
python -m pytest -q                   # 115 passed, 4 xfailed
python tools/agreement_eval.py -v     # מדידה (צריך third_party/ud/)
python tools/agreement_eval.py --dump # third_party/agreement_parity.tsv, בשביל בדיקת ההתאמה ב-Kotlin
./gradlew :app:testDebugUnitTest --tests "helium314.keyboard.latin.hebrew.*"
./gradlew assembleDebug
```
מקור חלופי ל-Hspell: `http://archive.ubuntu.com/ubuntu/pool/universe/h/hspell/hspell_1.4.orig.tar.gz`, ולשמור אותו כ-`third_party/hspell-1.4.tar.gz`.
הורדת הקורפוס:
```
mkdir -p third_party/ud && for r in UD_Hebrew-HTB:he_htb UD_Hebrew-IAHLTwiki:he_iahltwiki; do for s in train dev test; do
  curl -so third_party/ud/${r##*:}-$s.conllu https://raw.githubusercontent.com/UniversalDependencies/${r%%:*}/master/${r##*:}-ud-$s.conllu; done; done
```
