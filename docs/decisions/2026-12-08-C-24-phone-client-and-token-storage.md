# C-24: the phone's HTTP client, token storage, backup and the sign-in screen: what the documentation says (S4-2, S4-3)

Date: 2026-12-08
Decided by: Benjamin, for the ten rulings of 8 December 2026 recorded below. The findings themselves choose nothing
Researched by: `docs-researcher` for S4-2 and S4-3
Status: Findings, with Benjamin's ten rulings of 8 December 2026 for S4-2; S4-2 built on 8 December 2026 (see "Addition, S4-2" below); S4-3 still to be built
Affects: CR-06; C-02 (its S4-2 row), C-12 ("Addition, S3-2b", item 2 of "For S4-3"; "Addition, S4-1", the S4-2 rows of the security review's table), C-21 (the list headed **S4-2**, items 1 to 12), C-22 (E3, E4, E5); the backlog's S4-2 and S4-3 lines; `android/app/src/main/AndroidManifest.xml`, `android/app/src/main/res/xml/backup_rules.xml`, `android/app/src/main/res/xml/data_extraction_rules.xml`, `android/app/src/main/java/au/com/callready/di/NetworkModule.kt`, `android/app/src/main/java/au/com/callready/data/remote/CallReadyApi.kt`; `docs/decisions/2026-11-29-stage1-library-versions.md` (its S5-1 sentence). The research wrote no file but this note, and ran no build, emulator, device or git command

## What was asked

S4-2 builds the phone's Retrofit client, the token sign-in screen and encrypted storage for the token. S4-3 builds sync and the outbox retry. C-02's S4-2 row ends "`docs-researcher` confirms the current encrypted-storage library first", and C-12 asks for the phone client's default read timeout before S4-3 relies on it. Six questions:

1. **Encrypted storage for the token, as of today.** The state of `androidx.security:security-crypto`; what Android's documentation now recommends for a small secret such as an access token; for each candidate, its artifact and latest stable version, whether it is maintained, its minimum API level, what it needs from the Keystore, and its documented failure modes. Choose nothing.
2. **Keeping the token and the database out of backup and device transfer.** How `android:allowBackup`, `android:fullBackupContent` and `android:dataExtractionRules` work; the default for an app that targets 37; how to exclude one file, preferences file or database; whether Keystore keys are backed up; what a restored encrypted file does without its key; what the repository's two rule files do as they stand.
3. **OkHttp 5.5.1 and Retrofit 3.0.0 defaults.** Timeouts; redirects, https to http included, and how to turn them off; the `Authorization` header on a redirect to another host; what `HttpLoggingInterceptor` logs and how it redacts; how a 429's `Retry-After` reaches the caller; whether the pinned versions are current.
4. **A debuggable build holding real data** (C-21, S4-2 item 6). Documented facts only.
5. **The sign-in screen's password field** in Compose. Short.
6. **Restoring the INTERNET permission**, and any Android 17 behaviour for an app that uses only loopback or a LAN address (C-22 E4 is cited, not repeated).

Build facts, from the files: `minSdk = 29`, `targetSdk = 37`, `compileSdk` `release(37)` (`android/app/build.gradle.kts`); `retrofit = "3.0.0"`, `okhttp = "5.5.1"`, `composeBom = "2026.02.01"`, `room3 = "3.0.3"` (`android/gradle/libs.versions.toml`). Benjamin's phone runs Android 16 (C-22, "The phone test", check 0). It is reached by wireless debugging with `adb reverse tcp:8443 tcp:8443` (C-22, ruling 11), and the app is to reach the server at `https://localhost:8443/` (`docs/deployment.md`, line 555).

## How this was read

- Every page and file was read on 8 December 2026.
- developer.android.com pages were fetched in the Markdown form the site serves. Most show no "Last updated" date in that form. Where a page names a date or version (release notes, the AndroidX table), that is given.
- Each statement carries one label:
  - **Documented**: an official page, or a library's own published documentation (README, changelog), says it. The sentence is quoted exactly. Link markup is dropped; code formatting is kept.
  - **(L)** after a label marks a statement that rests on a page read from `github.com/square/okhttp` or `github.com/square/retrofit` (both displayed as `lysine-dev/...`) or from `lysine.dev`. Whose pages these now are could not be accounted for (see the bullet on the Gradle cache's POMs below). The statements so marked are: in 3a, both changelogs, both READMEs, the logging interceptor's README line and the two "current stable" inferences drawn from them; in 3b, the interceptors page's timeout sentence; in 3c, the Calls and Interceptors quotes, and in summary item 6 the Interceptors quote; in 3d, the README's warning, its `redactHeader` sentence, the three changelog entries, and the `HttpLoggingInterceptor.kt` source, which was read from that repository and is not in the Gradle cache; Not established item 6 (the ECH sentence); and carry items S4-2 4, 5 and 8, where they quote those pages. Where the 5.5.1 or 3.0.0 sources jar shows the same behaviour, the jar is cited beside it.
  - **Source**: the library's or AOSP's code, or a Javadoc/KDoc comment inside it, does or says it. The file and the tag or branch are given. This is the code's behaviour, not a documented promise.
  - **Inferred**: follows from documented or source statements. What it follows from is named.
  - **Test**: reading does not settle it. S4-2 runs it.
- **OkHttp** source was read at the tag `parent-5.5.1`. **Retrofit** source was first read on its `trunk` branch, whose `CHANGELOG.md` lists 3.0.0 as the latest release with only an "Unreleased" section above it; every Retrofit quotation in this note is now cited from `retrofit-3.0.0-sources.jar` (next bullets). **Tink** source was read on `main`. **AOSP** files were read on `main`.
- **The square.github.io pages did not load.** `https://square.github.io/okhttp/changelogs/changelog/`, `https://square.github.io/okhttp/changelog/`, the OkHttp 5.x API pages under `https://square.github.io/okhttp/5.x/` and `https://square.github.io/retrofit/` each answered 404. The GitHub pages `github.com/square/okhttp` and `github.com/square/retrofit` displayed as `lysine-dev/okhttp` and `lysine-dev/retrofit`, with no notice of a move, and their READMEs link to `lysine.dev/okhttp/` and `lysine.dev/retrofit/`. The READMEs still give the Maven coordinates `com.squareup.okhttp3:okhttp:5.5.1` and `com.squareup.retrofit2:retrofit:3.0.0`. So the changelogs, READMEs and source were read from the repositories (raw files), and two OkHttp guide pages from `lysine.dev/okhttp`. Why the pages moved is not established.
- The fetch tool limits a verbatim quotation to about 125 characters. Where a sentence is longer, a shorter exact part is quoted, or the source line is quoted as it stands. Where the tool returned only a summary, nothing from that summary is quoted.
- **The OkHttp source was also checked against the copy in this machine's Gradle cache.** Because the project's pages displayed under another name, the orchestrator compared this note's OkHttp source quotations with `okhttp-android-5.5.1-sources.jar`, the sources Gradle downloaded for `com.squareup.okhttp3:okhttp-android:5.5.1`. These matched: in `OkHttpClient.kt`, the four timeout defaults and `followRedirects` and `followSslRedirects`; in `RetryAndFollowUpInterceptor.kt`, the two redirect checks and the removal of `Authorization`; in `Request.kt`, that `toString()` masks sensitive headers and prints the tags. The logging interceptor was not checked this way; Retrofit was, by the audit (below).
- **What the audit of this note checked against the Gradle cache.** The audit found that every other OkHttp source quotation in this note matches `okhttp-android-5.5.1-sources.jar` too: `isRecoverable` and `requestSendStarted`; the 401, 408 and 503 handling and `MAX_FOLLOW_UPS`; `authenticator`, `retryOnConnectionFailure` and the connection specs; `canReuseConnectionFor`; `isSensitiveHeader`; `commonToString`; and the `RealRoutePlanner` strings. It found that every Retrofit quotation matches `retrofit-3.0.0-sources.jar`. `HttpLoggingInterceptor.kt` and the logging interceptor's README are not in the cache, so the `HttpLoggingInterceptor` levels and defaults in 3d were not checked this way.
- **Files read from the cache in the correction round** (8 December 2026), from the Gradle cache's sources jars as the orchestrator extracted them, and cited by jar, file and line: from `okhttp-android-5.5.1-sources.jar`, `okhttp3/internal/Tags.kt`, `okhttp3/internal/connection/RealCall.kt`, `okhttp3/Request.kt`, `okhttp3/Interceptor.kt` and `okhttp3/internal/http/RealInterceptorChain.kt`; from `retrofit-3.0.0-sources.jar`, `retrofit2/HttpServiceMethod.java`, `retrofit2/HttpException.java`, `retrofit2/Invocation.java`, `retrofit2/RequestFactory.java`, `retrofit2/Response.java` and `retrofit2/KotlinExtensions.kt`; from `material3-android-1.4.0-sources.jar`, `androidx/compose/material3/SecureTextField.kt`.
- **What the Gradle cache's POMs say about the libraries' homes.** Read with this agent's file tools on 8 December 2026, in the cache's `modules-2/files-2.1` folders under the user's `.gradle` directory, and read the same way by the audit (the orchestrator confirmed the OkHttp part). `okhttp-5.5.1.pom` and `okhttp-android-5.5.1.pom` each give `<url>https://lysine.dev/okhttp/</url>`, an SCM `<url>https://github.com/lysine-dev/okhttp</url>`, and a developer `<name>Square, Inc.</name>`. So the OkHttp artifacts the project compiles against name those addresses as their home. `converter-kotlinx-serialization-3.0.0.pom`, Retrofit's converter of the same release (3.0.0 is dated 2025-05-15 in Retrofit's changelog), gives `<url>https://github.com/square/retrofit</url>` and an SCM `<url>https://github.com/square/retrofit/</url>`. A search of the cache's `com.squareup.retrofit2` folder for `*.pom` found no `retrofit-3.0.0.pom`. Why the projects' pages moved is not established.
- Partial reads: the `Manifest.permission` reference was read to character 100,000 of 196,770 (the INTERNET, ACCESS_NETWORK_STATE and ACCESS_LOCAL_NETWORK entries were in that part); the `WindowManager.LayoutParams` reference to 100,000 of 115,090 (the FLAG_SECURE entry was in that part); the Android 15 features page was searched for keywords only; the `adb` page was searched for `run-as`, `debuggable`, `adb backup` and `data/data`. Tink's key-management overview page was read and says nothing about Android.
- Web searches were used to find pages. No community post or third-party article is relied on for any statement here.
- The link the AndroidX Security release notes give as the library's "User Guide", `https://developer.android.com/topic/security/data`, returned the same text as the Security tips page; this note cites the Security tips URL.

## The findings most likely to change S4-2 and S4-3

1. **The client's default read timeout is 10 seconds, and a sync at the account limits took longer than that to its first byte.** Source: `/** Default read timeout (in milliseconds). The default is 10 seconds. */` (`OkHttpClient.kt`, `parent-5.5.1`), applied "to both the TCP socket and for individual read IO operations". C-12 measured 10.9 to 12.7 s to the first byte (its line 536, and line 387 for its configurations C and E). On battery its two figures differ: its summary (line 536) gives "26.9 to 28.9 s", and its table of the six runs (line 429) gives first bytes of 26.9 to 28.1 s and last bytes of 29.6 to 30.8 s. Inferred from the timeout and either figure: with today's `OkHttpClient.Builder().build()` (`NetworkModule.kt`), such a sync fails with a read timeout. Source: OkHttp does not silently retry a read timeout once the request has been sent (`isRecoverable`, finding 3e). Retrofit sets no timeout of its own (Inferred: none appears in the files read). Test (S4-3).
2. **`security-crypto` is deprecated and will get no further release.** Documented: "There won't be any subsequent releases of this library." Its reference pages point to plain `SharedPreferences` and to `KeyGenerator` with `AndroidKeyStore`. DataStore 1.3.0 (21 October 2026) now ships an encryption artifact, `datastore-tink`. Six options are set out with their costs in finding 1c; none is chosen.
3. **Today the database, and anything S4-2 adds outside the cache and no-backup directories, goes into both cloud backup and device transfer (Inferred, 2f).** Documented: a mode with no rules "is fully enabled for all content except for `no-backup` and `cache` directories". The repository's `<cloud-backup>` holds only a comment and its `<device-transfer>` is commented out (finding 2f). A restored encrypted file arrives without its Keystore key: Documented, in the deprecated library's own warning, "When restoring the file it is likely the key used to encrypt it will no longer be present." And `android:allowBackup="false"` does not stop device transfer "On devices from some device manufacturers" (Documented). A file in `getNoBackupFilesDir()` is "always excluded even if you try to include them" (Documented), a route that does not depend on the rule files.
4. **A debuggable build opens the app's private files to `run-as`, and the backlog keeps the local root out of release builds.** Source: of `run-as`'s refusals, the one that depends on how the app was built is "package not debuggable" (the others concern an unknown package, a package that is not an application, and the data directory's path, owner and mode); it accepts the `shell` user, and C-22 E5 records from adbd's source that adbd runs a user build's shell as that user (finding 4). Documented: debuggable also opts the app's data into `adb backup` and lets targetSdk-gated behaviour changes be toggled on a public build. Inferred: because the backlog says "Release builds trust no local certificate authority" and C-21 item 4 puts the local root in the debug source set, a phone build that is not debuggable and still reaches the local instance is neither of today's build types as they are configured. Finding 4 sets out four routes, the first three from the build-variants page, each with costs: a third build type with `isDebuggable = false` and its own source set; `isDebuggable = false` set on the debug build type itself; a product flavor with its own source set; or running the debug build as it is. None is chosen; Benjamin's to rule (C-21, S4-2 item 6).
5. **Logging can leak the token, and by inference the password, by routes other than the `Authorization` header.** Source: OkHttp's `Headers.toString()` and `Request.toString()` mask `Authorization`, `Cookie`, `Proxy-Authorization` and `Set-Cookie`. But `Request.toString()` also prints the request's tags (`Request.kt`, lines 190 to 192, `okhttp-android-5.5.1-sources.jar`); the tag container prints each tag as `"${it.key}=${it.value}"` (`Tags.kt`, line 112, same jar); and Retrofit tags every request with an `Invocation` built from the method's arguments (`RequestFactory.java`, lines 128 to 136, `retrofit-3.0.0-sources.jar`), whose `toString()` prints them (`Invocation.java`, line 108). For the sign-in call the arguments include its body object. Inferred: if that body is a Kotlin data class, its generated `toString()` prints the password. Source, not checked against the cache: `HttpLoggingInterceptor` redacts no header unless told to, and at `BODY` prints bodies, which for the sign-in reply is the token (finding 3d).
6. **Redirects are followed by default, https to http included; OkHttp drops `Authorization` only when host, port or scheme changes, and only for a header added before its redirect step.** Source: `internal var followRedirects = true`, `internal var followSslRedirects = true`, and the redirect code removes `Authorization` when `!userResponse.request.url.canReuseConnectionFor(url)`. Source: the call's chain adds `client.interceptors` before `RetryAndFollowUpInterceptor()` and `client.networkInterceptors` after `ConnectInterceptor` (`RealCall.kt`, lines 213 to 219, `okhttp-android-5.5.1-sources.jar`). Documented (L): application interceptors "Don't need to worry about intermediate responses like redirects and retries"; network interceptors are "Able to operate on intermediate responses like redirects and retries." Inferred: a token added by a network interceptor would ride on every hop. And on Android 17 an implicit localhost configuration "Allows cleartext traffic." unless a localhost configuration is defined (finding 6c; C-20 already quotes it). New here: by those two facts, on Android 17 the platform would let OkHttp follow a redirect from the configured https origin to `http://localhost`, against C-21's "the app never falls back to `http://localhost`" (Inferred).
7. **The password typed into a field backed by `rememberTextFieldState()` is saved with the screen's state.** Documented: it "provides built-in save and restore functionality". Inferred: the password goes into saved instance state unless the field's state is held another way (finding 5).

## Findings

### 1. Encrypted storage for the token

#### 1a. `androidx.security:security-crypto` today

**Documented** (AndroidX Security release notes, a page that shows "This library was last updated on: December 02, 2026")

- The artifact table's row reads `security-crypto` | `1.1.0` | `-` | `-` | `-`, under the headings "Stable Release", "Release Candidate", "Beta Release" and "Alpha Release".
- Version 1.1.0, "July 30, 2025": "`androidx.security:security-crypto:1.1.0` and `androidx.security:security-crypto-ktx:1.1.0` are released." The entry has no notes beyond its commit list.
- Version 1.1.0-beta01 (June 4, 2025), and 1.1.0-alpha07 (April 9, 2025) before it, under "API Changes": "Deprecated all APIs in favour of existing platform APIs and direct use of Android Keystore."
- 1.1.0-alpha06 (April 19, 2023): "Updated Tink dependency to 1.8.0". No later entry names a Tink version.
- 1.1.0-alpha04 (November 9, 2022): "Synchronized security-crypto-ktx library's minimum SDK version with security-crypto by lowering it to v21". The same entry: "Changes all preference getters on `EncryptedSharedPreferences` (ex `#getString`, `#getInt`) to throw `SecurityException` in rare circumstances where the type of a value can not be matched with one of the defined enum variants."

**Documented** (the Cryptography page, section "Jetpack security-crypto library")

- "All APIs in the `security-crypto` Jetpack library were deprecated in the stable release of version `1.1.0`."
- "There won't be any subsequent releases of this library."
- The same page still carries an older note under "Choose a recommended algorithm": "When reading and writing local files, your app can use the Security library to perform these actions in a more secure manner." The page contradicts itself; it does not show which text is newer. The release notes date the deprecation to 2025.

**Documented** (the reference pages)

- `EncryptedSharedPreferences`: "Added in 1.0.0 Deprecated in 1.1.0". Its deprecation notice reads "Use SharedPreferences instead."
- Its class text: "The preference file should not be backed up with Auto Backup. When restoring the file it is likely the key used to encrypt it will no longer be present."
- `create(...)` throws `GeneralSecurityException` "when a bad master key or keyset has been attempted".
- `MasterKey`: "Use `javax.crypto.KeyGenerator` with AndroidKeyStore instance instead." And: "On Android M (API 23) and above, this is class references a key that's stored in the Android Keystore." (sic). Its constant: `public static final String DEFAULT_MASTER_KEY_ALIAS = "_androidx_security_master_key_"`.

#### 1b. What Android's documentation now says about storing a small secret

No page read names one mechanism for storing an access token. These are the statements found:

**Documented**

- Security tips, "Minimize credential exposure": "If you must use traditional password authentication, don't store user IDs and passwords on the device. Instead, perform initial authentication using the username and password supplied by the user, and then use a short-lived, service-specific authorization token."
- Security tips, "Practice secure account management": "Alternatively, if only one application uses the credential, you might use a `KeyStore` for storage."
- Security tips, under "API key management", "Strong key storage": "For optimal key management security, use the Android Keystore, and encrypt stored keys using a robust tool such as Tink Java." (The section is about API keys.)
- Security tips, "Internal storage": "By default, files that you create on internal storage are accessible only to your app. Android implements this protection, and it's sufficient for most applications."
- Direct Boot: "Credential encrypted storage, which is the default storage location and only available after the user has unlocked the device."
- Auto Backup, a tip under `<include>`: "To back up user credentials and authentication tokens, don't store them in shared preferences or a file. Instead use Block Store APIs to store and manage credentials."
- Restore Credentials: "Exclude raw authentication tokens and hardware-bound `AndroidKeyStore` ciphertext in `data_extraction_rules.xml`".
- The deprecation notices in 1a: "direct use of Android Keystore"; "Use SharedPreferences instead."; "Use `javax.crypto.KeyGenerator` with AndroidKeyStore instance instead."

**Inferred**

- The documentation points two ways at once: to the platform (plain `SharedPreferences`, which lives in credential-encrypted storage, or the Keystore used directly) and to Tink with the Keystore. The DataStore team's `datastore-tink` (1c, option C) follows the second.

#### 1c. The options, each with its cost (none chosen)

**Option A. Plain `SharedPreferences`, or a DataStore file, in the app's internal storage, with no encryption added by the app.**

- Artifact: the platform's `SharedPreferences` (no dependency); or `androidx.datastore:datastore-preferences:1.3.0` (Documented: the DataStore release notes' table gives Latest Update "October 21, 2026" and Stable Release "1.3.0").
- Maintained: yes, both (Documented: the DataStore release above).
- Minimum API: not stated for DataStore on the pages read. `SharedPreferences` is part of the platform.
- Keystore: none.
- Failure modes. Documented: DataStore files "are included in Android Auto Backup and device-to-device (D2D) transfers" by default; a file restored this way is readable, so a restored token works (Inferred: there is no key to lose). Documented: credential-encrypted storage is "only available after the user has unlocked the device", and "By default, apps don't run during Direct Boot mode."
- Cost. It is what the `EncryptedSharedPreferences` deprecation notice names. Whether it meets the root `CLAUDE.md` wording "The device token is kept in encrypted storage" through the platform's credential-encrypted storage alone is Benjamin's to rule. Inferred: whoever can read the app's private files (a rooted phone, or `run-as` on a debuggable build, finding 4) reads the token as plain text.

**Option B. The Android Keystore used directly: an AES-GCM key from `KeyGenerator` with the `AndroidKeyStore` provider; the ciphertext and its IV kept by the app in `SharedPreferences`, a DataStore file or a plain file.**

- Artifact: the platform; no dependency.
- Maintained: part of the platform.
- Minimum API: API 23 for Keystore secret keys (Documented by `MasterKey`'s "On Android M (API 23) and above"; Source, Tink's `AndroidKeystore.java` on `main`: "Android Keystore is only supported on Android M (API level 23) or newer."). The project's `minSdk` is 29.
- Keystore: one secret key under an alias. Documented: "Key material never enters the application process." Documented: `setRandomizedEncryptionRequired` defaults to on ("By default, `IND-CPA` is required."), so "caller-provided IVs are rejected when encrypting, to ensure that only random IVs are used"; the IV "can then be queried via `Cipher.getIV()`". Documented: "apps should avoid using `AndroidKeyStore` on their main thread to ensure that the app's UI remains responsive."
- Failure modes: see 1d. In short, documented: a key that does not require user authentication is not invalidated by a lock-screen change; keys are deleted when the app is uninstalled; StrongBox is optional and can refuse a key.
- Cost. Inferred: the app writes and tests its own encryption, encoding and error handling, the most code of the options, with no new dependency. Source (the Javadoc of Tink's `AndroidKeysetManager.java` on `main`, not Android's documentation): "Keystore is unreliable on certain devices."

**Option C. DataStore 1.3.0 with `androidx.datastore:datastore-tink` 1.3.0 (`AeadSerializer`) and Tink.**

- Artifacts: `androidx.datastore:datastore-tink` 1.3.0 (Documented: "Added the new `androidx.datastore:datastore-tink` artifact, which provides encryption support using the Tink library."); Tink's Android artifact `com.google.crypto.tink:tink-android:1.24.0` (Documented: Tink's setup page gives "1.24.0 as the latest release"). Whether `datastore-tink` brings `tink-android` with it is not established.
- Maintained: yes (DataStore 1.3.0 on 21 October 2026; Tink's releases page marks v1.24.0, "16 Oct", as Latest, with no year shown).
- Minimum API: Documented: "Tink Android is fully supported starting from API level 24." DataStore's is not stated on the pages read.
- Keystore, two ways, both in Tink:
  - Tink's `AndroidKeystore` class. Documented (Tink v1.16.0 release notes): "Added new API `AndroidKeystore`, which is now the preferred way to interact with the Android Keystore." Source (`AndroidKeystore.java`, `main`): `generateNewAes256GcmKey(alias)` makes an AES-256-GCM key in the Keystore, and `getAead(alias)` returns an `Aead` backed by it.
  - `AndroidKeysetManager`, which the DataStore 1.3.0-alpha07 release note's example uses (`.withMasterKeyUri("android-keystore://master_key")`, with the keyset kept in `withSharedPref(applicationContext, "keyset", "keyset_prefs")`). Source, its own Javadoc: "We don't recommend using this class. Instead, directly use {@link AndroidKeystore}."
- Failure modes. Documented: `readFrom` throws `CorruptionException` "if the data cannot be decrypted or if the `wrappedSerializer` fails to read the data"; 1.3.0-alpha10: "GeneralSecurityException in AeadSerializer is now wrapped in CorruptionException for better CorruptionHandler integration." Documented, DataStore guide: "By default, DataStore doesn't automatically recover from corruption, and attempts to read from it will cause the system to throw a `CorruptionException`." and "When configured, the corruption handler replaces the corrupted file with a new one containing a predefined default value." Documented, `AeadSerializer`'s `associatedData`: "Users should use something unique like the filename as the associated data." Documented, DataStore guide: "Never create more than one instance of `DataStore` for a given file in the same process."
- With `AndroidKeysetManager` (Source, its Javadoc lines): "<b>Warning:</b> When Android Keystore is disabled, keys are stored in cleartext. This"; "Keystore is unreliable on certain devices. Tink runs a self-test to detect such problems and"; and for a keyset that cannot be read, "would be thrown. This is an irrecoverable error. You'd have to delete the keyset in Shared".
- Cost. Two or three new dependencies. Inferred: with `AndroidKeysetManager`, its keyset preferences file is a second file to keep out of backup, and on a phone where Tink's self-test disables the Keystore the keyset sits in that file as plain text, readable by the app and by whoever can read the app's private files (a rooted phone, or `run-as` on a debuggable build; finding 4).

**Option D. Tink alone (`tink-android` 1.24.0), its `AndroidKeystore` AEAD, the ciphertext kept by the app in `SharedPreferences` or a file.**

- As option C for the version, maintenance, minimum API and Keystore use, without DataStore.
- Source, `AndroidKeystore.java`: "Warning: This API is not thread-safe."; "Warning: Android Keystore can only handle a limited number of requests in parallel. If too" (the sentence continues past the quotable length); "AEADBadTagException}), then the ciphertext is not decryptable and retrying will not help."
- Documented, Tink v1.18.0 release notes, quoted by the fetch tool: `AndroidKeystore.getAead()` "created invalid ciphertexts on Android API version 28 and older when the input was larger than 128kB." Inferred: it does not bear on `minSdk` 29.
- Cost. Inferred: less code than option B (Tink handles the format and the IV), one dependency, and the storage of the ciphertext is the app's.

**Option E. Keep using `androidx.security:security-crypto` 1.1.0 (`EncryptedSharedPreferences` with `MasterKey`).**

- Artifact and version: 1.1.0, the last (1a).
- Maintained: no. Documented: "There won't be any subsequent releases of this library."
- Minimum API: 21 (Documented, 1a).
- Keystore: a `MasterKey` in the Keystore, default alias `"_androidx_security_master_key_"`.
- Failure modes: the restore warning and the exceptions quoted in 1a.
- Cost. Deprecated code with no further fixes. Inferred: deprecation warnings appear in the build. Whether the project's `lint` treats them as errors is not established.

**Option F. Google Play services Block Store.**

- Documented, quoted in 1b: Auto Backup names it "To back up user credentials and authentication tokens".
- Inferred: its documented purpose, carrying a token to a new device, is the opposite of C-02's S4-2 row, which "keeps the token out of Android backups and device transfer". Its artifact, version and API were not read.

#### 1d. Keystore behaviour that the options above share

**Documented**

- Hardware binding: "When this feature is enabled for a key, its key material is never exposed outside of secure hardware." and "This feature is enabled only if the device's secure hardware supports the particular combination of key algorithm, block modes, padding schemes, and digests the key is authorized to be used with."
- User authentication is off by default: `setUserAuthenticationRequired`: "By default, the key is authorized to be used regardless of whether the user has been authenticated."
- Invalidation applies to authentication-bound keys: `KeyPermanentlyInvalidatedException`: "This only occurs for keys which are authorized to be used only if the user has been authenticated." For such a key, "The key will become irreversibly invalidated once the secure lock screen is disabled (reconfigured to None, Swipe or other mode which does not authenticate the user) or when the secure lock screen is forcibly reset (e.g., by a Device Administrator)." Keystore page: "If a key only supports biometric credentials, the key is invalidated by default whenever new biometric enrollments are added."
- Unlocked-device keys: "Keys that use `setUnlockedDeviceRequired(true)` can be imported and generated even while the device is locked, as long as the device has been unlocked at least once since the last reboot." Its warning lists bugs in Android 12 to 14, among them "When the user's secure lock screen was removed, all of that user's unlocked-device-required keys were automatically deleted." and adds "These issues are fixed in Android 15, so apps can avoid them by using `setUnlockedDeviceRequired(true)` only on Android 15 and higher."
- StrongBox: "If the StrongBox KeyMint does not support the specified algorithm or key size, the framework will throw a `StrongBoxUnavailableException`." "If this occurs, generate or import the key without calling `setIsStrongBoxBacked(true)`." And: "For most apps, StrongBox is not necessary."
- Uninstall (source.android.com, Keystore, system permissions): "Required for deleting all keys in a specific namespace; used as a maintenance operation when apps are uninstalled."
- Locking (source.android.com, same table): the `lock` operation "evicts super-keys to ensure that authentication bound keys are unavailable." (part of a longer sentence).
- Direct Boot: "If the user enables the lock screen after unlocking the device, credential encrypted storage remains available." And: "Don't migrate private user information, such as passwords or authorization tokens, from credential encrypted storage to device encrypted storage."
- Android 17, all apps: "Beginning with Android 17, the system enforces a limit on the number of keys an app can own." "The limit is 50,000 keys for non-system apps targeting Android 17 (API level 37) or higher, and 200,000 keys for all other apps."

**Inferred**

- A key made without `setUserAuthenticationRequired(true)` or `setUnlockedDeviceRequired(true)` is not invalidated by a change of lock screen or biometrics, from the two documented defaults and the scope of `KeyPermanentlyInvalidatedException`.
- An authentication-bound key would stop background work from reading the token while the phone is locked (S4-3's periodic sync), from "authentication bound keys are unavailable" after a lock.
- Nothing on the call path needs the token (root `CLAUDE.md`: "No network calls on the incoming-call path"), so the token's unavailability before the first unlock does not touch the caller alert.

**Not documented on the pages read**: whether a Keystore operation on a key with no user-authentication or unlocked-device requirement fails before the first unlock after a restart. Test.

### 2. Backup and device transfer

#### 2a. The switches and their defaults

**Documented**

- `android:allowBackup` (application element): "The default value of this attribute is `"true"`." And: "If this attribute is set to `"false"`, no backup or restore of the application is ever performed, disabling all cloud backups and device-to-device (D2D) transfers, even by a full-system backup that otherwise causes all application data to save using `adb`." Its note: "On devices from some device manufacturers, you can't disable device-to-device migration of your app's files."
- Android 12 behaviour changes (apps targeting 31 or higher): "On devices from some device manufacturers, specifying `android:allowBackup="false"` does disable backups to Google Drive, but doesn't disable D2D transfers for the app."
- Which file applies. Auto Backup: "For devices running Android 12 or higher, apps targeting API level 31+ use the `data-extraction-rules` format." Android 12 page: "When you point to the new XML configuration, the `android:fullBackupContent` attribute that points to the old config is ignored on devices running Android 12 or higher." and "The older configuration is still required for devices running Android 11 or lower."
- No rules: "If there are no rules for a particular backup mode, such as if the `<device-transfer>` section is missing, that mode is fully enabled for all content except for `no-backup` and `cache` directories". The backup best-practices page: "If the `<device-transfer>`attribute is not set, all the application data will be transferred during a D2D migration."
- What is in a backup by default. "By default, Auto Backup includes files in most of the directories that are assigned to your app by the system:", listed as "Shared preferences files", "Files saved to your app's internal storage and accessed by `getFilesDir()` or `getDir(String, int)`", "Files in the directory returned by `getDatabasePath(String)`" and "Files on external storage in the directory returned by `getExternalFilesDir(String)`". And: "Auto Backup excludes files in directories returned by `getCacheDir()`, `getCodeCacheDir()`, and `getNoBackupFilesDir()`."
- Encryption of cloud backup: "The backup is end-to-end encrypted on devices running Android 9 or higher using the device's PIN, pattern, or password." And: "Your app can set the `disableIfNoEncryptionCapabilities` flag in the `<cloud-backup>` section to make sure the backup happens only if it can be encrypted, such as when the user has a lock screen."
- Size: "If the amount of data is over 25 MB, the system calls `onQuotaExceeded()` and doesn't back up data to the cloud." The testing page gives a different cloud figure: "transfer has a much larger data size limit of 2 GB, compared with 2 MB for cloud backup." The two pages disagree on the cloud limit.
- When restore happens: "Data is restored whenever the app is installed, whether from the Play Store, during device setup (when the system installs previously installed apps), or by running `adb` install." "The restore operation occurs after the APK is installed but before the app is available to be launched by the user."
- Restricted mode, relevant to a Hilt `Application` if backup stays on: "the system instantiates the base-class `Application` instead of any subclass declared in your app's manifest." And on Android 16 and higher, "For apps targeting Android 16 or higher, the system and backup transport decide dynamically."

**Source** (`FullBackup.java`, `frameworks/base`, `main`)

- The section names the platform parses: `String CLOUD_BACKUP = "cloud-backup";` and `String DEVICE_TRANSFER = "device-transfer";`. No `device-to-device` string is in the file.
- `disableIfNoEncryptionCapabilities` takes effect only when its value is the text "true": `if ("true".equals(encryptionAttribute)) {`.
- A section with no `<include>`: `"  ...nothing specified (This means the entiretey of app"` `+ " data minus excludes)"` (sic).

**Inferred: the default for this app (targets 37) on Benjamin's Android 16 phone, with no rules**

- Cloud backup and device transfer both carry everything outside the cache and no-backup directories: the database and any preferences or files S4-2 adds.

#### 2b. Excluding one file, preferences file or database

**Documented**

- Domains: `sharedpref` is "the directory where `SharedPreferences` are stored"; `database` is "directories returned by `getDatabasePath()`"; `file` is "directories returned by `getFilesDir()`"; `root` is "the directory on the file system where all private files belonging to this app are stored".
- `path`: "This attribute does not support wildcard or regular expression syntax." "If you specify a directory, then the rule applies to all files in the directory and recursive subdirectories."
- `<include>`: "If you specify an `<include>` element, the system no longer includes any files by default and backs up *only the files specified*." `<exclude>`: "`<exclude>` takes precedence."
- The Android 12 format: "Each section of the configuration (`<cloud-backup>`, `<device-transfer>`, `<cross-platform-transfer>`) contains rules that apply only to that type of transfer."
- DataStore guide: DataStore files "are stored in the app's `files/datastore/` directory".
- `getNoBackupFilesDir()`: "Files in directories returned by `getCacheDir()`, `getCodeCacheDir()`, or `getNoBackupFilesDir()` are always excluded even if you try to include them."

**Inferred**

- One preferences file: `<exclude domain="sharedpref" path="NAME.xml"/>`, in both `<cloud-backup>` and `<device-transfer>` of the Android 12 file and once in the Android 11 file. The Auto Backup page's own sample excludes `device.xml` this way.
- The database: the Room file is `callready.db` (`CallReadyDatabase.FILE_NAME`), and C-12's S4-1 addition records write-ahead logging on most phones. Because paths take no wildcard, excluding the database alone means one rule each for `callready.db`, `callready.db-wal` and `callready.db-shm` (and `callready.db-journal` where the journal mode is TRUNCATE), or one rule for the whole `database` domain with `path="."`. The `-wal` and `-shm` names are SQLite's; this note did not read SQLite's or Room's documentation for them.
- A token file placed under `getNoBackupFilesDir()` is excluded whatever the rule files say.
- The DataStore guide's own example names a section `<device-to-device>`. By `FullBackup.java` the platform parses `<device-transfer>`, so that example's section would not be read as device-transfer rules. What the parser does with the unknown element was not read.

#### 2c. Are Keystore keys ever backed up?

- No page read says in words whether Keystore keys are included in a cloud backup or a device transfer.
- **Documented**, the nearest statements: hardware-bound key material "is never exposed outside of secure hardware"; "Key material never enters the application process."; the `EncryptedSharedPreferences` warning (2d); Restore Credentials' advice to exclude "hardware-bound `AndroidKeyStore` ciphertext".
- **Inferred**: no. Auto Backup copies files in the app's own directories (the list in 2a), and Keystore keys are not among them; and the three statements above all assume the key does not travel.

#### 2d. A restored encrypted file whose key was not restored

- **Documented**: "When restoring the file it is likely the key used to encrypt it will no longer be present." (`EncryptedSharedPreferences`).
- **Documented**: for option C, decryption failure is `CorruptionException`, thrown unless a corruption handler is set, which then "replaces the corrupted file with a new one containing a predefined default value" (1c).
- **Source**: for `AndroidKeysetManager`, a keyset that cannot be read throws, and is "an irrecoverable error" (1c). For Tink's `AndroidKeystore`, a missing key alias was not traced.
- **Inferred**: whatever the option, the app meets a token it cannot read. What it does then is a choice for the plan or for Benjamin. C-02 ruling 8 covers a token the server refuses (the cache stays, and the user is asked to sign in); handling an unreadable local token the same way is one choice, not that ruling.
- **Test**: the restore scripts in 2e.

#### 2e. How to test backup and transfer (Documented)

- "Test backup and restore" gives two bash scripts. `test_cloud_backup.sh` runs `adb shell bmgr enable true`, selects `com.android.localtransport/.LocalTransport`, runs `adb shell bmgr backupnow "$1"`, uninstalls the app and reinstalls it, then restores the GMS transport. `test_d2d.sh` sets `adb shell settings put secure backup_enable_d2d_test_mode 1`, selects `com.google.android.gms/.backup.migrate.service.D2dTransport`, backs up, uninstalls and reinstalls.
- D2D test prerequisite: "Your device must be running Android 12 (API level 31) or higher."
- Inferred: both scripts run over wireless debugging (they use `adb shell`, `adb pull` and `adb install-multiple`), and on this Windows machine they need to be run from a bash shell or rewritten. The uninstall deletes the app's Keystore keys (1d's uninstall statement), so a reinstall that restores the files reproduces "file present, key absent".

#### 2f. What the repository's files do today (read on 8 December 2026; not changed)

- `AndroidManifest.xml`, `<application>`: `android:allowBackup="true"`, `android:dataExtractionRules="@xml/data_extraction_rules"`, `android:fullBackupContent="@xml/backup_rules"`.
- `data_extraction_rules.xml`: a `<cloud-backup>` element whose only content is a comment beginning `TODO: Use <include> and <exclude> to control what is backed up.`; the `<device-transfer>` element is itself inside a comment, so there is no device-transfer section.
- `backup_rules.xml`: a `<full-backup-content>` element whose only content is a commented-out `<include domain="sharedpref" path="."/>` and `<exclude domain="sharedpref" path="device.xml"/>`.
- **Inferred, from 2a and the source lines**: on Android 12 and higher (Benjamin's phone), cloud backup holds everything outside the cache and no-backup directories (an empty section has no `<include>`, which the source reads as everything minus excludes), and device transfer holds everything (no section). On Android 10 and 11, which `minSdk` 29 admits, `backup_rules.xml` applies and has no rules, so everything is backed up. `callready.db` with its cache and outbox is in all three today. The S4-1 security review read the database as included "in cloud backup and device transfer" (C-12, "Addition, S4-1", "What the security review raised for later tickets"); it did not mention the Android 10 and 11 backup.
- `backup_rules.xml` also carries the template comment "Note: This file is ignored for devices older than API 31". The documentation says the opposite: this file is the one used on Android 11 and lower, and is ignored on Android 12 and higher once `dataExtractionRules` is set (2a). It is listed under "Repository text these findings contradict".

### 3. OkHttp 5.5.1 and Retrofit 3.0.0

#### 3a. Are the pinned versions current?

- **Documented (L)**, OkHttp `CHANGELOG.md`: its top entry is for 5.5.1, dated 22 October 2026; 5.5.0 is dated 2026-08-16 and 5.4.0 2026-06-08. The OkHttp README gives `implementation("com.squareup.okhttp3:okhttp:5.5.1")`. Inferred (L): 5.5.1 is the current stable release. The cache's `okhttp-5.5.1.pom` names the same version (How this was read).
- **Documented (L)**, Retrofit `CHANGELOG.md`: below "Unreleased", the newest entry is 3.0.0, dated 2025-05-15; its entry says "Upgrade to OkHttp 4.12 (from 3.14)." The README gives `com.squareup.retrofit2:retrofit:3.0.0`. Inferred (L): 3.0.0 is the current stable release. Stage 1's note settled that Retrofit 3.0.0 runs with OkHttp 5.5.1 (`docs/decisions/2026-11-29-stage1-library-versions.md`, "Unresolved 9: settled").
- Documented (L): the logging interceptor's README gives `implementation("com.squareup.okhttp3:logging-interceptor:5.5.1")`. It is not in `libs.versions.toml` today.

#### 3b. Timeouts

**Source** (`OkHttpClient.kt`, `parent-5.5.1`)

- `internal var connectTimeout = 10_000`, `internal var readTimeout = 10_000`, `internal var writeTimeout = 10_000`, `internal var callTimeout = 0`.
- Connect: "The connect timeout is applied when connecting a TCP socket to the target host. The default" "value is 10 seconds."
- Read: "The read timeout is applied to both the TCP socket and for individual read IO operations" "including on [Source] of the [Response]. The default value is 10 seconds."
- Call: "The call timeout spans the entire call: resolving DNS, connecting, writing the request body," and "The default value is 0 which imposes no timeout."

**Documented (L)** (OkHttp's interceptors page): application interceptors "Can adjust Call timeouts using withConnectTimeout, withReadTimeout, withWriteTimeout."

**Source** (`okhttp-android-5.5.1-sources.jar`): `Interceptor.kt` declares `withReadTimeout` on the chain, "Returns a new chain with the specified read timeout." (lines 120 to 122), and `RealInterceptorChain.kt` refuses it in a network interceptor: `check(exchange == null) { "Timeouts can't be adjusted in a network interceptor" }` (line 189).

**Inferred**

- The read timeout bounds each wait for bytes, including the wait for the reply's first byte, so a sync whose first byte comes after 10 s fails under the default (C-12's measurements, finding 1 of the summary). A per-route value set in an application interceptor is possible by the interceptors page (L) and by the source above.
- Today's client is `OkHttpClient.Builder().build()` (`NetworkModule.kt`), so it has these defaults.

#### 3c. Redirects, and the `Authorization` header on a redirect

**Source** (`OkHttpClient.kt`, `parent-5.5.1`)

- `internal var followRedirects = true`: "Configure this client to follow redirects. If unset, redirects will be followed."
- `internal var followSslRedirects = true`: "Configure this client to allow protocol redirects from HTTPS to HTTP and from HTTP to HTTPS." "Redirects are still first restricted by [followRedirects].  Defaults to true."

**Source** (`RetryAndFollowUpInterceptor.kt`, `parent-5.5.1`)

- `if (!chain.followRedirects) return null` and `if (!sameScheme && !chain.followSslRedirects) return null`, where `val sameScheme = url.scheme == userResponse.request.url.scheme`.
- The header: `// When redirecting across hosts, drop all authentication headers. This` / `// is potentially annoying to the application layer since they have no` / `// way to retain them.`, then `if (!userResponse.request.url.canReuseConnectionFor(url)) {` and `requestBuilder.removeHeader("Authorization")`.
- `canReuseConnectionFor` (`-UtilJvm.kt`): `host == other.host &&` `port == other.port &&` `scheme == other.scheme`.
- `private const val MAX_FOLLOW_UPS = 20`.

**Documented (L)**

- OkHttp, "Calls": "OkHttp will follow the redirect to retrieve a final response."
- OkHttp, "Interceptors": application interceptors "Don't need to worry about intermediate responses like redirects and retries."; network interceptors are "Able to operate on intermediate responses like redirects and retries."

**Source** (`okhttp3/internal/connection/RealCall.kt`, `okhttp-android-5.5.1-sources.jar`): the call builds its chain as `interceptors += client.interceptors` (line 213), then `interceptors += RetryAndFollowUpInterceptor()` (line 214), and, after `interceptors += ConnectInterceptor` (line 217), `interceptors += client.networkInterceptors` (line 219).

**Source** (cleartext): `RealRoutePlanner.kt` throws `"CLEARTEXT communication to $host not permitted by network security policy",` when `!Platform.get().isCleartextTrafficPermitted(host)`, and `"CLEARTEXT communication not enabled for client"` when the client's connection specs lack `CLEARTEXT`. The default specs are `ConnectionSpec.MODERN_TLS,` and `ConnectionSpec.CLEARTEXT,` (`OkHttpClient.kt`).

**Inferred**

- Turning redirects off: `followRedirects(false)` hands every 3xx to the caller; `followSslRedirects(false)` stops only a change between https and http.
- With redirects on, `Authorization` set by an application interceptor (which runs before the redirect step, by `RealCall.kt` above) is removed on a hop that changes host, port or scheme, and kept on a hop to the same origin. A network interceptor runs after the redirect step, on every hop (`RealCall.kt`; and the Interceptors page (L)), so a token it adds is sent to every hop, redirected ones included.
- An https-to-http redirect is refused by OkHttp when the platform's network security policy forbids cleartext to that host. For `targetSdk` 37 the base configuration forbids it (finding 6c), except on Android 17 for localhost when no localhost configuration is defined.
- C-21's S4-2 item 5 says "no redirect is followed for a request that carries it". OkHttp's stripping alone does not meet those words: the redirect is still followed. `followRedirects(false)`, on the whole client or on a client derived for token requests, does.

#### 3d. What is logged, and how headers are redacted

**Documented (L)** (logging interceptor README, 5.5.1; not in the Gradle cache)

- "**Warning**: The logs generated by this interceptor when using the `HEADERS` or `BODY` levels have" "the potential to leak sensitive information such as "Authorization" or "Cookie" headers and the" "contents of request and response bodies. This data should only be logged in a controlled way or in" "a non-production environment."
- "You can redact headers that may contain sensitive information by calling `redactHeader()`.", with `logging.redactHeader("Authorization");` and `logging.redactHeader("Cookie");`.

**Documented (L)** (OkHttp `CHANGELOG.md`): 5.0.0-alpha.15: "`LoggingEventListener` and `HttpLoggingInterceptor` write to logcat by default." 5.0.0-alpha.3: "Change `Headers.toString()` to redact authorization and cookie headers." 5.0.0-alpha.13: "HttpLoggingInterceptor.redactQueryParams() configures the query parameters to redact in logs."

**Source (L)** (`HttpLoggingInterceptor.kt`, `parent-5.5.1`; read from the repository, not in the Gradle cache, not checked against a jar)

- Levels: `NONE` "No logs."; `BASIC` "Logs request and response lines."; `HEADERS` "Logs request and response lines and their respective headers."; `BODY` "Logs request and response lines and their respective headers and bodies (if present)."
- Defaults: `var level = Level.NONE`; `@Volatile private var headersToRedact = emptySet<String>()`. A redacted value prints as `"██"`: `val value = if (headers.name(i) in headersToRedact) "██" else headers.value(i)`.

**Source** (OkHttp core, `parent-5.5.1`)

- `isSensitiveHeader` (`-UtilCommon.kt`) is true for `"Authorization"`, `"Cookie"`, `"Proxy-Authorization"` and `"Set-Cookie"`, ignoring case. `Headers.commonToString()` (`-HeadersCommon.kt`) and `Request.toString()` (`Request.kt`) print `"██"` for those.
- `Request.toString()` also prints the request's tags: `append(", tags=")` then `append(tags)` (`Request.kt`, lines 190 to 192, `okhttp-android-5.5.1-sources.jar`), when they are not empty (`if (tags != EmptyTags) {`, line 190).
- The tag container prints every tag: `LinkedTags.toString()` "Returns a [toString] consistent with [Map], with elements in insertion order." and ends `.joinToString(prefix = "{", postfix = "}") { "${it.key}=${it.value}" }` (`okhttp3/internal/Tags.kt`, lines 107 to 112, same jar).

**Source** (Retrofit, `retrofit-3.0.0-sources.jar`)

- `Invocation.java`, line 29: "Retrofit automatically adds an invocation to each OkHttp request as a tag."
- `Invocation.java`, line 108: `return String.format("%s.%s() %s", service.getName(), method.getName(), arguments);`
- `RequestFactory.java`, lines 128 to 136: the arguments are the method's own (`argumentList.add(args[p]);`, without the coroutine continuation, lines 123 to 126), and the request is built with `.tag(Invocation.class, new Invocation(service, instance, method, argumentList))`.

**Inferred**

- `BODY` would log the sign-in request (email and password) and its `201` reply (the token). `HEADERS` without `redactHeader("Authorization")` would log the token on every token route.
- By the three source facts above (Source, not inferred): logging an OkHttp `Request` that Retrofit built prints the `Invocation` tag, whose text includes the service method's arguments; for the sign-in method those include the request body object. Inferred: if that object is a Kotlin data class, its generated `toString()` prints its fields, the password among them. How S4-2 declares the body decides it.
- Source: an `HttpException` keeps the status code and message as fields (`this.code = response.code();`, `this.message = response.message();`) and the whole response (`this.response = response;`), at lines 34 to 36 of `HttpException.java`. Its exception message is built by `return "HTTP " + response.code() + " " + response.message();` (`HttpException.java`, line 25, `retrofit-3.0.0-sources.jar`), so the message itself holds no header or body (Source). C-12's S4-1 table asks that exceptions be logged by class name only in any case.
- The root `CLAUDE.md` and C-02 forbid logging the token, the `Authorization` header, the sign-in request and its reply. Today no logging interceptor is a dependency.

#### 3e. Retries, 401, and how a 429's `Retry-After` reaches the caller

**Source** (`RetryAndFollowUpInterceptor.kt`, `parent-5.5.1`)

- 429 does not occur in the file. By the fetch tool's list, the codes it handles are 300, 301, 302, 303, 307, 308, 401, 407, 408, 421 and 503; the lines quoted in this note show 401, 408, 503 and the redirect step.
- 503: a second 503 gives up; otherwise `if (retryAfter(userResponse, Integer.MAX_VALUE) == 0) {` retries at once, and any other `Retry-After` hands the 503 to the caller.
- 401: `HTTP_UNAUTHORIZED -> {` calls `chain.authenticator.authenticate(route, userResponse)`. The default is `internal var authenticator: Authenticator = Authenticator.NONE` (`OkHttpClient.kt`): "If unset, the [no authentication will be attempted][Authenticator.NONE]."
- Connection failures: `internal var retryOnConnectionFailure = true`. `isRecoverable` returns `e is SocketTimeoutException && !requestSendStarted` for an interrupted or timed-out read, where `val requestSendStarted = e !is ConnectionShutdownException`. Other `IOException`s are recoverable unless they are protocol, certificate or pinning failures.

**Source** (Retrofit, `retrofit-3.0.0-sources.jar`)

- `KotlinExtensions.kt`, `await()`: for a response that is not successful, `continuation.resumeWithException(HttpException(response))` (line 53). `awaitResponse()` (from line 92) resumes with the `Response<T>` whatever its status: `continuation.resume(response)` (line 99).
- `HttpServiceMethod.java`: for a `suspend` method whose result type is `Response<T>`, `continuationWantsResponse = true;` (line 54), and the method becomes `new SuspendForResponse<>(` (line 105), whose `adapt` returns `KotlinExtensions.awaitResponse(call, continuation);` (line 205). Otherwise it becomes `SuspendForBody`, which returns `KotlinExtensions.await(call, continuation);` (line 252).
- `HttpException.java`: "/** Exception for an unexpected, non-2xx HTTP response. */" (line 21); `response()`: "/** The full HTTP response. This may be null if the exception was serialized. */" (line 49).
- `Response.java`: `headers()` "/** HTTP headers. */" (line 140); `errorBody()` "/** The raw response body of an {@linkplain #isSuccessful() unsuccessful} response. */" (line 155).

**Documented** (`backend/docs/api-contract.md`)

- Rate limits: "A request over its rate is answered with DRF's 429, `{"detail": "Request was throttled. Expected available in N seconds."}`, and a `Retry-After` header in seconds."
- Sync's two slot refusals: "Both carry `Retry-After: 60` (`SYNC_REFUSED_RETRY_SECONDS`) and the body `{"detail", "code"}`; the rate's `429` has DRF's body, `detail` alone, so a client tells the three apart by `code`."
- The device sign-in lists `403 {"detail", "code": "account_locked", "retry_after"}` among its failures, "exactly as login's".
- Both `401`s on token routes "carry `WWW-Authenticate: Bearer`".

**Inferred**

- A 429 reaches Retrofit as an ordinary response. With a `suspend` method returning the body type, it arrives as `HttpException`, and the header is read from `e.response()?.headers()["Retry-After"]` and the `code` from `errorBody()`. With a `suspend` method returning `Response<T>`, it arrives as that `Response`, with no exception, by `HttpServiceMethod.java` above.
- A 401 with `WWW-Authenticate: Bearer` reaches the caller untouched while no `Authenticator` is set, which fits C-02's "deletes the token and shows the sign-in screen without retrying". An `Authenticator` that re-signs in would be a retry.
- A read timeout on sync is not retried by OkHttp. A connection reset can be retried on a new route; for the device sign-in `POST`, such a retry would be a second attempt against the `auth` rate. Whether that happens on loopback through `adb reverse` was not tested.

### 4. A debuggable build holding real data (C-21, S4-2 item 6)

Documented facts only. The decision is Benjamin's.

**Documented**

- `android:debuggable`: "Whether the application can be debugged, even when running on a device in user mode." "The default value is `"false"`."
- Build types: "Although the debug build type doesn't appear in the build configuration file, Android Studio configures it with `debuggable true`. This lets you debug the app on secure Android devices and configures app signing with a generic debug keystore." "The `initWith` property lets you copy configurations from other build types", as in the sample's `initWith(getByName("debug"))`; the same sample sets `isDebuggable = true` inside `getByName("debug")`. Product flavors: "For example, a "demo" product flavor might specify certain features and device requirements, such as custom source code, resources, and minimum API levels".
- Private files: Device Explorer: "For example, in the `data/data/` directory, entries corresponding to apps on the device that are not debuggable can't be expanded in the Device Explorer."
- `adb backup` (Android 12, apps targeting 31 or higher): "For apps that target Android 12 (API level 31) or higher, when a user runs the `adb backup` command, app data is excluded from any other system data that is exported from the device." "If your testing or development workflows rely on app data using `adb backup`, you can now opt in to exporting your app's data by setting `android:debuggable` to `true` in your app's manifest file." "To help protect your app's data, remember to set `android:debuggable` to `false` before releasing your app."
- Behaviour changes: "Note: You must use a debuggable build variant of your app to toggle changes on and off." On a public user build, a debuggable app's changes gated by `targetSdkVersion` "Can toggle"; a non-debuggable app's "Can't toggle". The page gives the reason for the limits: "Because toggling changes on or off can cause your app to crash or disable important security changes, there are some restrictions on when you can toggle changes."
- Network security configuration: debug-only CAs "are trusted *only* when android:debuggable is `true`", and "as a security precaution, app stores do not accept apps that are marked debuggable." C-22 E3 records how `<debug-overrides>` applies to every domain.
- Debugging: "Run a debuggable build variant." is the documented condition for attaching Android Studio's debugger.
- The `adb` page does not mention `run-as` (searched).

**Source** (`run-as.cpp`, `system/core`, `main`)

- Usage: `//   run-as <package-name> <command> <args>`.
- Who may run it: `if (getuid() != AID_SHELL && getuid() != AID_ROOT) {` / `error(1, 0, "only 'shell' or 'root' users can run this program");`.
- The refusal that depends on how the app was built: `if (!info.debuggable) {` / `error(1, 0, "package not debuggable: %s", pkgname);`. Its other refusals are for an unknown package (`"unknown package: %s"`), a package that is not an application (`"package not an application: %s"`), and a data directory with the wrong path, owner or mode (for example `"%s readable or writable by others: %o"`).
- It then changes into the app's data directory (`"couldn't chdir to package's data directory '%s'"`) and executes the command.

**Inferred**

- On a debuggable build, anyone with a working adb shell to the phone (a paired, authorised computer: C-22 E5) can run commands as the app inside its data directory, and so read the database, the preferences and any token file, encrypted or not. With option B, C or D, they read ciphertext; whether the same shell can also decrypt it by running code as the app was not researched. This is C-21's reviewer's reading, now with the source line that supports it.
- On a non-debuggable build, `run-as` refuses, Device Explorer cannot open the app's directory, `adb backup` excludes its data, and `<debug-overrides>` is ignored.
- The backlog's S4-2 line says "Release builds trust no local certificate authority", and C-21 item 4 puts the local root in "the debug source set only". So a phone build that is not debuggable and reaches the local instance is neither of today's two build types as they are configured. There are four routes, the first three from the build-variants page quoted above, and none is chosen:
  - a third build type, for example made with `initWith`, with `isDebuggable = false` and its own source set for the network security configuration;
  - `isDebuggable = false` set on the debug build type itself, which keeps the debug source set's configuration (C-21 item 4 places the root in a `<domain-config>`, not in `<debug-overrides>`, which a non-debuggable build ignores) and gives up debugging of that build;
  - a product flavor with its own source set, whose release variant would then carry the local root too, against the backlog's "Release builds trust no local certificate authority" unless that variant is excluded (Inferred);
  - running the debug build as it is, with the exposure in the first bullet.
  Each has the costs above. Benjamin's to rule.

### 5. The sign-in screen's password field

**Documented**

- Password field: "We recommend using `SecureTextField` for creating password text fields, as it hides character input by default and disables cut and copy actions." Reference: `SecureTextField` "is specifically designed for password entry fields." "Additionally, some context menu actions like cut, copy, and drag are disabled for added security." Its signature's default is `keyboardOptions: KeyboardOptions = SecureTextFieldKeyboardOptions`, and the parameter's text says the component "by default configures" the keyboard options "for a secure text field by disabling auto correct and setting" the keyboard type, with a link to `KeyboardType#Password()`.
- Autofill: "To indicate that a `TextField` is Autofill-enabled, set the `ContentType` semantics with the types that the field can accept." `ContentType` is "Added in 1.8.0" of `androidx.compose.ui:ui`; `Password`: "Indicates that the associated component can be autofilled with a password."; `Username`: "Indicates that the associated component can be autofilled with a username."; and "You can add multiple content types to your `TextField` with the `+` operator."
- Saving: "Compose automatically tries to determine when a user navigates from a page and commits the inputted credentials." "If you want to remove credentials that the user has inputted, call `AutofillManager.cancel` to delete any pending data without saving it."
- Credential Manager: "When a user successfully signs up or updates their password within your app, save these credentials in their password manager." "Credential Manager's passwords implementation works on devices running Android 4.4 (API level 19) and higher." The page's dependency line is `androidx.credentials:credentials:1.7.0-alpha03`. For sign-in screens with the save-suppression hint: "For sign-in screens, combine `saveSuppressionHint` with `ContentType.Username` and `ContentType.Password` instead."
- Saved state: "`rememberTextFieldState()` creates the `TextFieldState` instance in your composable, makes sure the state object is remembered, and provides built-in save and restore functionality". `TextFieldState.Saver`: "Saves and restores a `TextFieldState` for `rememberSaveable`." And: "It is encouraged to instantiate and hold `TextFieldState` instances in your ViewModels."
- Screenshots: `FLAG_SECURE`: "Window flag: treat the content of the window as secure, preventing it from appearing in screenshots or from being viewed on non-secure displays." The fraud-prevention page adds: "For Android 11 (API 30) and lower `FLAG_SECURE` is able to help around 70% of the devices reliably." and "It is important to note that this approach isn't reliable in preventing overlay attacks."
- Android 17, apps targeting it: "For apps that target Android 17 (API level 37) or higher, calling `setContentCaptureEnabled(false)` no longer disables Content Capture." "If your app needs to continue disabling Content Capture or restrict screen contents from being captured by the system, you must transition to using the `FLAG_SECURE` window layout parameter." And for physical keyboards, the system "applies the new `show_passwords_physical` setting to all characters in the password field. By default, that setting hides all password characters."
- Android 15: "A callback is invoked whenever the app transitions between being visible or invisible within a screen recording."

**Source** (the Compose BOM's POM on Google Maven): BOM 2026.02.01 pins `androidx.compose.ui:ui` 1.10.4, `foundation` 1.10.4 and `material3` 1.4.0.

**Source** (`androidx/compose/material3/SecureTextField.kt`, `material3-android-1.4.0-sources.jar`, the pinned version)

- Its KDoc has the reference's sentences: "[SecureTextField] is specifically designed for" "password entry fields." and "Additionally, some context menu actions like" "cut, copy, and drag are disabled for added security." (lines 55 to 58).
- Its defaults: `labelPosition: TextFieldLabelPosition = TextFieldLabelPosition.Attached(),` (line 132), `textObfuscationMode: TextObfuscationMode = TextObfuscationMode.RevealLastTyped,` (line 142) and `keyboardOptions: KeyboardOptions = SecureTextFieldKeyboardOptions,` (line 144), where `SecureTextFieldKeyboardOptions =` `KeyboardOptions(autoCorrectEnabled = false, keyboardType = KeyboardType.Password)` (lines 390 to 391).

**Inferred**

- `ContentType` (1.8.0) is available with the pinned UI 1.10.4. The pinned material3 1.4.0 defaults to `RevealLastTyped`, as the user-input page says; the current reference's `TextObfuscationMode.System` and `TextFieldLabelPosition.Inside()` are a later version's defaults, so the two pages differ by version, not by contradiction.
- A password field built on `rememberTextFieldState()` has its text saved with the screen's state and restored after the process is recreated. State held in a `ViewModel`, or in `remember { TextFieldState() }`, is not saved that way. Clearing the field after the sign-in returns keeps the password out of memory for longer than the request.
- Autofill and Credential Manager save the password in the user's chosen password manager, not in CallReady's storage. Whether that sits inside C-02 ruling 1 ("The password is never stored on the phone") is Benjamin's to rule.

### 6. Restoring the INTERNET permission

**Documented**

- `INTERNET`: "Allows applications to open network sockets." "Protection level: normal". Install-time permissions: "The system automatically grants your app the permissions when the user installs your app."
- Manifest merging: `tools:node="remove"`: "Remove this element from the merged manifest. Used when you discover an element in your merged manifest that you don't need that was provided by a lower-priority manifest file that's out of your control (such as an imported library)." A library's manifest is merged into the app's: "a library manifest is merged into the main manifest".

**Source** (`okhttp/src/androidMain/AndroidManifest.xml`, `parent-5.5.1`): `<uses-permission android:name="android.permission.INTERNET"/>`. The same file registers an `androidx.startup.InitializationProvider` entry with `okhttp3.internal.platform.PlatformInitializer`.

#### 6a. What the manifest does today

- `AndroidManifest.xml` has `<uses-permission android:name="android.permission.INTERNET" tools:node="remove" />`, under a comment that reads, in part, "CallReady makes no network call until the ticket that first calls the backend (S5-1), so the merged permission is stripped here." and "S5-1: replace this element with a plain INTERNET uses-permission."
- **Inferred**: the merged manifest has no INTERNET permission, so no socket opens; the Stage 1 note recorded that the failure shows only on a device.

#### 6b. What S4-2 changes

- **Inferred**, from the merge documentation and OkHttp's manifest, two edits each restore it: delete the `tools:node="remove"` element and let OkHttp's declaration merge in; or replace it with an explicit `<uses-permission android:name="android.permission.INTERNET" />`. The second keeps the permission declared in the app's own manifest whatever a library does later.
- No runtime request is needed (normal permission).

#### 6c. Android 16 and 17 behaviour for loopback and LAN addresses

- **Local network permission.** C-22 E4 has the rules and E5 the `adb reverse` reading; they are not repeated. Added here, **Documented** (Android 17 behaviour changes): "In Android 16, apps could opt in to local network permissions. Beginning with Android 17, enforcement is mandatory for apps that target Android 17 (API level 37) or higher." **Inferred**: on Benjamin's Android 16 phone no `ACCESS_LOCAL_NETWORK` request is needed for any address; on an Android 17 phone the loopback way through `adb reverse` is, by C-22, inferred not to need it, and the home Wi-Fi way (a LAN address) does, as C-20 already says (line 579).
- **Localhost and cleartext.** **Documented** (network security configuration): "From Android 17 (API level 37) and higher, if no configuration has been defined for localhost, an implicit configuration is included." It "Allows cleartext traffic.", "Doesn't enforce certificate transparency (CT).", "Doesn't enforce certificate pinning." and "Delegates to `<base-config>` for trust anchors." "A configuration is considered to be targeting localhost if the domain is:" "`localhost`", "`ip6-localhost` or" "a numerical IP address and `InetAddress.isLoopback()` is `true` (for example, `127.0.0.1` or `[::1]`)". The base configuration for apps targeting 28 and higher is `<base-config cleartextTrafficPermitted="false">` with system anchors.
- **Already recorded.** C-20 quotes the same page: "From Android 17 (API level 37) and higher, if no configuration has been defined for localhost, an implicit configuration is included", and that this configuration "Allows cleartext traffic" (`docs/decisions/2026-12-05-C-20-hosting-priced.md`, lines 507 to 508). It also records, at line 510, "The page does not say whether this follows the phone's Android version or the app's target." Its line 553 applies the configuration to the `adb reverse` way ("On a phone running Android 17,"), and its line 619, under "Not verified in this section", repeats the open item. C-22 E3 quotes the configuration's CT and trust-anchor lines.
- **New here, Inferred**: the consequence for C-21's S4-2 item 5. On Android 17, with no localhost configuration, the platform allows cleartext to `http://localhost`, and OkHttp follows an https-to-http redirect by default (3c), so a redirect from the configured https origin to `http://localhost` would be followed, which item 5's "the app never falls back to `http://localhost`" rules out. A `<domain-config>` for `localhost` (C-21 item 4 proposes one, for the exact hosts) is "a configuration ... defined for localhost", so the implicit one would not apply and cleartext would inherit `false` from the base configuration. Whether the implicit configuration follows the device's version or the app's target stays C-20's open item. Test on an API 37 image. On Android 16 the implicit configuration does not exist (C-20, line 510).
- **Documented** (Android 17, all apps): "Beginning with Android 17, cross-profile loopback traffic is no longer permitted by default. Loopback traffic within the same profile is not affected." Whether this touches a connection to adbd's listener was not researched.
- **Documented**: `android:usesCleartextTraffic` "is getting deprecated and will be ignored for apps targeting API levels 38 and above." C-20 already quotes this (line 506). The manifest does not set it.

## What S4-2 and S4-3 carry

Labels from the findings are carried. Items that need a ruling say so; the rulings are listed in the next section.

**S4-2**

1. INTERNET: restore it by one of the two edits in 6b (Inferred from Documented merge rules and Source). Update the manifest comment that names S5-1 (repository text, below).
2. No `ACCESS_LOCAL_NETWORK` for the phone through `adb reverse` on Android 16 (Inferred from the Documented opt-in, 6c). C-22 E5's check 4 stays for an Android 17 phone (Test).
3. Network security configuration: C-21 items 1 and 4 and C-22 E3 stand. Added: on Android 17 a localhost `<domain-config>` keeps cleartext off for localhost, where the implicit configuration would allow it (Documented, with the Inferred step in 6c). C-21 item 4 puts that `<domain-config>` in the debug source set only. A release build then defines no localhost configuration, so on an Android 17 phone it gets the implicit one, which allows cleartext to localhost (Documented, 6c; Inferred that it reaches the release build). Whether release builds also define a localhost configuration is for the plan. Test on an API 37 image that `http://localhost:8443/` is refused.
4. Timeouts: the defaults are 10 s connect, 10 s read, 10 s write and no call timeout (Source). C-12 measured the sync's first byte above 10 s (measured, C-12; that the default then times out is Inferred). The values, client-wide or per route through an application interceptor (Documented (L); Source, `Interceptor.kt` and `RealInterceptorChain.kt`, 3b), are the plan's, for Benjamin's approval (next section).
5. The token: C-02's S4-2 row and C-21 item 5 ask that it go only to the configured https origin. An application interceptor that adds it when the request's scheme is https and its host and port equal the configured base URL's is one way. Source: application interceptors run before `RetryAndFollowUpInterceptor()` and network interceptors after `ConnectInterceptor` (`RealCall.kt`, lines 213 to 219, 3c), so a token added by an application interceptor is subject to OkHttp's own stripping in 3c, and a token added by a network interceptor is added on every hop (Inferred from that order; Documented (L), the Interceptors page). Whether redirects are also switched off with `followRedirects(false)` for token requests, which C-21 item 5's words need (Inferred), is a ruling.
6. With no `Authenticator` set, which is the default, a 401 reaches the app (Source, `Authenticator.NONE`); on a 401 from a token route the app deletes the token and shows sign-in without retrying; a 403 is not a sign-out (C-02).
7. 429 and `Retry-After`: with a body return type, read from `HttpException.response()` headers and `code` from `errorBody()`; with a `Response<T>` return type, read from that response, with no exception (Source, `retrofit-3.0.0-sources.jar`, 3e). The device sign-in's 403 lockout carries `retry_after` in the body (API contract).
8. Logging: whether any HTTP logging exists, and at what level, is a ruling (next section, point 5). C-02's S4-2 row says the phone "never logs the Authorization header, the sign-in request or its reply". `redactHeader("Authorization")` keeps only the first of those three clauses. By the level definitions in 3d (Source (L), not checked against the cache), `BASIC` logs the sign-in's request line and response line, `HEADERS` adds their headers, and `BODY` adds their bodies, the password and the token among them. So logging at any level above `NONE` meets C-02 only if it leaves the device sign-in route, `/api/auth/device-token`, out (Inferred). Whether `BASIC`'s request and response lines count as "logging the sign-in request" is in point 5. At `HEADERS` and `BODY` the README's warning applies and nothing is redacted by default (Documented (L); Source (L)). Printing an OkHttp `Request` that Retrofit built prints its `Invocation` tag and so the method's arguments, the sign-in body object among them (Source, 3d); that the body's text includes the password depends on how S4-2 declares it (Inferred). C-12's S4-1 table already asks that exceptions be logged by class name only.
9. Token storage: the option Benjamin rules from 1c. What the app does with a token it cannot read or decrypt is a choice for the plan or for Benjamin (point 9 of the next section). Handling it as C-02 ruling 8 handles a token the server refuses (cache kept, sign-in shown) is one choice; the ruling itself covers only a refused token (Inferred from 2d).
10. Backup rules: whatever is excluded by a rule goes in both files, because `minSdk` 29 admits Android 10 and 11, where `backup_rules.xml` applies (Documented). A token kept under `getNoBackupFilesDir()` needs no rule (Documented). Rules in the Android 12 file go in `<cloud-backup>` and in `<device-transfer>` by that name, not `<device-to-device>` (Source, `FullBackup.java`). Excluding the database by name needs a rule for each SQLite companion file, or one rule for the `database` domain (Documented: no wildcards; Inferred: the file names). What is excluded is Benjamin's (next section).
11. Sign-out: self-revoke, then delete the token whatever the result (C-02); `ApplicationDao.deleteAllSynced` and `SyncStateDao.clear` in one write transaction (C-12, S4-1 table).
12. Sign-in screen: `SecureTextField` is the documented recommendation for the password, and `ContentType` semantics mark both fields for autofill (Documented). A field backed by `rememberTextFieldState()` puts the password into saved state (Inferred from "built-in save and restore functionality"); state held in the `ViewModel` or in `remember { TextFieldState() }` does not (Inferred). The plan says which, and when the field is cleared. `FLAG_SECURE` and password-manager saving are rulings.
13. The device name is a plain label, not a hardware identifier (C-02). Not researched here.
14. `CallReadyApi` declares `GET health`, which `backend/docs/api-contract.md` does not list (repository text, below). The plan decides what the client's first call is.
15. Tests (each over wireless debugging; no cable):
    - Test: restore with the documented scripts (2e), adapted for this machine: after a cloud-transport restore and after a D2D-mode restore, the app shows sign-in, and the cache behaves as ruled.
    - Test: `adb shell run-as au.com.callready ls` on the build the phone will run: refused if not debuggable (Source).
    - Test: with `mockwebserver3` (already a test dependency in `build.gradle.kts`), a 302 from the configured origin to `http://localhost:8443/`, to another port, and to another host: the token is absent, or the redirect is not followed, as ruled.
    - Test: on an API 37 emulator image, `http://localhost:8443/` refused with the localhost configuration in place.
    - Test: process death on the sign-in screen (for example "Don't keep activities"): the password is not restored.
    - Test: a sync at the account limits through `adb reverse` with the chosen read timeout.
    - Test: after a phone restart, before the first unlock, whether anything in the app tries to read the token and what it gets.

**S4-3**

1. The sync request's read timeout sits above C-12's measured first-byte times (Inferred from the Source timeout and C-12's measurements). C-12 gives two highest figures on battery: "26.9 to 28.9 s" in its summary (line 536), and first bytes of 26.9 to 28.1 s in its table of those runs (line 429), whose last bytes reached 30.8 s. The two disagree; this note does not settle which is right. Whether the timeout is set per route or for the client is the plan's.
2. A refused sync's `Retry-After: 60` reaches the caller as in S4-2 item 7; the phone waits it out and tries again later, never signing out (C-12, C-21 ruling 5).
3. OkHttp does not retry a sync after a read timeout (Source). A connection-level retry spends one more of the `sync` rate's 10 a minute (Inferred from the API contract's counting).
4. Parse the whole reply before the write transaction (C-12, S4-1, already recorded).

**C-21's S4-2 items, and where this note touches them**

- Item 1 (the local certificate from outside the repository) and item 7 (a new proxy volume makes a new root): untouched.
- Items 2 and 3 (the phone test; wireless debugging hygiene): untouched; C-22 has the run.
- Item 4 (the debug build's `<domain-config>`): 6c adds the Android 17 localhost cleartext line.
- Item 5 (exact https origin, no redirect, no fallback to `http://localhost`): 3c and 6c.
- Item 6 (a debuggable build with real data): finding 4.
- Item 8 (the home Wi-Fi way): 6c restates, from C-22 E4 and C-20 (line 579), that on an Android 17 phone the Wi-Fi way, a LAN address, needs `ACCESS_LOCAL_NETWORK`.
- Items 9 to 12 (S3-5's item 22, the outside-network test, firewall rules, scheduled tasks): untouched.

## Benjamin's rulings (8 December 2026)

Benjamin ruled by dialog on 8 December 2026, after this note passed its audit. The orchestrator put the nine points of the next section to him as ten questions, because point 2 covers the token and the database separately. Each question gave the options with their costs and a recommendation, and he chose the recommended option each time.

The findings above and the points below are kept as they were written before he ruled. Where they say that nothing is chosen, read them with this section.

1. **The app encrypts the token with a key held in the Android Keystore, used directly** (point 1; option B in finding 1c). No new dependency is added. The root `CLAUDE.md`'s "kept in encrypted storage" stands as written.
2. **The token is kept out of backup in two ways** (point 2): its file is in the no-backup directory, and both backup rule files exclude it as well.
3. **The database is excluded from cloud backup and from device transfer** (point 2). A new phone signs in and syncs again. He accepted the cost that was put to him: a call note not yet sent when the phone is changed is lost. Whether it is excluded by a rule in both files or by placing the file in the no-backup directory is for S4-2's plan (Not established 16).
4. **The phone that holds real data runs the debug build while the server is on this machine** (point 3; C-21's S4-2 item 6). He accepted that a computer paired for debugging can read the app's private files. No third build type is made, and the debug build type stays debuggable. What was put to him with the option: only this machine is paired with the phone; debugging is off between sessions (C-21's S4-2 item 3); and the question is put to him again at go-live. The orchestrator's expectation, not established, is that a server with a certificate from a public authority lets the release build be used then.
5. **The client follows no redirect** (point 4): `followRedirects(false)` on the whole client, so any redirect reaches the app as an error. This meets C-21's S4-2 item 5.
6. **The app does no HTTP logging in any build** (point 5). No logging interceptor is added, so the question about `BASIC`'s request and response lines does not arise.
7. **Sync has its own read timeout of 60 seconds. Every other call keeps the 10-second defaults** (point 6).
8. **On the sign-in screen the password manager may fill and save the password, and screenshots are blocked on that screen only** (point 7). The app itself still never stores the password (C-02, ruling 1).
9. **The Keystore key carries no extra condition** (point 8): it needs no user authentication and no unlocked device, so the background sync can read the token while the phone is locked. StrongBox was not put to him; an ordinary key does not ask for it.
10. **A stored token that cannot be read is handled as a refused one** (point 9): the app deletes it, keeps the cached applications and the unsent notes, and shows the sign-in screen.

## Points that are Benjamin's to rule (this note chooses none)

[8 December 2026: all nine were ruled the same day. See "Benjamin's rulings" above. The points are kept as they were put.]

1. **Which storage option** from 1c (A to F), and whether the root `CLAUDE.md`'s "kept in encrypted storage" is met by the platform's credential-encrypted storage alone (option A) or needs encryption by the app (B to E). Each option's cost is in 1c.
2. **What leaves the phone in a backup or a transfer.** For the token: an `<exclude>` in both rule files, a file under `getNoBackupFilesDir()`, `android:allowBackup="false"` (which some makers' devices ignore for device transfer), or a combination (2a, 2b). For `callready.db`: excluded by rule, kept under `getNoBackupFilesDir()` (always excluded, Documented; whether Room's builder takes a path there was not read), or included. Excluding it either way costs the outbox's unsent notes on a new phone (Inferred); including it carries the cached applications to the new phone and into cloud backup (end-to-end encrypted on Android 9 and later with a screen lock, Documented), and, at the account limits, the file may pass the cloud size limit (25 MB or 2 MB, the pages disagree) and stop cloud backup for the whole app (Inferred). The two are separable, since rules are per file.
3. **Whether the phone that holds real data runs a debuggable build** (C-21, S4-2 item 6), and if not, which way it trusts the local root: a third build type, `isDebuggable = false` on the debug build type, or a product flavor, each with the costs in finding 4.
4. **Redirects**: whether `followRedirects(false)` applies to token requests, to the whole client, or not at all (3c). "Not at all" leaves C-21's S4-2 item 5 ("no redirect is followed for a request that carries it") unmet, and the backlog's S4-2 line carries that item ("Carries C-21's items for this ticket").
5. **Logging**: whether any HTTP logging exists in a build that holds real data, and at what level (3d). And, for Benjamin and `security-reviewer`: whether `BASIC`'s request and response lines for the device sign-in count as "logging the sign-in request" under C-02's S4-2 row ("never logs the Authorization header, the sign-in request or its reply"); `redactHeader("Authorization")` meets only its first clause (S4-2 item 8).
6. **Timeouts**: the values, and whether sync gets its own (3b).
7. **The sign-in screen**: whether the user's password manager may offer to save the password (autofill and Credential Manager), read against C-02 ruling 1; and whether `FLAG_SECURE` covers the sign-in screen, every screen (the app shows prep cards), or none (finding 5).
8. **Key properties**, for options B to D: StrongBox or not, and whether the key requires user authentication or an unlocked device, against S4-3's background sync (1d).
9. **A local token that cannot be read**, after a restore without its key or any other failure (2d): what the app does with it. C-02 ruling 8 covers a token the server refuses; applying the same handling (cache kept, sign-in shown) to an unreadable local token is a choice, for the plan or for Benjamin.

## Repository text these findings contradict (listed, not changed)

1. `android/app/src/main/AndroidManifest.xml`, the comment above the INTERNET element: "CallReady makes no network call until the ticket that first calls the backend (S5-1)" and "S5-1: replace this element with a plain INTERNET uses-permission." In `docs/BACKLOG.md`, S5-1 is "`docs-researcher` answers the verification items in SPEC section 6" (ticked), and S4-2 is the Retrofit client and sign-in. `docs/decisions/2026-11-29-stage1-library-versions.md` says the same of S5-1 ("until the first ticket that makes a network call (S5-1)"); it is a dated record. C-20 already flagged the manifest comment: "Its comment names S5-1, a number from the first backlog; in today's backlog the first ticket that calls the server is S4-2." (`docs/decisions/2026-12-05-C-20-hosting-priced.md`, line 492).
2. `android/app/src/main/java/au/com/callready/di/NetworkModule.kt`, its KDoc: "Timeouts and the shared-secret auth header are added by the ticket that first calls the backend (S5-1)." C-02 settled a per-device Bearer token, not a shared secret; and S5-1 as above.
3. `android/app/src/main/res/xml/backup_rules.xml`, its comment: "Note: This file is ignored for devices older than API 31". The documentation says this file is used on Android 11 and lower and ignored on Android 12 and higher once `dataExtractionRules` is set (2a).
4. `android/app/src/main/java/au/com/callready/data/remote/CallReadyApi.kt` declares `@GET("health")` ("`GET /health`: liveness check."). `backend/docs/api-contract.md` has no match for "health", and a search of `backend/` Python files for `/health`, `"health` and `healthz` found no such route (only the AI provider's `health` operation and demo-data keys).

Documentation that contradicts itself, for the record: the Cryptography page (1a); the DataStore guide's `<device-to-device>` against the Auto Backup reference and the platform's `device-transfer` (2b); the cloud backup size, 25 MB on the Auto Backup page and 2 MB on the testing page (2a). The `SecureTextField` default obfuscation mode, `RevealLastTyped` on the user-input page and `TextObfuscationMode.System` in the current reference, is a difference between versions, not a contradiction: the pinned material3 1.4.0 has `RevealLastTyped` (5).

## Not established

1. **A storage recommendation.** No Android page read names one mechanism for storing an access token (1b).
2. **Keystore keys and backup.** No page read says in words whether Keystore keys are ever included in a backup or transfer (2c; inferred no).
3. **Versions and dependencies.** DataStore's and `datastore-tink`'s minimum API; whether `datastore-tink` brings `tink-android`; the Tink version inside `security-crypto` 1.1.0; the year of Tink v1.24.0's "16 Oct" (the setup page calls it the latest release).
4. **First unlock.** Whether a Keystore key with no authentication or unlocked-device requirement can be used before the first unlock after a restart (1d).
5. **Missing keys.** What Tink's `AndroidKeystore.getAead` and the platform's `KeyStore.getKey` do for an alias that no longer exists; not read.
6. **OkHttp and Encrypted Client Hello (L).** OkHttp's changelog entry for 5.5.0 contains the sentence "This requires ECH support in the platform's TLS stack. Today this is only Android 17 (API 37, released June 2026)."; for the rest of the entry the fetch tool returned only a summary, which described OkHttp's ECH support as opt-in. Whether OkHttp 5.5.1 uses ECH without being asked, on a phone where C-22 E3's `domainEncryption` default applies, is not established.
7. **Android 17's localhost configuration.** Whether it follows the device's version or the app's target SDK, which C-20 left open (`docs/decisions/2026-12-05-C-20-hosting-priced.md`, lines 510 and 619); and that a `localhost` `<domain-config>` replaces it (6c; Test).
8. **Android 17's cross-profile loopback block.** Whether it touches a connection to adbd's `adb reverse` listener.
9. **Lint.** Whether the project's `lint` fails on deprecated `security-crypto` APIs.
10. **The libraries' sites.** Why `square.github.io/okhttp` and `square.github.io/retrofit` answer 404 and the GitHub pages show `lysine-dev`. The cache's OkHttp POMs name `lysine.dev/okhttp` and `github.com/lysine-dev/okhttp` as the project's home, with "Square, Inc." as developer; Retrofit's converter 3.0.0 POM names `github.com/square/retrofit` (How this was read).
11. **Restore on reinstall over adb.** Whether an `adb install` after an uninstall restores from cloud backup on Benjamin's phone, as the Auto Backup page says installs do generally (Test).
12. **Debuggable and running code as the app.** Whether, with `run-as`, the same shell can use the app's Keystore key to decrypt (finding 4).
13. **Database Inspector.** Whether it requires a debuggable app; its page does not say.
14. **Block Store.** Its artifact, version and minimum API; not read.
15. **SQLite companion files.** The `-wal`, `-shm` and `-journal` names come from SQLite; neither SQLite's nor Room's documentation was read for them (2b).
16. **Room in the no-backup directory.** Whether Room's database builder can place `callready.db` under `getNoBackupFilesDir()` (ruling point 2); not read.
17. **Silent retries through `adb reverse`.** Whether a connection reset on loopback makes OkHttp retry a `POST` there (3e).

## Sources

Every source was read on 8 December 2026. developer.android.com pages showed no "Last updated" date in the form fetched unless one is given below.

Android developer documentation:

- AndroidX Security release notes ("last updated on: December 02, 2026"; `security-crypto` 1.1.0, July 30, 2025): https://developer.android.com/jetpack/androidx/releases/security
- `EncryptedSharedPreferences` reference: https://developer.android.com/reference/androidx/security/crypto/EncryptedSharedPreferences
- `MasterKey` reference: https://developer.android.com/reference/androidx/security/crypto/MasterKey
- Cryptography: https://developer.android.com/privacy-and-security/cryptography
- Security tips (also returned for https://developer.android.com/topic/security/data): https://developer.android.com/privacy-and-security/security-tips
- Android Keystore system: https://developer.android.com/privacy-and-security/keystore
- `KeyGenParameterSpec.Builder` reference: https://developer.android.com/reference/android/security/keystore/KeyGenParameterSpec.Builder
- `KeyPermanentlyInvalidatedException` reference: https://developer.android.com/reference/android/security/keystore/KeyPermanentlyInvalidatedException
- Direct Boot: https://developer.android.com/privacy-and-security/direct-boot
- DataStore release notes (1.3.0, October 21, 2026): https://developer.android.com/jetpack/androidx/releases/datastore
- DataStore guide: https://developer.android.com/topic/libraries/architecture/datastore
- `AeadSerializer` reference: https://developer.android.com/reference/kotlin/androidx/datastore/tink/AeadSerializer
- Back up user data with Auto Backup: https://developer.android.com/identity/data/autobackup
- Android 12 behaviour changes for apps targeting 12 (the backup and restore section; the URL served the whole page): https://developer.android.com/about/versions/12/backup-restore
- `<application>` element: https://developer.android.com/guide/topics/manifest/application-element
- Backup best practices (OWASP MASVS-CODE): https://developer.android.com/privacy-and-security/risks/backup-best-practices
- Restore Credentials: https://developer.android.com/identity/sign-in/restore-credentials
- Test backup and restore: https://developer.android.com/identity/data/testingbackup
- Device Explorer: https://developer.android.com/studio/debug/device-file-explorer
- Android Debug Bridge (searched for `run-as`; absent): https://developer.android.com/tools/adb
- Debug your app: https://developer.android.com/studio/debug
- Configure build variants: https://developer.android.com/build/build-variants
- Compatibility framework tools: https://developer.android.com/guide/app-compatibility/test-debug
- Database Inspector: https://developer.android.com/studio/inspect/database
- Autofill in Compose: https://developer.android.com/develop/ui/compose/text/autofill
- Configure text fields (secure password field, saved state): https://developer.android.com/develop/ui/compose/text/user-input
- `ContentType` reference: https://developer.android.com/reference/kotlin/androidx/compose/ui/autofill/ContentType
- `SecureTextField` reference: https://developer.android.com/reference/kotlin/androidx/compose/material3/SecureTextField.composable
- `androidx.compose.foundation.text.input` package summary (`TextFieldState.Saver`): https://developer.android.com/reference/kotlin/androidx/compose/foundation/text/input/package-summary
- Passwords with Credential Manager: https://developer.android.com/identity/passwords
- `WindowManager.LayoutParams` reference (`FLAG_SECURE`; read to character 100,000 of 115,090): https://developer.android.com/reference/android/view/WindowManager.LayoutParams#FLAG_SECURE
- Secure sensitive activities: https://developer.android.com/security/fraud-prevention/activities
- Android 15 features (keyword search only): https://developer.android.com/about/versions/15/features
- Android 17 behaviour changes, apps targeting 17: https://developer.android.com/about/versions/17/behavior-changes-17
- Android 17 behaviour changes, all apps: https://developer.android.com/about/versions/17/behavior-changes-all
- `Manifest.permission` reference (read to character 100,000 of 196,770): https://developer.android.com/reference/android/Manifest.permission
- Permissions on Android: https://developer.android.com/guide/topics/permissions/overview
- Manage manifest files: https://developer.android.com/build/manage-manifests
- Network security configuration: https://developer.android.com/privacy-and-security/security-config
- Compose BOM 2026.02.01 POM (Google Maven): https://dl.google.com/android/maven2/androidx/compose/compose-bom/2026.02.01/compose-bom-2026.02.01.pom

source.android.com:

- Android Keystore (system permissions table): https://source.android.com/docs/security/features/keystore

AOSP source (android.googlesource.com, `main`; "Source" in the findings):

- `system/core` `run-as/run-as.cpp`: https://android.googlesource.com/platform/system/core/+/refs/heads/main/run-as/run-as.cpp
- `frameworks/base` `core/java/android/app/backup/FullBackup.java`: https://android.googlesource.com/platform/frameworks/base/+/refs/heads/main/core/java/android/app/backup/FullBackup.java

Tink:

- Tink Java setup (1.24.0; API level 24): https://developers.google.com/tink/setup/java
- Tink Java releases (v1.24.0 "16 Oct", marked Latest; no year shown): https://github.com/tink-crypto/tink-java/releases
- `AndroidKeysetManager.java`, `main`: https://github.com/tink-crypto/tink-java/blob/main/src/main/java/com/google/crypto/tink/integration/android/AndroidKeysetManager.java
- `AndroidKeystore.java`, `main`: https://github.com/tink-crypto/tink-java/blob/main/src/main/java/com/google/crypto/tink/integration/android/AndroidKeystore.java
- Key management overview (read; nothing on Android): https://developers.google.com/tink/key-management-overview

OkHttp (the GitHub page displays as `lysine-dev/okhttp`; source at tag `parent-5.5.1`):

- Repository and README (5.5.1 coordinates): https://github.com/square/okhttp
- `CHANGELOG.md` (5.5.1, 22 October 2026): https://github.com/square/okhttp/blob/master/CHANGELOG.md
- `okhttp/src/commonJvmAndroid/kotlin/okhttp3/OkHttpClient.kt`: https://github.com/square/okhttp/blob/parent-5.5.1/okhttp/src/commonJvmAndroid/kotlin/okhttp3/OkHttpClient.kt
- `okhttp/src/commonJvmAndroid/kotlin/okhttp3/internal/http/RetryAndFollowUpInterceptor.kt`: https://github.com/square/okhttp/blob/parent-5.5.1/okhttp/src/commonJvmAndroid/kotlin/okhttp3/internal/http/RetryAndFollowUpInterceptor.kt
- `okhttp/src/commonJvmAndroid/kotlin/okhttp3/internal/-UtilJvm.kt` (`canReuseConnectionFor`): https://github.com/square/okhttp/blob/parent-5.5.1/okhttp/src/commonJvmAndroid/kotlin/okhttp3/internal/-UtilJvm.kt
- `okhttp/src/commonJvmAndroid/kotlin/okhttp3/internal/-UtilCommon.kt` (`isSensitiveHeader`): https://github.com/square/okhttp/blob/parent-5.5.1/okhttp/src/commonJvmAndroid/kotlin/okhttp3/internal/-UtilCommon.kt
- `okhttp/src/commonJvmAndroid/kotlin/okhttp3/internal/-HeadersCommon.kt`: https://github.com/square/okhttp/blob/parent-5.5.1/okhttp/src/commonJvmAndroid/kotlin/okhttp3/internal/-HeadersCommon.kt
- `okhttp/src/commonJvmAndroid/kotlin/okhttp3/Request.kt`: https://github.com/square/okhttp/blob/parent-5.5.1/okhttp/src/commonJvmAndroid/kotlin/okhttp3/Request.kt
- `okhttp/src/commonJvmAndroid/kotlin/okhttp3/internal/connection/RealRoutePlanner.kt`: https://github.com/square/okhttp/blob/parent-5.5.1/okhttp/src/commonJvmAndroid/kotlin/okhttp3/internal/connection/RealRoutePlanner.kt
- `okhttp/src/androidMain/AndroidManifest.xml`: https://github.com/square/okhttp/blob/parent-5.5.1/okhttp/src/androidMain/AndroidManifest.xml
- `okhttp-logging-interceptor/README.md`: https://github.com/square/okhttp/blob/parent-5.5.1/okhttp-logging-interceptor/README.md
- `okhttp-logging-interceptor/src/main/kotlin/okhttp3/logging/HttpLoggingInterceptor.kt`: https://github.com/square/okhttp/blob/parent-5.5.1/okhttp-logging-interceptor/src/main/kotlin/okhttp3/logging/HttpLoggingInterceptor.kt
- Calls: https://lysine.dev/okhttp/features/calls/
- Interceptors: https://lysine.dev/okhttp/features/interceptors/

Retrofit (the GitHub page displays as `lysine-dev/retrofit`; source first read on `trunk`, quotations now cited from `retrofit-3.0.0-sources.jar`, below):

- Repository and README (3.0.0 coordinates): https://github.com/square/retrofit
- Releases (3.0.0 marked Latest, "15 May"): https://github.com/square/retrofit/releases
- `CHANGELOG.md` (3.0.0, 2025-05-15): https://github.com/square/retrofit/blob/trunk/CHANGELOG.md
- `retrofit/src/main/java/retrofit2/KotlinExtensions.kt`: https://github.com/square/retrofit/blob/trunk/retrofit/src/main/java/retrofit2/KotlinExtensions.kt
- `retrofit/src/main/java/retrofit2/HttpException.java`: https://github.com/square/retrofit/blob/trunk/retrofit/src/main/java/retrofit2/HttpException.java
- `retrofit/src/main/java/retrofit2/Response.java`: https://github.com/square/retrofit/blob/trunk/retrofit/src/main/java/retrofit2/Response.java
- `retrofit/src/main/java/retrofit2/Invocation.java`: https://github.com/square/retrofit/blob/trunk/retrofit/src/main/java/retrofit2/Invocation.java
- Project site (introduction only): https://lysine.dev/retrofit/

Local copies in this machine's Gradle cache (read 8 December 2026, in the correction round; sources jars as the orchestrator extracted them, POMs read in place under the user's `.gradle/caches/modules-2/files-2.1/`):

- `okhttp-android-5.5.1-sources.jar`: `okhttp3/internal/Tags.kt` (lines 107 to 112), `okhttp3/internal/connection/RealCall.kt` (lines 211 to 221), `okhttp3/Request.kt` (lines 190 to 192), `okhttp3/Interceptor.kt` (lines 119 to 125), `okhttp3/internal/http/RealInterceptorChain.kt` (line 189).
- `retrofit-3.0.0-sources.jar`: `retrofit2/HttpServiceMethod.java` (lines 54, 105, 205, 252), `retrofit2/HttpException.java` (lines 21, 25, 34 to 36, 49), `retrofit2/Invocation.java` (lines 29, 108), `retrofit2/RequestFactory.java` (lines 123 to 136), `retrofit2/Response.java` (lines 140, 155), `retrofit2/KotlinExtensions.kt` (lines 53, 92, 99).
- `material3-android-1.4.0-sources.jar`: `androidx/compose/material3/SecureTextField.kt` (lines 55 to 58, 132, 142, 144, 390 to 391).
- `com.squareup.okhttp3/okhttp/5.5.1/.../okhttp-5.5.1.pom` and `com.squareup.okhttp3/okhttp-android/5.5.1/.../okhttp-android-5.5.1.pom` (`<url>`, `<developers>`, `<scm>`); `com.squareup.retrofit2/converter-kotlinx-serialization/3.0.0/.../converter-kotlinx-serialization-3.0.0.pom` (`<url>`, `<scm>`).

Did not load (404 on 8 December 2026): https://square.github.io/okhttp/changelogs/changelog/ ; https://square.github.io/okhttp/changelog/ ; https://square.github.io/okhttp/5.x/okhttp/okhttp3/-ok-http-client/index.html ; https://square.github.io/okhttp/5.x/okhttp/okhttp3/-ok-http-client/-builder/index.html ; https://square.github.io/retrofit/

Repository files read for context: the root `CLAUDE.md`; `backend/CLAUDE.md`; `docs/BACKLOG.md` (the S4-2, S4-3 and S5-1 lines); `docs/decisions/2026-11-29-C-02-device-token-sign-in.md`; `docs/decisions/2026-12-05-C-21-proxy-and-container-findings.md` (lines 1 to 526, which hold the S4-2 list); `docs/decisions/2026-12-07-C-22-local-runbook-research.md` (sections E1 to E5, "Not established", the rulings and the phone test); `docs/decisions/2026-12-05-C-20-hosting-priced.md` (lines 485 to 624, the section on reaching the local server, read in the correction round); `docs/deployment.md` (lines 540 to 569, the `adb reverse` way, read in the correction round); `docs/decisions/2026-11-30-C-12-phone-cache-and-outbox.md` ("Addition, S3-2b", "For S4-3", and "Addition, S4-1"; in the correction round also lines 228 to 249, 387 and 405 to 444 for the first-byte figures); `docs/decisions/2026-12-08-C-23-call-screening-findings.md` (form); `docs/decisions/2026-11-29-stage1-library-versions.md` (searched for OkHttp, Retrofit and S5-1); `backend/docs/api-contract.md` (the CR-06 device tokens and sync sections and the rate-limit table); `android/gradle/libs.versions.toml`; `android/app/build.gradle.kts`; `android/app/src/main/AndroidManifest.xml`; `android/app/src/main/res/xml/backup_rules.xml`; `android/app/src/main/res/xml/data_extraction_rules.xml`; `android/app/src/main/java/au/com/callready/di/NetworkModule.kt`; `android/app/src/main/java/au/com/callready/data/remote/CallReadyApi.kt`; and a search of `android/app/src/main` for the database file name.

## Addition, S4-2: what was built (8–9 December 2026)

Implemented by `android-builder` strictly under `android/` against Benjamin's ten rulings above, C-02's S4-2 row, C-12's S4-1 S4-2 items, C-21's S4-2 items, and `backend/docs/api-contract.md`.

### Built components

- **Build configuration and debug-only local CA (`android/app/build.gradle.kts`, `android/app/src/main/res/xml/network_security_config.xml`)**:
  - `callready.backendBaseUrl` (default `https://backend.invalid/`) is validated at Gradle configuration time to require `https://`, trailing `/`, no quotes or backslashes, `URI.userInfo == null` (no embedded credentials), and a non-blank `URI.host` without whitespace or XML-unsafe characters.
  - Default `network_security_config.xml` sets `<base-config cleartextTrafficPermitted="false">` and an explicit `<domain-config cleartextTrafficPermitted="false">` for `localhost`, `127.0.0.1` and `ip6-localhost` (`includeSubdomains="false"`), trusting `<certificates src="system" />` only (disabling Android 17's implicit cleartext localhost configuration in release builds too).
  - `GenerateDebugLocalCaConfig` is registered only for `debug` variants when `-Pcallready.debugLocalCaCertPath` is set and non-blank. It rejects missing/non-regular files, canonical paths inside the repository root, files lacking `-----BEGIN CERTIFICATE-----` and files containing `PRIVATE KEY`, and emits `raw/callready_local_root.pem` plus a debug `xml/network_security_config.xml` trusting `@raw/callready_local_root` solely for `backendBaseHost` (`cleartextTrafficPermitted="false"`, no `<debug-overrides>`, no `"user"` store) and `system` for the remaining loopback names. Release variants ignore `callready.debugLocalCaCertPath`.
- **Manifest and backup exclusions (`AndroidManifest.xml`, `data_extraction_rules.xml`, `backup_rules.xml`)**:
  - `AndroidManifest.xml` declares `<uses-permission android:name="android.permission.INTERNET" />`, sets `android:allowBackup="false"` and references `android:networkSecurityConfig="@xml/network_security_config"`.
  - `data_extraction_rules.xml` (`<cloud-backup>` and `<device-transfer>`) and `backup_rules.xml` (`<full-backup-content>`) exclude `root` `no_backup/device_token.bin`, `database` `.`, `sharedpref` `.`, and `file` `.`.
- **Encrypted device token storage (`data/auth/TokenCipher.kt`, `DeviceTokenStore.kt`, `StoredDeviceSession.kt`, `di/AuthModule.kt`)**:
  - Zero new dependencies added to `android/gradle/libs.versions.toml` (ruling 1).
  - `AndroidKeystoreTokenCipher` uses `AndroidKeyStore` (`KEY_ALIAS = "au.com.callready.device_token.aes_gcm.v1"`, `AES/GCM/NoPadding`, 256-bit key, `setRandomizedEncryptionRequired(true)`, AAD-bound, without `setUserAuthenticationRequired`, `setUnlockedDeviceRequired` or `setIsStrongBoxBacked` per ruling 9) behind an internal `KeystoreCipherBackend` (`AndroidKeystoreBackend`) seam. During `encrypt()`, an existing key entry that throws `UnrecoverableKeyException`, `InvalidKeyException` or a non-busy `ProviderException` is deleted and regenerated once, while API 31+ `BackendBusyException` preserves `KEY_ALIAS`.
  - `FileDeviceTokenStore` writes `[version=1][ivLen][iv][ciphertext+tag]` of JSON-serialized `StoredDeviceSession` atomically to `context.noBackupFilesDir/device_token.bin` (ruling 2). Checks `!tokenFile.exists()` before invoking `TokenCipher`, maintains an in-memory cache for OkHttp, and on any `GeneralSecurityException`, `ProviderException`, `IOException`, `SerializationException` or `IllegalArgumentException` during read/parse/decrypt logs only `${e::class.java.simpleName}`, deletes the unreadable file, clears the cache and returns `TokenReadResult.Corrupted` (ruling 10).
- **Retrofit / OkHttp / session coordination (`data/remote/`, `di/NetworkModule.kt`, `data/local/WriteTransactionRunner.kt`, `di/DatabaseModule.kt`, `DeviceSessionCoordinator.kt`, `AuthRepository.kt`)**:
  - `CallReadyApi` replaces `@GET("health")` (`HealthResponse.kt` removed) with `signIn` (`POST api/auth/device-token`), `revokeDeviceToken` (`POST api/auth/device-token/revoke`, `@RequiresDeviceToken`), and `sync` (`GET api/sync`, `@RequiresDeviceToken`, `@SyncReadTimeout`), each returning Retrofit `Response<T>`.
  - `DeviceSignInRequest` (`toString()` returns `"DeviceSignInRequest(redacted)"`), `DeviceTokenResponse` (redacts `token`), and `SyncApplicationDto` family (`toString()` prints IDs only) match `backend/docs/api-contract.md`; `ApiErrorParser` maps `400` field errors (with empty or non-JSON `400` responses falling back to `UnexpectedServerError(400)`), `403` `code == "account_locked"` with `retry_after`, `409` `code == "too_many_devices"`, and `429` `Retry-After` / `code` without matching English `detail` sentences. `DefaultAuthRepository` catches `GeneralSecurityException`, `ProviderException`, `IOException` and `IllegalArgumentException` on session save and returns `SignInResult.StorageError`.
  - `NetworkModule` configures `OkHttpClient` with `ConnectionSpec.MODERN_TLS`, `followRedirects(false)`, `followSslRedirects(false)`, 10-second connect/read/write defaults, `Authenticator.NONE`, `CookieJar.NO_COOKIES` and no `HttpLoggingInterceptor` (rulings 5 and 6).
  - `CallReadyRequestInterceptor` enforces `https` and exact `host`/`port` match against `configuredOrigin`, attaches `Authorization: Bearer` only to `@RequiresDeviceToken` calls (removing any header elsewhere), raises the read timeout to 60 seconds on `@SyncReadTimeout` (ruling 7), and triggers `UnauthorizedTokenHandler.onTokenRejected(sentToken)` once without retry on `401` for non-revoke token calls (never on `403`).
  - `DeviceSessionCoordinator` and `DefaultAuthRepository` preserve Room cache and outbox on `TokenRejected` and `UnreadableToken`; expose `observeUnsentNoteCount()` and `observeLastSyncedAt()` on `AuthRepository` (avoiding direct DAO dependencies in `AuthViewModel`); and on explicit `signOut()`, attempt best-effort `revokeDeviceToken()`, clear the local token, and run `applicationDao.deleteAllSynced()` + `syncStateDao.clear()` inside one `RoomWriteTransactionRunner` write transaction (keeping demo rows and `call_log` outbox intact).
- **Sign-in and signed-in UI (`ui/auth/`, `MainActivity.kt`, `res/values/strings.xml`, `di/RepositoryModule.kt`)**:
  - `MainActivity` hosts `AuthRootRoute` (retiring `ui/hello/*`).
  - `DefaultDeviceNameProvider` derives a plain label from `Build.MODEL` (fallback `"Android phone"`), stripping `Cc`, `Cf`, `Zl`, `Zp`, `Co`, `Cn` and surrogates and capping at 100 characters without reading hardware IDs.
  - `AuthViewModel` holds `passwordState = TextFieldState()` outside saved instance state and clears it in `finally` after every `submitSignIn()` and in `onCleared()`.
  - `SignInScreen` sets `WindowManager.LayoutParams.FLAG_SECURE` via `DisposableEffect` while composed (ruling 8), uses `SecureTextField` (`ContentType.Password`) and `OutlinedTextField` (`ContentType.EmailAddress + ContentType.Username`), guards the `deviceName` IME `onDone` action with `if (canSubmit)`, checks `retryAfterSeconds > 0` before rendering retry-after plurals, and displays the configured server URL, SPEC §8 privacy notice, signed-out reason / unsent note banners, and contract-mapped errors. `SignedInScreen` shows device name, server URL, sync timestamp / "Never synced", unsent note count, version, and sign-out confirmation dialog.

### Repository text contradictions resolved

All four contradictions listed in "Repository text these findings contradict" above were resolved: `AndroidManifest.xml` (restored `INTERNET`, replaced `S5-1` comment), `NetworkModule.kt` (updated `S5-1` / shared-secret KDoc), `backup_rules.xml` (corrected inverted API 31+ comment), and `CallReadyApi.kt` (removed `@GET("health")` and `HealthResponse.kt`).

### Verification and remaining device/emulator checks

- `.\gradlew.bat clean assembleDebug --console=plain`: passed (44 tasks).
- `.\gradlew.bat testDebugUnitTest --console=plain`: **44 suites, 472 tests, 0 failures, 0 errors, 0 skipped** (`AndroidKeystoreTokenCipherTest` covers the `KeystoreCipherBackend` seam; `FileDeviceTokenStoreTest` and `AuthRepositoryTest` use a software AES-256-GCM `TokenCipher` double under Robolectric; `CallReadyApiAndInterceptorTest` uses HTTPS `MockWebServer` with an ephemeral `keytool` PKCS12 cert and IPv4-only `localhost` `Dns` override).
- `.\gradlew.bat lint --console=plain`: **0 errors** (21 pre-existing template/dependency warnings in `AndroidManifest.xml`, `colors.xml` and `libs.versions.toml`).
- Hardening negative checks and throwaway external PEM check: `callready.backendBaseUrl=https://user:pass@example.com/` failed Gradle configuration fast, a throwaway PEM containing `PRIVATE KEY` failed `:app:generateDebugLocalCaConfig`, and with `-Pcallready.backendBaseUrl=https://localhost:8443/` plus a throwaway external cert-only PEM, `aapt2 dump resources` / `dump xmltree` verified `app-debug.apk` bundled `res/raw/callready_local_root.pem` scoped to `localhost` only while `app-release-unsigned.apk` omitted any `raw/` resource and trusted `system` only.
- **Not run in automated checks (for Benjamin on device/emulator):** live sign-in, `AndroidKeystoreTokenCipher` hardware Keystore round-trip and post-reboot before-first-unlock check against `callready-hosted` over `adb reverse tcp:8443 tcp:8443` using `%LOCALAPPDATA%\CallReady\callready-local-root.pem`; cloud-backup and D2D restore test scripts (`test_cloud_backup.sh` / `test_d2d.sh`) and `adb shell run-as`; API 37 emulator check refusing `http://localhost:8443/`; process-death check on `SignInScreen`; C-21 item 10 outside-network IPv6 test; and C-21 item 12 check after the first scheduled night.
