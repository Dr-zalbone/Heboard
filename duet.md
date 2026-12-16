# duet.md: סיכום הקשר להמשך עבודה

> בקשת המשתמש: בסוף כל הודעה Claude מעדכן את הקובץ הזה ועושה `git push`.
> עדכון אחרון: 2026-12-16, ענף `claude/gallant-hopper-zt4ujx`.

## איפה אנחנו
- שלבים 1 עד 4 ב-CLAUDE.md גמורים. האפליקציה מותקנת על הטלפון ועובדת "די טוב" (לפי המשתמש).
- **סביבת הענן "Heboard"** (נוצרה בסשן הזה): מתירה גישה ל-`dl.google.com`, ויש בה setup script שמתקין את Android SDK
  ב-`/opt/android-sdk` (platform 37, build-tools 37, NDK 28). הסקריפט עוד לא נבדק בסשן חדש.
  - בענן אפשר לבנות APK (`./gradlew assembleDebug`, כ-2 דקות) ולהריץ את בדיקות המנוע ב-Kotlin: 4 בדיקות עוברות, כולל `cases.tsv`.
  - **אמולטור אי אפשר** (אין KVM). את הבדיקה על המכשיר עושים בבית.
  - Maven Central מחזיר 429 על JAR גדול של Robolectric (`nativeruntime-dist-compat`). זה עוקף מקומית בלבד
    ב-`~/.gradle/init.d/central-mirror.gradle`, שמחריג את ה-JAR מבדיקות היחידה. בבדיקות העברית הוא לא נחוץ.
    הקובץ לא נשמר בריפו, ובסשן חדש צריך ליצור אותו שוב אם ה-429 חוזר.
- **התחלנו את תוכנית ההתאמה** (`docs/superpowers/plans/2026-12-14-agreement-correction-plan.md`):
  - שלב 1 (נתונים) ✅: `tools/build_data.py` כותב עכשיו גם `data/morph.tsv` (מילה, lexeme, תגים; כ-484 אלף קריאות),
    כולל מילות תפקוד מ-`milot.hif` (תג `-`).
  - שלב 2 (חוקים) ✅: `engine/morph.py` (קריאות ואחים באותו lexeme) ו-`engine/agreement.py` (`Agreement.check(prev_words, word) -> Fix(word, tier)`).
    מקרי בדיקה: `tests/agreement_cases.tsv`, מורץ על ידי `tests/test_agreement.py`.
  - שלב 3 (מדידה) 🟡: `python tools/agreement_eval.py [-v]` מריץ על כ-11 אלף משפטים תקינים מ-UD Hebrew
    (HTB ו-IAHLTwiki, מורדים ל-`third_party/ud/` שלא נשמר ב-git).

## מספרים נוכחיים (`tools/agreement_eval.py`)
| | עכשיו | יעד |
|---|---|---|
| התרעות שווא בדרגת auto | 1 ל-466 משפטים | 1 ל-5,000 |
| התרעות שווא בדרגת suggest | 1 ל-109 | 1 ל-1,000 |
| recall (צורה שהוחלפה בכוונה) | 70% נתפסו, 68% שוחזרו בדיוק | — |

ההתקדמות לאורך הסשן: auto 1 ל-9, אחר כך 1 ל-67, 1 ל-386, ועכשיו 1 ל-466.
הערה: הקורפוס הוא טקסט עיתונאי וויקיפדיה, שבו סדר פועל-נושא ומשפטים מורכבים נפוצים הרבה יותר מאשר בהקלדה בטלפון.

## החלטות שהתקבלו בדרך (שונה או מדויק יותר מהתוכנית)
- **קריאות שם עצם:** ב-Hspell כמעט לכל תואר ובינוני יש גם קריאה של שם עצם (גדולים, משחקים), ולכן הן לא חוסמות.
  אחרי נושא לא מיודע הן מורידות את התיקון לדרגת suggest. אחרי כינוי גוף, שם עצם באותו מספר מוריד ל-suggest
  (כדי ש"היא חברתי" לא יתוקן אוטומטית).
- **שם עצם כנושא** שולט רק בבינוני ובתואר (כמו בתוכנית), כי פועל בעבר או בעתיד בא הרבה פעמים לפני הנושא.
- **נושא חסום אם:** לפניו מילת תוכן (סמיכות "שירות התעסוקה", או מושא "תשמע יריות"), מילת יחס או כמות מרשימת `GOVERNORS`,
  מספר, מילת זמן (השבוע, היום), תחילית ו' (צירוף) או תחילית יחס, או צורה עם כינוי קניין (רובם).
- **הוא/היא/הם/הן אחרי מילת תוכן** נחשבים אוגד, ולא נושא.
- **"את":** אחריה שם עצם, ולכן היא מילת המושא ולא כינוי. במקרה כזה לא מתקנים.
- **רשימת סלנג** `SLANG` (סבבה, יאללה...) ורשימת `NOT_TARGETS` (פשוט, שלו, עצמו...) נמצאות כרגע בקוד.
  לפי התוכנית הן צריכות לעבור ל-asset שנערך ידנית ומשותף ל-Kotlin.
- **מקור Hspell:** האתר `hspell.ivrix.org.il` חסום בסביבת הענן. הקובץ הורד מ-
  `http://archive.ubuntu.com/ubuntu/pool/universe/h/hspell/hspell_1.4.orig.tar.gz` (זהה) ונשמר
  כ-`third_party/hspell-1.4.tar.gz`, ו-`build_data.py` מדלג על ההורדה אם הקובץ כבר קיים.

## הצעדים הבאים
1. להמשיך להוריד את התרעות השווא: `python tools/agreement_eval.py -v` מדפיס כל התרעה. דפוסים שנשארו:
   נושא שהוא שם עצם בצורת רבים עם התאמה ביחיד (אלוהים), "כן מוצעות", ושם עצם בתחילת משפט שהוא בעצם מושא.
2. לשקול להעביר את כל התיקונים של "שם עצם → פועל" לדרגת suggest, ולהשאיר auto רק לכינוי גוף → פועל, שהוא הרבה יותר בטוח.
3. קורפוס שקרוב יותר להקלדה (משפטי OpenSubtitles) למדידה נוספת.
4. אחר כך שלב 4: פורט ל-Kotlin (`HebrewAgreement.kt`, asset שני למורפולוגיה) וחיבור דרך `NgramContext`.

## פקודות שימושיות
```
python tools/build_data.py          # Hspell + שכיחויות + morph.tsv  (צריך perl)
python -m pytest -q                 # 99 passed, 3 xfailed
python tools/agreement_eval.py -v   # מדידת התרעות שווא ו-recall (צריך third_party/ud/*.conllu)
```
הורדת הקורפוס ל-`third_party/ud/`:
```
for r in UD_Hebrew-HTB:he_htb UD_Hebrew-IAHLTwiki:he_iahltwiki; do for s in train dev test; do
  curl -so third_party/ud/${r##*:}-$s.conllu https://raw.githubusercontent.com/UniversalDependencies/${r%%:*}/master/${r##*:}-ud-$s.conllu; done; done
```
