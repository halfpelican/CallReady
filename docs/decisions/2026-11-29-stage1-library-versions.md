# Stage 1 library and tooling versions (S1-1 to S1-5)

Date: 2026-11-29. Researched by docs-researcher before any builder pins versions.

Confidence labels used below:

- **Confirmed**: read today in an official source (vendor docs, release notes, Maven Central / PyPI metadata, GitHub runner-image readme).
- **Confirmed (excerpt)**: official page could not be loaded directly; content confirmed through a search-engine excerpt of that page.
- **Secondary**: non-official source only.
- **Inferred**: my reasoning from confirmed facts. Not documented. Must be proven by the first build/test run.

## Question

Which versions and setup should the builders use for Hilt, KSP, Room, Retrofit + JSON, JVM testing, libphonenumber, Australian fictional numbers, the FastAPI backend and GitHub Actions? Constraint: add to the existing AGP 9.4.1 / Gradle 9.6.0 / Kotlin 2.2.10 project without downgrading anything.

## Short answer

- Keep AGP 9.4.1, Gradle 9.6.0 and **Kotlin 2.2.10**. That Kotlin version is AGP 9.0-9.5's default. Nothing found forces a change. The cost of staying on 2.2.10 is that **kotlinx.serialization must be pinned to 1.9.0** (newer releases are built with Kotlin 2.3 or 2.4).
- Hilt **2.60.1** with **KSP 2.3.14**. Do not use kapt.
- **Room 3.0.3** (`androidx.room3`) is now the current line, and the official Room guide uses it. Room 2.8.5 still exists but is in maintenance mode. I recommend Room 3 with a gate: in S1-2, the first in-memory DAO test under Robolectric must pass, or the builder falls back to Room 2.8.5. See "Unresolved" item 1.
- Retrofit **3.0.0** + `converter-kotlinx-serialization` **3.0.0** + OkHttp **5.5.1**. Choose kotlinx.serialization over Moshi.
- Robolectric **4.18.1**, androidx.test core **1.7.0** / ext-junit **1.3.0**, kotlinx-coroutines-test **1.11.0**, Turbine **1.2.1**.
- Google's `com.googlecode.libphonenumber:libphonenumber` **9.0.44**, not the Android fork.
- Backend: `python:3.14-slim`, FastAPI 0.165.0, Pydantic 2.14.4, pydantic-settings 2.16.3, uvicorn 0.55.0, httpx 0.29.0, pytest 9.2.0, ruff 0.17.6. scikit-learn 1.9.1 publishes cp314 wheels.
- CI: checkout@v7, setup-java@v6 (Temurin 25), setup-python@v7, gradle/actions/setup-gradle@v6. `ubuntu-latest` is now Ubuntu 26.04 and already includes android-37.0 and build-tools 36/37, so no SDK setup step should be needed.

## Findings

### 1. Build toolchain (existing project), Hilt and KSP

| Item | Recommended version / coordinates | Source | Confidence | Notes |
|---|---|---|---|---|
| AGP 9.4.x compatibility | Keep 9.4.1. Needs Gradle 9.6.0 minimum, JDK 17 minimum, max API level 37 | https://developer.android.com/build/releases/agp-9-4-0-release-notes | Confirmed | Project matches: wrapper 9.6.0, compileSdk 37 |
| Kotlin / KGP with built-in Kotlin | Keep `kotlin = "2.2.10"` | https://developer.android.com/build/migrate-to-built-in-kotlin ; https://developer.android.com/build/releases/agp-9-0-0-release-notes | Confirmed | "AGP 9.0 through 9.5: AGP has a runtime dependency on KGP 2.2.10, which acts as both the default and minimum version." Declaring `org.jetbrains.kotlin.plugin.compose` (or `.serialization`) at 2.2.10+ aligns KGP to that version automatically. Latest Kotlin is 2.4.21 (https://kotlinlang.org/docs/releases.html) |
| JetBrains KGP compatibility table | (warning only) | https://kotlinlang.org/docs/gradle-configure-project.html | Confirmed | That table lists KGP 2.2.0-2.2.10 as tested only up to Gradle 8.14 / AGP 8.10.0. This contradicts nothing in practice because Google ships AGP 9.0-9.5 *defaulting* to KGP 2.2.10. Treat Google's AGP docs as authoritative for AGP 9 |
| Hilt runtime | `com.google.dagger:hilt-android:2.60.1` | https://repo1.maven.org/maven2/com/google/dagger/hilt-android/maven-metadata.xml ; https://dagger.dev/hilt/gradle-setup | Confirmed | Latest on Maven Central (published 2026-07-06) |
| Hilt compiler | `ksp("com.google.dagger:hilt-compiler:2.60.1")` | https://dagger.dev/hilt/gradle-setup | Confirmed | Dagger docs use `hilt-compiler`. developer.android.com's Kotlin snippet shows `hilt-android-compiler` at 2.57.1. That page is stale; follow dagger.dev |
| Hilt Gradle plugin | id `com.google.dagger.hilt.android` 2.60.1 | https://dagger.dev/hilt/gradle-setup ; https://github.com/google/dagger/releases | Confirmed | 2.59 added AGP 9 support ("AGP 9 is now a requirement"). 2.59.1: "Updated minimum required AGP version to 9.0.0". 2.60: Kotlin updated to 2.3.21, Hilt minSdk 23, multidex removed, and "the plugin now reports an error when users set a flag the plugin controls" |
| Hilt + AGP 9 built-in Kotlin | Works (plugin supports AGP 9). No extra flags | https://github.com/google/dagger/releases | Confirmed for AGP 9; built-in Kotlin not mentioned explicitly | 2.59 notes warn that AGP 9 "seems to cause issues with `enableJetifier=true`". The project does not set it. Keep it that way |
| Java level | `sourceCompatibility`/`targetCompatibility = JavaVersion.VERSION_17` | https://developer.android.com/training/dependency-injection/hilt-android | Confirmed | Page: "Java 17, which is required by Jetpack Compose and Hilt versions". Template currently has VERSION_11. With built-in Kotlin, `jvmTarget` defaults to `targetCompatibility` (migrate-to-built-in-kotlin page) |
| `hiltViewModel()` for Compose | `androidx.hilt:hilt-lifecycle-viewmodel-compose:1.4.0` | https://developer.android.com/jetpack/androidx/releases/hilt | Confirmed | Moved out of `hilt-navigation-compose` in 1.3.0. Package `androidx.hilt.lifecycle.viewmodel.compose`. 1.4.0 (2026-07-01) "requires the KGP version to be at least 2.2.0" and its Compose compileSdk 37 needs AGP 9.2.0 or later. Both are satisfied |
| KSP | plugin id `com.google.devtools.ksp` version **2.3.14** | https://repo1.maven.org/maven2/com/google/devtools/ksp/com.google.devtools.ksp.gradle.plugin/maven-metadata.xml ; https://github.com/google/ksp/releases ; https://developer.android.com/build/migrate-to-ksp | Confirmed | Since KSP 2.3.0, "KSP versions are no longer tied to a Kotlin version". Avoid **2.3.13** ("This release has a regression described in issue 3286"). 2.3.10: "Fix R-class resolution in KSP when AGP 9 built-in Kotlin is enabled". 2.3.6 improved built-in Kotlin detection. 2.3.12 raised minimum AGP to 8.12.0 |
| KSP vs AGP 9.4 constraint | No action needed | https://developer.android.com/build/migrate-to-ksp ; AGP 9.0 release notes | Confirmed | AGP 9.0-9.5 constrains the KSP Gradle plugin to at least `2.2.10-2.0.2` and upgrades lower versions. "KSP 2.3.0 and higher already satisfy that constraint." It is a minimum, not a pin |
| KSP 2.3.x with KGP 2.2.10 | Expected to work | Kotlin Slack relay of the 2.3.0 release (secondary) ; KSP 2.3.14 POM | Secondary + Inferred | No official minimum KGP is documented for 2.3.x. A relay of the 2.3.0 notes says it "should work with Kotlin 2.2.* and newer". The KSP 2.3.14 Gradle plugin POM/module has **no** `org.jetbrains.kotlin` dependency, so it cannot silently raise KGP |
| gradle.properties flags | None needed | migrate-to-built-in-kotlin page; KSP releases | Confirmed (absence) | No KSP or Hilt flag is documented as required on AGP 9. Do **not** set `android.builtInKotlin=false` or `android.newDsl=false` |
| kapt | Do not use | https://developer.android.com/build/migrate-to-built-in-kotlin | Confirmed | `kotlin-kapt` is incompatible with built-in Kotlin (only `com.android.legacy-kapt` as a stopgap). Not needed: Hilt and Room both run on KSP |

### 2. Room

| Item | Recommended version / coordinates | Source | Confidence | Notes |
|---|---|---|---|---|
| Room line for a new Android-only app | **Room 3.0.3**: `androidx.room3:room3-runtime:3.0.3`, `ksp("androidx.room3:room3-compiler:3.0.3")` | https://developer.android.com/jetpack/androidx/releases/room3 ; https://developer.android.com/training/data-storage/room | Confirmed | Room 3.0.0 stable 2026-07-01, 3.0.3 on 2026-09-09. Latest alpha is 3.1.0-alpha04 (do not use). The main "Save data using Room" guide now shows Room 3.0.3 setup and `Room.databaseBuilder<AppDatabase>(applicationContext, "database-name").setDriver(AndroidSQLiteDriver()).build()` |
| Room 2.x status | 2.8.5 is fallback only | https://developer.android.com/jetpack/androidx/releases/room ; https://android-developers.googleblog.com/2026/03/room-30-modernizing-room.html | Confirmed | 2.8.5 (2026-09-09) is still stable. The Room 3 blog says "the current Room 2.x version enters maintenance mode" (bug fixes and dependency updates only) and "We strongly encourage you to avoid any further usage of SupportSQLite" |
| Room 3 breaking differences | n/a | room3 release notes (3.0.0, 3.0.0-rc01) | Confirmed | New package `androidx.room3`. No SupportSQLite (unless `room3-sqlite-wrapper`). A `SQLiteDriver` is **required**. DAO functions must be `suspend` or return `Flow` (no blocking DAOs). Kotlin codegen only. KSP required. `@TypeConverter` renamed to **`@ColumnTypeConverter`** (rc01). `runInTransaction` replaced by `withWriteTransaction`. No `Executor` config; uses a `CoroutineContext` |
| SQLite driver | `androidx.sqlite:sqlite-framework:2.7.1` (`AndroidSQLiteDriver`) | https://developer.android.com/jetpack/androidx/releases/sqlite ; Room guide | Confirmed (version, artifact) / Inferred (choice) | `sqlite-framework` provides the framework driver. `sqlite-bundled` provides `BundledSQLiteDriver` (bundled native SQLite). Recommend AndroidSQLiteDriver: it is what the main guide shows, adds no native libraries, and is the driver most likely to work under Robolectric (inferred). Room 3 may already pull `sqlite-framework` transitively (not verified). Declare it explicitly |
| Room Gradle plugin (schema export) | Yes: plugin id `androidx.room3` 3.0.3, `room3 { schemaDirectory("$projectDir/schemas") }` | https://developer.android.com/jetpack/androidx/releases/room3 | Confirmed (recommended by docs) | The plugin makes schema output "reproducible and cacheable". "Setting a `schemaDirectory` is required when using the Room Gradle Plugin." Schemas "should be checked into the repository". They are needed later for P-5 migrations. The plugin is on Google Maven under group `androidx.room3`, which the existing `google { includeGroupByRegex("androidx.*") }` filter already allows |
| Room 3 Kotlin requirement | OK with 2.2.10 | room3 3.1.0-alpha03 notes | Inferred | Only 3.1.0-alpha03 states "Libraries now target Kotlin 2.2 and require kotlinc 2.2". 3.0.x states no requirement above that |
| Official stance on JVM DAO tests | Robolectric "not recommended" | https://developer.android.com/training/data-storage/room/testing-db | Confirmed | "We don't recommend Android local unit tests with Robolectric. Use local JVM tests using Room KMP instead." The documented JVM path needs a KMP module with a JVM target plus `BundledSQLiteDriver`. That would be an architecture change (new module) and is not proposed here. See Unresolved 1 |
| Known AGP 9 + Room + KSP issue | Do not put `@Parcelize` on `@Entity` classes | https://github.com/google/ksp/issues/3053 | Secondary (issue report) | Reported for Room 2.8.4 + KSP on AGP 9.3 built-in Kotlin. Type resolution fails for an entity that also has `@Parcelize` |

### 3. Retrofit, JSON, OkHttp

| Item | Recommended version / coordinates | Source | Confidence | Notes |
|---|---|---|---|---|
| Retrofit | `com.squareup.retrofit2:retrofit:3.0.0` | https://repo1.maven.org/maven2/com/squareup/retrofit2/retrofit/maven-metadata.xml ; https://github.com/square/retrofit/blob/trunk/CHANGELOG.md | Confirmed | Latest (2025-05-15). Its POM depends on `okhttp:4.12.0` and `kotlin-stdlib:2.1.21` |
| JSON converter | `com.squareup.retrofit2:converter-kotlinx-serialization:3.0.0` | Retrofit CHANGELOG ; converter POM on Maven Central | Confirmed | First-party since Retrofit 2.10.0 (imported from Jake Wharton's converter). POM depends on `kotlinx-serialization-core-jvm:1.8.1` |
| kotlinx.serialization runtime | `org.jetbrains.kotlinx:kotlinx-serialization-json:1.9.0` | https://github.com/Kotlin/kotlinx.serialization/releases ; Maven metadata | Confirmed | Latest is 1.13.0, but it is "based on Kotlin 2.4.10". 1.12.0 is also on Kotlin 2.4.10, 1.11.0 on Kotlin 2.3.20 and 1.10.0 on Kotlin 2.3.0. 1.9.0: "Kotlin 2.2 is required". **1.9.0 is the newest that matches Kotlin 2.2.10** |
| kotlinx.serialization compiler plugin | id `org.jetbrains.kotlin.plugin.serialization`, `version.ref = "kotlin"` (2.2.10) | migrate-to-built-in-kotlin page lists this plugin as compatible and as aligning KGP | Confirmed | The compiler plugin version always equals the Kotlin version |
| OkHttp | `com.squareup.okhttp3:okhttp:5.5.1` (explicit, overrides Retrofit's 4.12.0) | https://repo1.maven.org/maven2/com/squareup/okhttp3/okhttp/maven-metadata.xml ; okhttp 5.5.1 Gradle module ; https://github.com/square/okhttp/blob/master/CHANGELOG.md | Confirmed (version) / Inferred (compat) | 5.5.1 released 2026-10-22. Depends on `kotlin-stdlib:2.2.21`, so Kotlin 2.2.10 can read it. Since 5.0.0 OkHttp is "packaged as separate JVM and Android artifacts", resolved automatically through Gradle metadata. The changelog pages read did not state 4.x binary compatibility. Inferred safe; fallback is to drop the explicit dependency and use Retrofit's 4.12.0 |
| Moshi instead? | No | none | Inferred | kotlinx.serialization has a first-party Retrofit converter and is a compiler plugin that moves in lockstep with the Kotlin version. Moshi codegen would add another KSP processor. Moshi offers no advantage here. Not researched further |

### 4. JVM testing (Room DAOs, ViewModel StateFlows) under `testDebugUnitTest`

| Item | Recommended version / coordinates | Source | Confidence | Notes |
|---|---|---|---|---|
| Robolectric | `org.robolectric:robolectric:4.18.1` (testImplementation) | https://repo1.maven.org/maven2/org/robolectric/robolectric/maven-metadata.xml ; https://github.com/robolectric/robolectric/releases | Confirmed | Latest (2026-11-18). 4.18 minimum SDK is 24. Native SQLite is the default mode |
| Highest SDK supported | SDK 37 | https://github.com/robolectric/robolectric/releases/tag/robolectric-4.17 | Confirmed | "Robolectric 4.17 supports SDK 37" |
| JDK | JDK 21 or later; local and CI use 25 | https://github.com/robolectric/robolectric/releases/tag/robolectric-4.16 | Confirmed (21 for SDK 36) / Inferred (25) | 4.16: "you need to use JDK 21 if running tests with SDK 36 target". The SDK 37 requirement is not stated (assume at least 21). JDK 25 is never mentioned. 4.18 notes mention handling "JDK 24+" native-access warnings, which suggests newer JDKs are exercised. Unverified for 25 |
| SDK selection | Default = module `targetSdk` (37). Fallback pin: `src/test/resources/robolectric.properties` with `sdk=36`, or `@Config(sdk = [36])` | https://robolectric.org/configuring/ | Confirmed | `@Config` overrides properties files. A top-level (default package) properties file applies to all tests |
| Gradle setup | `android { testOptions { unitTests { isIncludeAndroidResources = true } } }` | https://robolectric.org/getting-started/ | Confirmed | Getting-started shows version 4.18. It notes JDK 17+ "requires `--add-opens` flags" via `it.jvmArgs(...)` in some setups. Add only if a test fails with an illegal-access error |
| androidx.test | `androidx.test:core:1.7.0`, `androidx.test.ext:junit:1.3.0` (testImplementation) | https://developer.android.com/jetpack/androidx/releases/test | Confirmed | Latest stable (2025-07-30). Gives `ApplicationProvider` and `AndroidJUnit4` for Robolectric tests. `ext:junit` 1.3.0 is already in the catalog as `androidx-junit` |
| Coroutines test | `org.jetbrains.kotlinx:kotlinx-coroutines-test:1.11.0` | https://repo1.maven.org/maven2/org/jetbrains/kotlinx/kotlinx-coroutines-test/maven-metadata.xml ; coroutines releases | Confirmed | 1.11.0: "Kotlin was updated to 2.2.20", so Kotlin 2.2.10 can read it. Align core and android through `kotlinx-coroutines-bom:1.11.0` (the BOM artifact exists. Version alignment is inferred) |
| Turbine | `app.cash.turbine:turbine:1.2.1` | https://repo1.maven.org/maven2/app/cash/turbine/turbine/maven-metadata.xml | Confirmed | Latest (2025-06-11) |
| JUnit | `junit:junit:4.13.2` (already present) | existing catalog | Confirmed | Robolectric and `AndroidJUnit4` are JUnit 4 based |

### 5. libphonenumber

| Item | Recommended version / coordinates | Source | Confidence | Notes |
|---|---|---|---|---|
| Artifact | **`com.googlecode.libphonenumber:libphonenumber:9.0.44`** | https://repo1.maven.org/maven2/com/googlecode/libphonenumber/libphonenumber/maven-metadata.xml | Confirmed | Latest (2026-11-19). Loads metadata from classpath resources, so `PhoneNumberUtil.getInstance()` works in a plain JVM unit test with no Context |
| Android fork | `io.michaelrocks:libphonenumber-android:9.0.40`. **Not recommended** | https://repo1.maven.org/maven2/io/michaelrocks/libphonenumber-android/maven-metadata.xml ; https://github.com/MichaelRocks/libphonenumber-android | Confirmed | 4 releases behind (2026-09-25). README: "`PhoneNumberUtil` doesn't contain a `getInstance()` method" and the default is `createInstance(Context)`. That conflicts with Context-free JVM tests. It exists because upstream "uses `Class.getResourceAsStream()` method, which is very slow on Android" |
| Startup cost on Android | Mitigate in code, not by switching artifact | https://github.com/google/libphonenumber/blob/master/FAQ.md | Confirmed (FAQ) / Inferred (plan) | FAQ: "Do not call `PhoneNumberUtil` API on the main thread." It also allows a custom `MetadataLoader` that reads metadata as Android assets "optimized for speed". Plan: respond "allow" first (spec rule), then normalise and look up on a background dispatcher. Warm `PhoneNumberUtil.getInstance()` on a background thread at app start. Keep the normaliser behind an interface so a `MetadataLoader` or the fork can be swapped in later if S4 measurements show it is needed |

### 6. Australian fictional numbers (ACMA) and libphonenumber behaviour

ACMA page: https://www.acma.gov.au/phone-numbers-use-tv-shows-films-and-creative-works. The page timed out on every direct fetch today (three URLs tried), so the content below is confirmed through search-engine excerpts of that page. A secondary guide reports the ACMA page was last updated 2026-09-03 and lists "eight geographic blocks of 10,000 numbers and 41 single numbers".

| Type | Reserved numbers | Confidence | Notes |
|---|---|---|---|
| Geographic | (02) 5550 xxxx, (02) 7010 xxxx, (03) 5550 xxxx, (03) 7010 xxxx, (07) 5550 xxxx, (07) 7010 xxxx, (08) 5550 xxxx, (08) 7010 xxxx | Confirmed (excerpt) | Whole 10,000-number blocks. **7010 blocks exist as well as 5550** |
| Mobile | **Individual numbers, not a block.** Confirmed in excerpts: 0491 570 006, 0491 570 110, 0491 570 156, 0491 570 157, 0491 570 158, 0491 570 159, 0491 570 313, 0491 570 737, 0491 571 266, 0491 579 212, 0491 579 455, 0491 579 760 | Confirmed (excerpt) | The orchestrator's "0491 57x xxx ranges" is **not** correct. Other 0491 57x numbers may be real. Use only listed numbers. The full list (more numbers in 0491 572-578) was not visible |
| Freephone | 1800 160 401 | Confirmed (excerpt) | Other 1800 numbers on the page not confirmed today |
| Local rate (1300) | Page has a local-rate list | Confirmed (excerpt) that the list exists; specific numbers **unverified** | Do not use any 1300 number in demo data until read off the page |

libphonenumber results. Tested today on Google's official demo, which runs the Java library (https://libphonenumber.appspot.com/phonenumberparser?number=...&country=AU). The demo does not state its library version.

| Input (region AU) | isPossible | isValid | Type | E.164 |
|---|---|---|---|---|
| 0491570006 | true | true | MOBILE | +61491570006 |
| `+61 491 570 006` | true | true | MOBILE | +61491570006 |
| 0255501234 | true | true | FIXED_LINE | +61255501234 |
| `(02) 5550 1234` | true | true | FIXED_LINE | +61255501234 |
| 0355501234 | true | true | FIXED_LINE | +61355501234 |
| 0755501234 | true | true | FIXED_LINE | +61755501234 |
| 0855501234 | true | true | FIXED_LINE | +61855501234 |
| 0270101234 | true | true | FIXED_LINE | +61270101234 |
| 0370101234 | true | true | FIXED_LINE | +61370101234 |
| 0770101234 | true | true | FIXED_LINE | +61770101234 |
| 0870101234 | true | true | FIXED_LINE | +61870101234 |
| 1800160401 | true | true | TOLL_FREE | +611800160401 |
| 1300975707 | true | true | SHARED_COST | +611300975707 |

Conclusion (Confirmed for the demo's library build, Inferred for 9.0.44): **`isValidNumber` rejects none of the ACMA fictional ranges tested**, so strict validation would not break demo data today. I still recommend the normaliser use `parse()` + `isPossibleNumber()` for store and lookup, and **not** require `isValidNumber()`. Matching only needs a canonical form. Caller-ID strings arrive in many formats, and validity depends on metadata that changes between releases. Add a canary unit test asserting every demo-data number is `isValidNumber == true` and normalises to its expected E.164. A future libphonenumber bump that reclassifies a fictional range then fails loudly in CI instead of silently breaking demo mode. Note that 1800/1300 numbers produce `+611800...`/`+611300...` E.164 strings. These match consistently but are not internationally diallable (AU metadata `noInternationalDialling` covers `1[38]00\d{6}`).

### 7. Backend (Python)

| Item | Recommended version | Source | Confidence | Notes |
|---|---|---|---|---|
| Python for Docker | **`python:3.14-slim`** (currently 3.14.10, Debian trixie) | https://hub.docker.com/_/python ; https://devguide.python.org/versions/ | Confirmed | 3.14 is in bugfix since 2025-10-07 and matches local 3.14.7. 3.15 was released 2026-10-09 and is also supported by most packages below. httpx does not yet list a 3.15 classifier, and 3.14 has a year of ecosystem maturity |
| FastAPI | 0.165.0 (`fastapi[standard]` if using `fastapi run`) | https://pypi.org/pypi/fastapi/json | Confirmed | requires_python >=3.11. Classifiers 3.11-3.15. Requires `starlette>=1.6.0`, `pydantic>=2.9.0` |
| Pydantic | 2.14.4 (pydantic-core 2.50.5) | https://pypi.org/project/pydantic/ ; https://pypi.org/project/pydantic-core/#files | Confirmed | Released 2026-11-19. Classifiers 3.10-3.15. pydantic-core has cp314 and cp315 manylinux x86_64 wheels |
| pydantic-settings | 2.16.3 | https://pypi.org/pypi/pydantic-settings/json | Confirmed | 2026-11-13. >=3.11. Classifiers 3.11-3.15 |
| uvicorn | 0.55.0 (`uvicorn[standard]`) | https://pypi.org/pypi/uvicorn/json | Confirmed | >=3.11. Classifiers 3.11-3.15. The `standard` extra installs uvloop only on non-Windows, so local Windows dev is fine |
| httpx (TestClient) | 0.29.0 (dev dependency) | https://pypi.org/project/httpx/ ; https://fastapi.tiangolo.com/tutorial/testing/ | Confirmed | 2026-11-26. >=3.10. Classifiers 3.10-3.14. FastAPI docs: "To use `TestClient`, first install `httpx`." 1.0 exists only as dev pre-releases. Do not use them |
| pytest | 9.2.0 | https://pypi.org/project/pytest/ | Confirmed | 2026-10-27. >=3.10. Classifiers to 3.15 |
| ruff | 0.17.6 | https://pypi.org/project/ruff/ ; https://docs.astral.sh/ruff/settings/ | Confirmed | 2026-11-19. `target-version` accepts `py314` and `py315`. Default is `py311`. It is inferred from `requires-python` in pyproject.toml if not set |
| scikit-learn (Stage 6) | 1.9.1 | https://pypi.org/project/scikit-learn/#files | Confirmed | 2026-09-10. **Publishes cp314 manylinux x86_64 wheels** (also cp315, cp313). Dependencies numpy 2.5.5 and scipy 1.18.1 both have cp314 manylinux x86_64 wheels (https://pypi.org/project/numpy/#files, https://pypi.org/project/scipy/#files). No compiler is needed in the slim image |
| Cloud Run container contract | Listen on `0.0.0.0:$PORT` (default 8080). Image must be linux/amd64 | https://docs.cloud.google.com/run/docs/container-contract | Confirmed | "must listen for requests on `0.0.0.0`" and "should *not* listen on `127.0.0.1`". `PORT` is injected (default 8080). Must start listening within 4 minutes. File system is writable in-memory and counts against memory. No root requirement either way: if the specified user does not exist Cloud Run runs as root, and setuid/sudo are unsupported. A non-root `USER` is good practice (inferred), not required |
| FastAPI Docker guidance | Exec-form `CMD`, single process per container | https://fastapi.tiangolo.com/deployment/docker/ | Confirmed | "always use the **exec** form of the `CMD` instruction" so lifespan and graceful shutdown work. In clusters, use "a **single Uvicorn process** per container". Add `--proxy-headers` behind a TLS-terminating proxy (Cloud Run is one, inferred) |

### 8. CI (S1-4)

| Item | Recommended | Source | Confidence | Notes |
|---|---|---|---|---|
| actions/checkout | `@v7` (latest v7.0.1) | https://github.com/actions/checkout/releases | Confirmed | v7.0.0 blocks checking out fork PRs under `pull_request_target`/`workflow_run`. Irrelevant for `push`/`pull_request` workflows |
| actions/setup-java | `@v6` with `distribution: temurin`, `java-version: '25'` | https://github.com/actions/setup-java/releases | Confirmed | v6.3.0 latest. v6.0.0 notes "Test Temurin 25 on hosted runners" |
| actions/setup-python | `@v7` with `python-version: '3.14'` | https://github.com/actions/setup-python/releases | Confirmed | v7.1.0 latest. v6 moved to Node 24 and needs runner v2.327.1 or later (GitHub-hosted runners satisfy this) |
| gradle/actions/setup-gradle | `@v6` | https://github.com/gradle/actions/releases ; https://github.com/gradle/actions/blob/main/docs/setup-gradle.md | Confirmed | v6.4.1 latest. **v6 default caching ("enhanced") uses a closed-source commercial component**, "free for all public repositories". `cache-provider: basic` is the MIT-licensed alternative. The repo is public, so the default is free. Choose `basic` if you want only open-source components (decision for Benjamin) |
| Runner | `ubuntu-latest` = **Ubuntu 26.04** (image 20261122.9.1) | https://github.com/actions/runner-images ; https://github.com/actions/runner-images/blob/main/images/ubuntu/Ubuntu2604-Readme.md | Confirmed | Android SDK installed at `ANDROID_HOME=/usr/local/lib/android/sdk`. Platforms include **android-37.0**, 37.1 and 37.2. Build-tools include 36.0.0 (AGP 9.4 default) and 37.0.0. JDK 25.0.5 is the default (vendor not named). Python 3.14.10 and 3.15.2 cached |
| Extra Android SDK step | Not needed | same | Inferred | No `android-actions/setup-android` or sdkmanager step should be needed for compileSdk 37. Verify on the first run. If AGP reports a missing platform package, add an `sdkmanager "platforms;android-37.0"` step |

## What this means for the build

Proposed additions to `android/gradle/libs.versions.toml`. Versions come from the tables above. Names are suggestions.

```toml
[versions]
ksp = "2.3.14"
hilt = "2.60.1"
androidxHilt = "1.4.0"
room3 = "3.0.3"
sqlite = "2.7.1"
retrofit = "3.0.0"
okhttp = "5.5.1"
kotlinxSerialization = "1.9.0"   # newest built for Kotlin 2.2; bump only together with `kotlin`
coroutines = "1.11.0"
libphonenumber = "9.0.44"
robolectric = "4.18.1"
androidxTestCore = "1.7.0"
turbine = "1.2.1"

[libraries]
hilt-android = { group = "com.google.dagger", name = "hilt-android", version.ref = "hilt" }
hilt-compiler = { group = "com.google.dagger", name = "hilt-compiler", version.ref = "hilt" }
androidx-hilt-lifecycle-viewmodel-compose = { group = "androidx.hilt", name = "hilt-lifecycle-viewmodel-compose", version.ref = "androidxHilt" }
androidx-room3-runtime = { group = "androidx.room3", name = "room3-runtime", version.ref = "room3" }
androidx-room3-compiler = { group = "androidx.room3", name = "room3-compiler", version.ref = "room3" }
androidx-sqlite-framework = { group = "androidx.sqlite", name = "sqlite-framework", version.ref = "sqlite" }
retrofit = { group = "com.squareup.retrofit2", name = "retrofit", version.ref = "retrofit" }
retrofit-converter-kotlinx-serialization = { group = "com.squareup.retrofit2", name = "converter-kotlinx-serialization", version.ref = "retrofit" }
okhttp = { group = "com.squareup.okhttp3", name = "okhttp", version.ref = "okhttp" }
kotlinx-serialization-json = { group = "org.jetbrains.kotlinx", name = "kotlinx-serialization-json", version.ref = "kotlinxSerialization" }
kotlinx-coroutines-bom = { group = "org.jetbrains.kotlinx", name = "kotlinx-coroutines-bom", version.ref = "coroutines" }
kotlinx-coroutines-test = { group = "org.jetbrains.kotlinx", name = "kotlinx-coroutines-test" }
libphonenumber = { group = "com.googlecode.libphonenumber", name = "libphonenumber", version.ref = "libphonenumber" }
robolectric = { group = "org.robolectric", name = "robolectric", version.ref = "robolectric" }
androidx-test-core = { group = "androidx.test", name = "core", version.ref = "androidxTestCore" }
turbine = { group = "app.cash.turbine", name = "turbine", version.ref = "turbine" }

[plugins]
ksp = { id = "com.google.devtools.ksp", version.ref = "ksp" }
hilt = { id = "com.google.dagger.hilt.android", version.ref = "hilt" }
androidx-room3 = { id = "androidx.room3", version.ref = "room3" }
kotlin-serialization = { id = "org.jetbrains.kotlin.plugin.serialization", version.ref = "kotlin" }
```

- Root `build.gradle.kts`: add `ksp`, `hilt`, `androidx-room3` and `kotlin-serialization` with `apply false`.
- `app/build.gradle.kts`: apply them. Set `minSdk = 29` and Java 17. Add `testOptions.unitTests.isIncludeAndroidResources = true`.
- Wire Hilt with `ksp(libs.hilt.compiler)` and Room with `ksp(libs.androidx.room3.compiler)`.
- Unit-test dependencies (`testImplementation`): robolectric, androidx-test-core, androidx-junit, kotlinx-coroutines-test (via the BOM platform), turbine, junit.
- Backend `requirements.txt`: `fastapi==0.165.0`, `pydantic==2.14.4`, `pydantic-settings==2.16.3`, `uvicorn[standard]==0.55.0`.
- Backend `requirements-dev.txt`: `-r requirements.txt`, `pytest==9.2.0`, `httpx==0.29.0`, `ruff==0.17.6`.
- Dockerfile: `FROM python:3.14-slim`, exec-form CMD bound to `0.0.0.0` on 8080 / `$PORT` (see gotcha 17).

## Gotchas and things the builders must do

1. **`minSdk` must be 29.** (Orchestrator update, 2026-11-29: the project was recreated after this research started. It now has `minSdk = 29` and package `au.com.callready`, with the same AGP, Gradle and Kotlin versions. Nothing to fix; the builder only confirms it.)
2. **Java 11 to 17.** The template has `VERSION_11`. The official Hilt page says Java 17 is required by Compose and Hilt. With built-in Kotlin, `jvmTarget` follows `targetCompatibility`. Do not add `kotlinOptions {}` (removed with built-in Kotlin; use `kotlin { compilerOptions {} }` if ever needed).
3. **Do not apply `org.jetbrains.kotlin.android` or `kotlin-kapt`.** AGP 9 built-in Kotlin rejects both. Everything runs on KSP.
4. **KSP 2.3.14, not 2.3.13** (regression). AGP 9.4 only enforces a minimum of `2.2.10-2.0.2`. Declare KSP in the root `plugins {}` with `apply false`.
5. **Kotlin 2.2.10 cannot reliably read libraries built with Kotlin 2.4.** kotlinx.serialization must stay at 1.9.0. If any build fails with "Module was compiled with an incompatible version of Kotlin. The binary version of its metadata is 2.x.0, expected version is 2.2.0", do not downgrade the library at random. Bump the single `kotlin` catalog entry to **2.3.21**. That moves the compose and serialization plugins and aligns KGP, and allows kotlinx-serialization-json 1.11.0. AGP docs allow KGP above 2.2.10.
6. **Hilt compiler artifact is `hilt-compiler`** (dagger.dev). Ignore the stale 2.57.1 / `hilt-android-compiler` snippet on developer.android.com.
7. **Hilt 2.60's Gradle plugin errors if you set an option it controls.** Do not hand-set Hilt processor arguments. If adding other KSP/AP args, append (`+=`) rather than overwrite (dagger.dev warning).
8. **`hiltViewModel()` comes from `androidx.hilt:hilt-lifecycle-viewmodel-compose`** (package `androidx.hilt.lifecycle.viewmodel.compose`). It is no longer in `hilt-navigation-compose`.
9. **Room 3 API differences the builder must not get wrong:**
   - Imports are `androidx.room3.*`.
   - Use `@ColumnTypeConverter` / `@ColumnTypeConverters`, not `@TypeConverter` / `@TypeConverters`.
   - Every DAO function is `suspend` or returns `Flow`.
   - `setDriver(AndroidSQLiteDriver())` is mandatory.
   - No `allowMainThreadQueries`, `runInTransaction` or `Executor`. Use `withWriteTransaction`, `useWriterConnection` and `setQueryCoroutineContext`.
   - Destructive migration before v0.1 is still available (`fallbackToDestructiveMigration`).
10. **In app-module JVM tests, use `AndroidSQLiteDriver`, not `BundledSQLiteDriver`.** The bundled driver's Android variant ships Android-ABI native libraries that will not load on a desktop JVM (inferred).
11. **Apply the `androidx.room3` plugin with `room3 { schemaDirectory("$projectDir/schemas") }`.** Commit `android/app/schemas/`, and check `.gitignore` does not exclude it.
12. **Do not put `@Parcelize` on Room entities** (KSP issue 3053 on AGP 9 built-in Kotlin).
13. **Robolectric runs against `targetSdk` 37 by default** and needs JDK 21 or later. The first run downloads the SDK 37 android-all jar, so CI needs network and the first run is slower. If SDK 37 misbehaves, pin `sdk=36` in `src/test/resources/robolectric.properties` and record why.
14. **Never call libphonenumber on the main thread** (official FAQ). In the screening service: `respondToCall(allow)` first, then normalise and look up on `Dispatchers.Default`/`IO`. Warm `PhoneNumberUtil.getInstance()` in the background at app start. The normaliser must stay Context-free so S1-3 tests are plain JUnit (no Robolectric needed).
15. **Normaliser policy:** `parse(raw, "AU")` + `isPossibleNumber` → `format(E164)`. Null, blank or unparseable input (private/withheld) returns null. Add the demo-number canary test described in section 6.
16. **Demo data: fictional mobiles are individual numbers, not a 0491 57x block.** Use only numbers listed by ACMA (section 6). Prefer the (0x) 5550 / 7010 landline blocks and the confirmed mobiles. No 1300 numbers until confirmed.
17. **Dockerfile:** exec-form `CMD` does not expand `$PORT`. Either hard-code `--port 8080` (Cloud Run's default) or use `CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8080}"]` (exec keeps signal handling). Never bind 127.0.0.1. Build for linux/amd64. Create a non-root user (good practice). `fastapi run` needs `fastapi[standard]`. CLAUDE.md already uses `uvicorn` directly, so stay consistent with that.
18. **httpx is a dev dependency**, needed by `fastapi.testclient.TestClient`. Pin `httpx==0.29.0`. Do not pick up the 1.0 dev pre-releases.
19. **ruff:** set `requires-python = ">=3.14"` (or `target-version = "py314"`) in `backend/pyproject.toml`.
20. **CI runner drift:** `ubuntu-latest` moved to 26.04. Pin `runs-on: ubuntu-26.04` for reproducibility (inferred recommendation).
21. **setup-gradle v6 caching licence:** the default is free for this public repo. `cache-provider: basic` avoids the closed-source component. Pick one deliberately.
22. **Gradle daemon toolchain is pinned to JDK 25** (`gradle-daemon-jvm.properties`). setup-java's Temurin 25 satisfies it. Without it, Gradle downloads a JDK through foojay.
23. **JetBrains' KGP compatibility table** does not list AGP 9.4 with KGP 2.2.10. That is expected. Google's AGP 9.0-9.5 docs make 2.2.10 the default.
24. **When AGP is later upgraded to 9.6 or later:** its default KGP becomes 2.4.20, but the compose plugin's declared 2.2.10 still pins KGP. AGP also stops constraining KSP. Upgrade Kotlin and kotlinx.serialization together at that point.

## Unresolved (could not confirm from docs; prove on first build/test)

1. **Room 3 + Robolectric + `AndroidSQLiteDriver` in-memory DAO tests under `testDebugUnitTest`.** Not documented anywhere, and Google says it does not recommend Robolectric for Room. Gate for S1-2: write one DAO insert/query test first and run it. If it cannot be made to pass within the session, fall back to **Room 2.8.5** (`androidx.room:room-runtime` / `room-compiler` / plugin `androidx.room`). Entity and DAO annotations are nearly identical. Drop `setDriver`, use `@TypeConverter`, and Room 2 + Robolectric is long-established. Record the outcome in `docs/decisions/`.
2. **Robolectric 4.18.1 on JDK 25 with SDK 37.** Not stated in release notes.
3. **Kotlin 2.2.10 reading Hilt 2.60.1 artifacts** (built with Kotlin 2.3.21). Kotlin's policy is that one-version-ahead binaries are "preferably" readable, not guaranteed. See gotcha 5 for the fix if it fails.
4. **KSP 2.3.x minimum KGP** is not officially documented. Only a secondary source says 2.2.x or later works.
5. **ACMA page not fetched directly.** The geographic blocks and 12 mobile numbers are confirmed via search excerpts. The remaining mobile numbers, other 1800 numbers and all 1300 numbers are unconfirmed. Benjamin: open https://www.acma.gov.au/phone-numbers-use-tv-shows-films-and-creative-works in a browser and paste the list into `demo-data/README.md` before S1-5.
6. **libphonenumber version behind the online demo is unknown.** The S1-3 canary test with 9.0.44 settles it.
7. **Whether `compileSdk { version = release(37) }` resolves to the runner's preinstalled `android-37.0` without a download.** Check the first CI log.
8. **`androidx.room3` Gradle plugin with AGP 9.4 built-in Kotlin and `org.gradle.configuration-cache=true`.** Not documented. Check in S1-1.
9. **Retrofit 3.0.0 (built against OkHttp 4.12) with OkHttp 5.5.1.** Compatibility not stated in the changelog sections read. Fallback: remove the explicit OkHttp dependency.

## Outcome after S1-1 (orchestrator, 2026-11-29)

Settled by the S1-1 build and confirmed by the reviewer's own run (Temurin JDK 25.0.4, Windows 11):

- **Unresolved 2: settled.** Robolectric 4.18.1 runs on JDK 25 against SDK 37 with no `robolectric.properties` pin. Unit-test JVMs need `--enable-native-access=ALL-UNNAMED` to avoid JDK 24+ restricted-method warnings.
- **Unresolved 3: settled.** Hilt 2.60.1 compiles with Kotlin 2.2.10, no warnings. Note that `hilt-android` pulls `kotlin-stdlib` up to 2.3.21 while the compiler stays at 2.2.10. If a later dependency pulls stdlib 2.4.x the build will break; the fix is gotcha 5 (raise `kotlin` to 2.3.21).
- **Unresolved 4: settled in practice.** KSP 2.3.14 works with AGP 9.4.1 built-in Kotlin 2.2.10 (Hilt code is generated).
- **Unresolved 8: partly settled.** The `androidx.room3` plugin applies and works with the configuration cache, but Room's processor has not run against a real `@Database` yet. S1-2 is the first real test.
- **Unresolved 9: settled.** Retrofit 3.0.0 works with OkHttp 5.5.1; the explicit OkHttp pin stays.
- **New finding:** OkHttp 5's Android artifact (`okhttp-android`) declares the INTERNET permission in its own manifest. The app strips it with `tools:node="remove"` until the first ticket that makes a network call (S5-1), which must replace that line with a plain `uses-permission`. Without it the failure only shows on a device, not in JVM tests.
- **New finding:** the same artifact registers an androidx.startup initializer that runs at process start, including when the system starts the app for the call screening service. It makes no network call. S4 can remove it if process start needs to be minimal.
- **New finding for S1-4:** Robolectric downloads its 249 MB SDK jar into `~/.m2/repository/org/robolectric`, outside Gradle's cache, so CI needs its own cache step for that folder. Nine of the lint warnings are online newer-version checks, so CI must not fail on warning counts.
- **Changed from this note: `httpx2==2.16.2` replaces `httpx==0.29.0`** (gotcha 18 is superseded). Starlette 1.10's test client prefers `httpx2` and only falls back to `httpx` with a deprecation warning; `httpx` 0.29.0 is also outside the range Starlette's own extras declare. Starlette is not pinned, so a later release could have broken every test on a fresh install. pytest now runs with `filterwarnings = ["error"]`.
- **New finding: FastAPI 0.165 has built-in OpenTelemetry instrumentation, on by default, that is not middleware.** While active it holds the raw request body and validation errors where an installed processor could export them. No SDK is installed, so it did nothing, but `create_app` now turns every part of it off and a test fails if it is re-enabled. Never install `fastapi[standard]`, which pulls in the SDK and exporters.
- **Still open:** unresolved 1 (Room 3 in-memory DAO tests, the S1-2 gate), 5 (ACMA list), 6 (S1-3 canary test) and 7 (first CI log).

## Outcome after S1-2 (orchestrator, 2026-11-29)

- **Unresolved 1: settled. The project stays on Room 3.0.3.** In-memory DAO tests work under `testDebugUnitTest` with Robolectric 4.18.1 on SDK 37 and JDK 25, using `Room.inMemoryDatabaseBuilder<CallReadyDatabase>(context).setDriver(AndroidSQLiteDriver()).build()`. No SDK pin and no extra dependencies were needed. The Room 2.8.5 fallback was not used.
- **Unresolved 8: settled.** Room's KSP processor runs against the real `@Database` with built-in Kotlin and the configuration cache, and exports the schema to `android/app/schemas/`.
- **Corrections to gotcha 9, from the Room 3.0.3 sources:** `build()` falls back to `AndroidSQLiteDriver` when no driver is set (the project sets it explicitly anyway), and `allowMainThreadQueries()` still exists.
- **Things later tickets must know:**
  - `ApplicationProvider.getApplicationContext()` needs its type written out (`getApplicationContext<Context>()`) when passed to Room 3's overloaded builders.
  - Robolectric's SQLite is newer than the one on API 29 (3.22). JVM tests will not catch SQL that is too new for minSdk 29, such as `NULLS LAST` (needs 3.30). Reason about new SQL by hand or test on an API 29 emulator.
  - Do not use `REPLACE` on any parent table (`application`, `contact`): SQLite's REPLACE deletes the row first, which cascades to its children.
  - Every schema-changing ticket must bump the database `version` and commit the new schema JSON. If an entity changes without a version bump, the app crashes on open ("Room cannot verify the data integrity"); the destructive-migration fallback does not cover that case.
- **Points raised by the S1-2 review.** The first four were decided by Benjamin the same day; see `2026-11-29-data-model-decisions-after-s1-2.md`. The last two are still open.
  - Before S7-2 (real data on the phone): the destructive-migration fallback is still on, and migrations are not written until P-5. A schema bump after S7-2 would wipe real data. Remove the fallback or limit it to debug builds first.
  - Before S5-4: F5 asks for "next step and date", but section 6's CallLog has `nextStep` and no date. Either the form writes the date to `Application.nextStepDue`, or CallLog gains a date field (spec change).
  - Before S6-1: `MatchScore.score` is an Int (0-100). The backend must round, or the column changes type before any data exists.
  - Before S3-2: `Contact.name` is required. Decide what is stored when the user only has a number.
  - S1-5: every demo CallLog must be linked to a demo application, because a CallLog with no application has no demo marker and would survive demo deletion. Call only `deleteAllDemoData()`, never its two halves.
  - S3-5: the live count includes demo applications. Decide what demo mode does to the caller alert for real calls.

## Outcome after S1-3 (orchestrator, 2026-11-29)

- **Unresolved 6: settled.** With libphonenumber 9.0.44, every sampled ACMA fiction number normalises to the expected E.164 and passes `isValidNumber`: the 12 confirmed mobiles, the (02)/(03)/(07)/(08) 5550 and 7010 blocks sampled at 0000 and 9999, and 1800 160 401. A canary test in the Android suite keeps this true on library upgrades.
- **Finding:** libphonenumber's general possibility check accepts an eight-digit Australian number with no area code (for example "5550 0100") and would format it as a wrong E.164. The normaliser rejects these with an extra fixed-line check. Validity still does not gate the result.
- **Finding:** Android can hand over an incoming number as a percent-encoded `tel:` URI (`tel:%2B61...`). The normaliser decodes it; without that, every call would look withheld.
- **Unresolved 5 still open:** the ACMA page itself has not been read directly. Benjamin to confirm the list in a browser before S1-5 relies on it.

## Outcome after S1-4: first CI run (orchestrator, 2026-11-29)

Both workflows ran green on GitHub for commit `d3d57df` (Android run 46248305528, Backend run 46248171313).

- **Unresolved 7: settled.** The `ubuntu-26.04` runner (image 20261122.9.1) ships `android-37.0`, and `compileSdk { version = release(37) }` resolved to it with no SDK download or licence prompt.
- The `ubuntu-26.04` label is served. actionlint 1.7.12 calls it unknown; that is a false positive.
- Robolectric runs on Linux: 27 suites, 261 tests, 0 failures, the same as on Windows. Its SDK jar was downloaded once and saved to the dedicated cache.
- The Room schema generated on Linux matches the file committed from Windows.
- Lint on the runner reported 0 errors and 18 warnings, one more than locally. The extra one is an online newer-version check, which is why the job does not fail on warning counts.
- Cold Android run: 3 minutes 55 seconds.
- Known quirk: `gh run download` of the `android-reports` artifact fails to fully extract on Windows, because two test-report folders differ only by letter case. The XML results still extract; view the HTML report on GitHub or on Linux.

## Outcome after S1-5 (orchestrator, 2026-11-29)

- **Unresolved 5: settled by Benjamin.** He checked the ACMA fiction-numbers page in a browser before the S1-5 commit and reported the blocks checked. Details are in `2026-11-29-demo-data-format.md`.
- The demo set uses only numbers from the Android canary allow-list, which now also holds two specific landlines from the (03) 7010 and (02) 5550 blocks.

## Still to test on the real phone

Nothing in Stage 1 depends on the phone. Carry forward to S4: measure libphonenumber's first-call latency inside the `CallScreeningService` on the phone. The spec's allow-first rule means it cannot delay the response, but it affects how quickly the notification appears. If it is slow, consider the asset-based `MetadataLoader` from the libphonenumber FAQ.

## Changes needed to docs/SPEC.md, if any

- None required.
- Optional: section 3 "Android architecture" could name **Room 3 (androidx.room3)** explicitly once the S1-2 gate passes, or Room 2.8 if it falls back. Benjamin to approve.
- Resolved before S1-1: the recreated project already has `minSdk = 29`, matching the spec.
- CLAUDE.md "Android conventions" could add "KSP only (no kapt), Java 17". Optional.
