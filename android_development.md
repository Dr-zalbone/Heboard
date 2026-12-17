# android_development.md: מה למדנו על פיתוח אנדרואיד עם Claude

הלקחים כאן נאספו בפרויקט Heboard. הם כתובים כך שאפשר להעתיק אותם לפרויקט אנדרואיד חדש.
הקוד והפקודות באנגלית, וההסברים בעברית.

---

## 1. שתי סביבות עבודה ומה כל אחת יודעת לעשות

| | בבית (Windows + Android Studio) | סשן ענן (Claude Code על הווב/טלפון) |
|---|---|---|
| בנייה (`./gradlew assembleDebug`) | כן | כן, אחרי התקנת SDK (סעיף 2) |
| בדיקות JVM ו-Robolectric | כן (Robolectric דורש Java 21, ה-JBR של Studio) | כן |
| אמולטור | כן | **לא**: אין KVM בקונטיינר |
| `adb` לטלפון אמיתי | כן (USB או Wi‑Fi) | לא |
| Push | לכל ענף | רק לענף של הסשן (`claude/...`). tags, `alpha`/`master` ו-Releases נחסמים ב-403 |
| הורדת artifact מ-CI | בדפדפן | לא (המארח של ה-blob חסום) |

**המסקנה:** כל מה שאפשר לבדוק בלי מסך (לוגיקה, פרסור, דירוג, וגם UI דרך Robolectric) Claude בודק לבד בענן.
את מה שצריך מסך אמיתי בודקים בבית או בטלפון. סרטון מסך מהטלפון עוזר מאוד: Claude מחלץ ממנו פריימים עם ffmpeg ומנתח אותם (סעיף 8).

---

## 2. סביבת ענן לאנדרואיד

ב-Claude Code על הווב, הסביבה (environment) קובעת את הרשת ואת ה-setup script.
לסביבה "Heboard" יש את ההגדרות האלה:
- **רשת:** "limited", עם package managers מותרים, ובנוסף `dl.google.com` (משם יורד ה-SDK; בלי זה אין בנייה).
- **setup script** (רץ כ-root בכל קונטיינר חדש, לפני ש-Claude מתחיל):
  ```bash
  #!/bin/bash
  set -e
  export ANDROID_HOME=/opt/android-sdk
  if [ ! -x $ANDROID_HOME/cmdline-tools/latest/bin/sdkmanager ]; then
    mkdir -p $ANDROID_HOME/cmdline-tools
    curl -sSfo /tmp/clt.zip https://dl.google.com/android/repository/commandlinetools-linux-13114758_latest.zip
    unzip -qo /tmp/clt.zip -d $ANDROID_HOME/cmdline-tools
    mv $ANDROID_HOME/cmdline-tools/cmdline-tools $ANDROID_HOME/cmdline-tools/latest
    rm /tmp/clt.zip
  fi
  yes | $ANDROID_HOME/cmdline-tools/latest/bin/sdkmanager --licenses > /dev/null || true
  $ANDROID_HOME/cmdline-tools/latest/bin/sdkmanager "platform-tools" "build-tools;37.0.0" "platforms;android-37.0" > /dev/null
  # Heboard also needs "ndk;28.0.13004108"; a plain Kotlin app does not.
  for d in */; do [ -f "$d/gradlew" ] && echo "sdk.dir=$ANDROID_HOME" > "$d/local.properties"; done
  ```
  - הגרסאות של `platforms` ו-`build-tools` צריכות להתאים ל-`compileSdk` של הפרויקט.
  - הלולאה האחרונה כותבת `local.properties` לכל ריפו. אפשרות אחרת היא להגדיר משתנה סביבה `ANDROID_HOME=/opt/android-sdk`.
- **ריפו חדש:** צריך לצרף אותו לסביבה (Settings, ברשימת ה-Repositories של הסביבה) או ליצור סביבה חדשה עם אותו script.
  אפשר לבקש מ-Claude: "תכין סביבת ענן לריפו הזה". הוא יציע אותה, ואתה מאשר.

### תקלות שפגשנו בענן ואיך עוקפים אותן
- **Maven Central מחזיר 429** (rate limit), למשל על ה-JAR הגדול `nativeruntime-dist-compat` של Robolectric.
  עוקפים בסקריפט init מקומי שלא נכנס לריפו, `~/.gradle/init.d/central-mirror.gradle`:
  ```groovy
  allprojects {
      repositories.configureEach {
          if (it instanceof MavenArtifactRepository && it.url.toString().startsWith("https://repo.maven.apache.org")) {
              it.url = "https://repo1.maven.org/maven2/"
          }
      }
  }
  // Only if that jar keeps failing; most Robolectric tests run without it:
  allprojects {
      configurations.matching { it.name == "debugUnitTestRuntimeClasspath" }.configureEach {
          exclude group: "org.robolectric", module: "nativeruntime-dist-compat"
      }
  }
  ```
- **שמות בדיקות בעברית** (או כל תו שאינו ASCII) מפילים את דוח הבדיקות של Gradle. מריצים עם `LC_ALL=C.UTF-8 LANG=C.UTF-8`.
- **בדיקות שמתחברות לאינטרנט** (למשל XLinkTest) נכשלות בענן. זה צפוי ולא באג.
- **פקודת בנייה מלאה בענן:**
  ```bash
  export ANDROID_HOME=/opt/android-sdk LC_ALL=C.UTF-8 LANG=C.UTF-8
  ./gradlew :app:testDebugUnitTest --tests "com.example.*"   # tests
  ./gradlew assembleDebug                                     # APK
  ```

---

## 3. בדיקות בלי אמולטור (הכי חשוב לעבודה עם Claude)

1. **לוגיקה טהורה ב-Kotlin**, בלי `Context` ובלי Android, ובדיקות JUnit רגילות. זה הכי מהיר והכי יציב.
   כדאי לתכנן את האפליקציה כך שרוב הקוד החשוב יהיה כזה (ב-Heboard: `HebrewEngine`, `HebrewAgreement`).
2. **Robolectric** מריץ קוד אנדרואיד אמיתי (Services, Context, assets, משאבים) על ה-JVM. ב-`build.gradle.kts`:
   ```kotlin
   android { testOptions { unitTests { isIncludeAndroidResources = true } } }
   dependencies { testImplementation("org.robolectric:robolectric:<ver>") }
   ```
   מה למדנו:
   - `Robolectric.setupService(MyService::class.java)` מרים שירות אמיתי. כך בדקנו את בודק האיות של המערכת.
   - קוד שמסתמך על אתחול שהאפליקציה עושה בדרך כלל (אצלנו `Settings.loadSettings`) צריך אתחול ידני בבדיקה.
     בלעדיו הבדיקה נכשלת בשקט (חריגה שנבלעת ב-catch). **טיפ:** `ShadowLog.stream = System.out` מראה את הלוגים.
   - ספריות native (`.so`) לא נטענות. עוקפים עם Shadow (`@Implements`) שמחליף את המתודה ב-Kotlin.
3. **בדיקות screenshot בלי אמולטור** (עוד לא ניסינו, ושווה לנסות באפליקציה חדשה):
   [Roborazzi](https://github.com/takahirom/roborazzi) (מעל Robolectric) או Paparazzi מצלמים Compose/Views ל-PNG על ה-JVM.
   כך Claude יכול *לראות* את המסך שבנה בענן, בלי אמולטור.
4. **קובץ מקרים משותף** (`tests/cases.tsv`): קלט ותוצאה צפויה, שגם Python וגם Kotlin מריצים.
   בכל באג מהטלפון מוסיפים שורה, וכך הוא לא חוזר.
5. **מדידה מול יעד:** לא רק "הבדיקה עוברת", אלא סקריפט שמודד על נתונים אמיתיים (אצלנו 11 אלף משפטים) ומשווה ליעד כתוב.
   כך Claude יכול לנסות שינוי, למדוד ולבטל אותו בעצמו (כמו שקרה עם "כותב הבנות משחקים").
6. **Parity test:** כשיש אב-טיפוס ב-Python ופורט ל-Kotlin, מייצאים את כל ההחלטות של Python לקובץ (`--dump`), ובדיקת Kotlin משווה אחת לאחת.
   כך מצאנו 0 הבדלים ב-167,575 החלטות.

---

## 4. אמולטור (בבית, Android Studio)

- **AVD:** Device Manager ← Create, לבחור image עם Google APIs. אצלנו: `Medium_Phone_API_37.0`.
- **פקודות שימושיות** (`adb` נמצא ב-`%LOCALAPPDATA%\Android\Sdk\platform-tools`):
  ```bash
  emulator -list-avds
  emulator -avd Medium_Phone_API_37.0 &
  adb devices
  adb install -r app/build/outputs/apk/debug/MyApp-debug.apk   # -r = update in place
  adb shell am start -n com.example.myapp/.MainActivity
  adb logcat -s MyTag:V AndroidRuntime:E                       # filtered log; crashes show under AndroidRuntime
  adb exec-out screencap -p > screen.png                       # screenshot Claude can read
  adb shell uiautomator dump /sdcard/ui.xml && adb pull /sdcard/ui.xml   # screen as XML (text, bounds)
  adb shell input tap 500 1200
  adb shell input text "hello"                                 # ASCII only! no Hebrew
  ```
- **מקלדת (IME) באמולטור:** כדי שתופיע כשיש מקלדת פיזית:
  `adb shell settings put secure show_ime_with_hard_keyboard 1`.
  מפעילים בהגדרות ← שפות וקלט ← מקלדות. אפשר גם מהשורה: `adb shell ime enable <id>` ואחר כך `adb shell ime set <id>`.
- **טקסט בעברית:** `adb shell input text` לא תומך ב-Unicode. אפשר להשתמש ב-clipboard, או ב-ADBKeyboard (מקלדת עזר שמקבלת טקסט ב-broadcast), או להקליד ידנית.
- **Claude בבית:** כש-Claude Code רץ על המחשב בבית (או מחובר אליו ב-Remote Control), הוא יכול להריץ את פקודות ה-`adb` האלה בעצמו, לצלם מסך ולקרוא אותו.
  זו הדרך שבה Claude יכול "לבדוק באמולטור".

---

## 5. חתימה, גרסאות והתקנה

- **מפתח debug משותף בריפו** (`app/<name>-debug.keystore`): בלעדיו כל מחשב (בית, CI, ענן) חותם במפתח אחר,
  ואנדרואיד מסרב להתקין עדכון ("מתנגש עם חבילה קיימת"). צריך להסיר את האפליקציה, ואז ההגדרות נמחקות.
  ```bash
  keytool -genkeypair -v -keystore app/myapp-debug.keystore -storepass android -alias androiddebugkey \
    -keypass android -keyalg RSA -keysize 2048 -validity 10000 -dname "CN=MyApp Debug"
  ```
  ```kotlin
  android {
      signingConfigs {
          getByName("debug") {
              storeFile = file("myapp-debug.keystore")
              storePassword = "android"; keyAlias = "androiddebugkey"; keyPassword = "android"
          }
      }
  }
  ```
  זה בסדר לבניות debug לשימוש אישי. **לעולם לא** עושים את זה עם מפתח release של חנות.
- **גרסה:** מעלים את `versionCode` בכל גרסה (חייב לעלות כדי שעדכון יותקן) ואת `versionName` ("1.0-alpha3").
  כותבים הערות גרסה ב-`docs/releases/`.
- **`applicationIdSuffix = ".debug"`** מאפשר להתקין debug לצד גרסה רגילה.
- **אימות APK בלי להתקין:**
  ```bash
  $ANDROID_HOME/build-tools/<ver>/apksigner verify --print-certs app.apk   # which key signed it
  $ANDROID_HOME/build-tools/<ver>/aapt2 dump badging app.apk | head -1     # package, versionCode
  unzip -l app.apk | grep assets/                                         # assets really inside
  ```
- **התקנה בטלפון (sideload):** מורידים APK ומאשרים "התקנה ממקורות לא ידועים". artifact של GitHub Actions הוא **zip**, ומחלצים ממנו את ה-APK.

---

## 6. CI ב-GitHub Actions

- workflow שבונה APK ב-push ל-`master` (ו/או `alpha`), עם `workflow_dispatch` כדי שאפשר יהיה להפעיל אותו ידנית.
  **זו הדרך היחידה של סשן ענן לבנות APK "רשמי"**, כי הוא לא יכול לדחוף ל-master:
  ```bash
  gh api -X POST repos/<owner>/<repo>/actions/workflows/build-debug-apk.yml/dispatches -f ref=<branch>
  gh api "repos/<owner>/<repo>/actions/runs?branch=<branch>&per_page=1" --jq '.workflow_runs[0].html_url'
  ```
- מבנה מינימלי, כמו ב-`.github/workflows/build-debug-apk.yml` כאן: checkout, setup-java 17 (temurin), setup-gradle,
  הרצת בדיקות, `assembleDebug`, ו-`upload-artifact` של `app/build/outputs/apk/debug/*.apk`. בכישלון מעלים גם את `*/build/reports`.
- **Releases ו-tags** נעשים מהבית (`git tag ... && gh release create ... --prerelease`).

---

## 7. מלכודות אנדרואיד שפגשנו

- **קובץ asset עם סיומת `.gz`:** ה-packager של אנדרואיד פותח או מסיר אותו, ו-`assets.open("x.gz")` לא מוצא אותו.
  נותנים סיומת אחרת (`.bin`) ופותחים עם `GZIPInputStream`.
- **נכסים גדולים:** טוענים פעם אחת לכל תהליך (`@Volatile` + `synchronized` ב-companion) ולא בכל יצירה של אובייקט.
  פורמט בינארי פשוט (מערכים) נטען מהר יותר מ-JSON.
- **שירותי מערכת הם הגדרה נפרדת:** בודק האיות של אנדרואיד נבחר בהגדרות המערכת ולא לפי המקלדת הפעילה.
  לכן קו אדום יכול לבוא מאפליקציה אחרת לגמרי. כשמשהו "לא מתנהג כמו הקוד", בודקים קודם מי באמת מטפל בזה.
- **שמות שמוצגים בכל שפה:** ב-fork, `values-<lang>/strings.xml` עדיין מכילים את השם הישן (אצלנו "HeliBoard" בעברית).
  מחפשים עם `grep -rn OldName app/src/main/res/values-*`.
- **עברית ב-`values-iw`** (לא `he`). ב-Java, `Locale("he").language` מחזיר לפעמים `iw`, ולכן בודקים את שניהם.
- **בדיקה שעוברת לא מבטיחה שהקוד עובד:** בדיקה שבולעת חריגה (`catch` כללי) יכולה להחזיר "לא בעיה". כדאי לבדוק גם מקרה שלילי
  (למשל שמילה שגויה *כן* מסומנת), כי ככה גילינו את הבאג של `ngramContext == null`.

---

## 8. איך לעבוד עם Claude על אפליקציה (תהליך)

- **`CLAUDE.md` בשורש הריפו:** מטרה, החלטות שהתקבלו, מבנה הקוד, פקודות בנייה ובדיקה, ומגבלות הסביבה.
  Claude קורא אותו בתחילת כל סשן.
- **`duet.md`:** סיכום מסירה בין סשנים ומחשבים (מה נעשה, מה הבא, איך מורידים את ה-APK). מבקשים מ-Claude לעדכן אותו ולעשות push בסוף כל הודעה.
- **אב-טיפוס קודם:** לוגיקה מורכבת נוחה לפתח ב-Python (מהיר לנסות ולמדוד), ואחר כך לעשות פורט ל-Kotlin עם parity test.
- **דיווח באגים מהטלפון:** הקלטת מסך מועלית ל-Claude. הוא מחלץ פריימים
  (`ffmpeg -i v.mp4 -vf fps=2 f_%03d.jpg`, ואם צריך מרכיב אותם ל-contact sheet) ורואה בדיוק מה הוקלד ומה קרה.
  ככה זיהינו ש"לפעמים מתקן ולפעמים לא" תלוי במילה שלפני.
- **שינוי קטן, מדידה, החלטה:** מבקשים מ-Claude למדוד לפני ואחרי ולבטל שינוי שפוגע ביעד, ולא "לתקן עד שעובר".

---

## 9. איך להתחיל אפליקציה חדשה (המלצה)

1. **ליצור את השלד ב-Android Studio** (New Project ← **Empty Activity**, שזו תבנית Compose):
   Kotlin, build configuration ב-Kotlin DSL (`build.gradle.kts`), ו-Minimum SDK סביר (למשל 26).
   התבנית נותנת גרסאות AGP, Kotlin ו-Compose עדכניות ותואמות, version catalog (`gradle/libs.versions.toml`) ו-Gradle wrapper.
   אפשר גם לבקש מ-Claude לכתוב שלד מאפס, אבל עם התבנית יש פחות התעסקות בהתאמת גרסאות.
2. **לוודא שהוא נבנה בבית** (Run על האמולטור), ואז ריפו פרטי ב-GitHub ו-push.
   לבדוק ש-`.gitignore` מוציא את `local.properties`, `build/` ו-`.idea/` (התבנית כבר עושה את זה), ושה-`gradlew` נכנס לריפו.
3. **לתת ל-Claude "לחמש" את הפרויקט** בסשן הראשון:
   - `CLAUDE.md` (מטרה, פקודות, מבנה) ו-`duet.md`;
   - מפתח debug משותף + `signingConfigs` (סעיף 5);
   - workflow של CI עם `workflow_dispatch` (סעיף 6);
   - מודול או package של לוגיקה טהורה + בדיקות JUnit, ו-Robolectric (ואולי Roborazzi לצילומי מסך);
   - סביבת ענן: לצרף את הריפו לסביבת אנדרואיד (סעיף 2).
4. **מבנה שנוח ל-Claude:** מסך דק (Compose) מעל ViewModel ומעל לוגיקה טהורה, כך שרוב ההתנהגות נבדקת בלי מכשיר.
   קבצים קטנים עם אחריות אחת.
