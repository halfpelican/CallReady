# C-26: WorkManager, Hilt-Work, and background sync setup (S4-3)

Date: 2026-12-09
Researched by: `docs-researcher` for S4-3 (CR-06)
Status: Findings (no app code changed; records facts, trade-offs, and items to prove on first build/test)
Affects: CR-06; S4-3, S5-3 (process startup / lazy initialization); `android/gradle/libs.versions.toml`, `android/app/build.gradle.kts`, `android/app/src/main/AndroidManifest.xml`, `android/app/src/main/java/au/com/callready/CallReadyApplication.kt`

Confidence labels used below:
- **Documented**: stated in current official documentation (`developer.android.com`, `dagger.dev`, `dl.google.com` Maven metadata, or `mvnrepository.com` Maven metadata mirror).
- **Source**: verified directly in AndroidX / AOSP source or in artifacts/manifests/sources already downloaded in this machine's local Gradle cache (`%USERPROFILE%\.gradle\caches\modules-2\files-2.1\`).
- **Inferred**: reasoned directly from Documented or Source facts named in the entry.
- **Not established - must be tested**: cannot be confirmed statically from available docs/cache; must be proved when S4-3 builds and runs tests.

---

## Questions to confirm

1. **Current stable versions of `androidx.work:work-runtime-ktx` and `androidx.work:work-testing` and toolchain compatibility** against CallReady's pins (`agp = "9.4.1"`, `kotlin = "2.2.10"`, `ksp = "2.3.14"`, `hilt = "2.60.1"`, `androidxHilt = "1.4.0"`, `room3 = "3.0.3"`, `sqlite = "2.7.1"`, `compileSdk = 37`, `targetSdk = 37`, `minSdk = 29`):
   - Latest stable WorkManager version (e.g., 2.12.0 vs 2.11.x vs 2.10.x) and release dates.
   - `kotlin-stdlib` dependency and whether Kotlin metadata compatibility with `kotlin = "2.2.10"` (cannot read 2.4.x metadata per `2026-11-29-stage1-library-versions.md` gotcha 5) is established or requires Gradle compile verification.
   - `minSdk`, `compileSdk`, AGP, and Room 2 (transitive inside WorkManager) vs Room 3 (`androidx.room3:3.0.3`) compatibility.
2. **`androidx.hilt:hilt-work:1.4.0` + KSP `androidx.hilt:hilt-compiler:1.4.0` setup:**
   - Using `androidx.hilt:hilt-work:1.4.0` + `ksp("androidx.hilt:hilt-compiler:1.4.0")` alongside `ksp("com.google.dagger:hilt-compiler:2.60.1")` and `kotlin = "2.2.10"`.
   - `@HiltWorker` + `@AssistedInject` constructor (`@Assisted appContext: Context`, `@Assisted workerParams: WorkerParameters`) for `CoroutineWorker`.
   - `CallReadyApplication : Application(), Configuration.Provider` with `@Inject lateinit var workerFactory: HiltWorkerFactory` and `override val workManagerConfiguration: Configuration` (property signature in WorkManager 2.9.0+ vs removed `getWorkManagerConfiguration()`).
   - Whether implementing `Configuration.Provider` / building `Configuration` triggers WorkManager initialization or DB/network instantiation during `Application.onCreate()`, which would affect `CallScreeningService` cold starts (S5-3).
3. **Selective disabling of `WorkManagerInitializer` in `AndroidManifest.xml`:**
   - Exact App Startup manifest merge syntax to disable `androidx.work.WorkManagerInitializer` while preserving `okhttp3.internal.platform.PlatformInitializer` from `okhttp-android:5.5.1`.
4. **Periodic sync, `Retry-After` delayed work, backup exclusion, Android 16/17 behavior, and Robolectric testing:**
   - `PeriodicWorkRequest.MIN_PERIODIC_INTERVAL_MILLIS`, `MIN_PERIODIC_FLEX_MILLIS`, 1-hour periodic sync with `ExistingPeriodicWorkPolicy.KEEP` and `Constraints(NetworkType.CONNECTED)`.
   - `OneTimeWorkRequest` with `setInitialDelay(delaySeconds, TimeUnit.SECONDS)` and `ExistingWorkPolicy.REPLACE` for `429 Retry-After`, compared against `Result.retry()` backoff limits (`MIN_BACKOFF_MILLIS`, `MAX_BACKOFF_MILLIS`), plus unique-name / self-cancellation hazards.
   - Where WorkManager stores its internal database (`androidx.work.workdb`) and preferences, and whether CallReady's existing `backup_rules.xml` and `data_extraction_rules.xml` already exclude them.
   - Android 16/17 background restrictions (App Standby Buckets, Doze, JobScheduler quotas, Android 17 Memory Limiter).
   - Robolectric unit testing with `androidx.work:work-testing` (`WorkManagerTestInitHelper`, `TestDriver`, `TestListenableWorkerBuilder`, and `Configuration.Provider` test interactions).

---

## How this was verified (read on 2026-12-09)

- **Repository files read directly:** `CLAUDE.md`, `android/gradle/libs.versions.toml`, `android/app/build.gradle.kts`, `android/app/src/main/AndroidManifest.xml`, `android/app/src/main/java/au/com/callready/CallReadyApplication.kt`, `android/app/src/main/res/xml/backup_rules.xml`, `android/app/src/main/res/xml/data_extraction_rules.xml`, `android/app/src/main/java/au/com/callready/data/remote/CallReadyApi.kt`, `android/app/src/main/java/au/com/callready/data/remote/ApiErrorParser.kt`, `android/app/src/main/java/au/com/callready/di/NetworkModule.kt`, `android/app/src/main/java/au/com/callready/di/DatabaseModule.kt`, `android/app/src/main/java/au/com/callready/data/local/CallReadyDatabase.kt`, `android/app/src/main/java/au/com/callready/data/auth/DeviceSessionCoordinator.kt`, `android/app/src/test/java/au/com/callready/di/DatabaseModuleTest.kt`, `backend/docs/api-contract.md` (sync and 429 sections), `docs/SPEC.md`, `docs/BACKLOG.md`, `docs/decisions/2026-11-29-stage1-library-versions.md`, `docs/decisions/2026-11-30-C-12-phone-cache-and-outbox.md`, `docs/decisions/2026-12-08-C-23-call-screening-findings.md`, and `docs/decisions/2026-12-08-C-24-phone-client-and-token-storage.md`.
- **Local Gradle cache (`%USERPROFILE%\.gradle\caches\modules-2\files-2.1\`) inspected directly:** `okhttp-android-5.5.1` (`okhttp.aar` `AndroidManifest.xml`, `okhttp-android-5.5.1-sources.jar` `PlatformInitializer.kt`), `startup-runtime-1.2.0` (`AndroidManifest.xml`), `androidx.hilt:hilt-lifecycle-viewmodel:1.4.0` (`.module`), `androidx.hilt:hilt-lifecycle-viewmodel-compose:1.4.0` (`.module`), `androidx.room3:room3-runtime:3.0.3` (`.module`), and `androidx.sqlite:sqlite:2.7.1` / `sqlite-framework-android:2.7.1` (`.module` and sources jar).
- **Web verification constraint:** In this environment `run_command` is offline (DNS/network sandboxed), so external docs and Maven metadata were checked via `search_web` against `developer.android.com`, `dagger.dev`, `dl.google.com`, `android.googlesource.com`, `github.com/androidx/androidx`, and `mvnrepository.com`. Because `androidx.work` and `androidx.hilt:hilt-work` are not yet in the local Gradle cache, their compiled `.aar` bytecode metadata could not be inspected directly and is explicitly marked `Not established - must be tested`.

---

## Short summary for S4-3

1. **Versions:** Latest stable WorkManager is **`2.12.0`** (released 23 September 2026); `2.12.1` and `2.13.x` do not exist as of 9 December 2026. Add `androidx.work:work-runtime-ktx:2.12.0` (which pulls `work-runtime:2.12.0`), `testImplementation("androidx.work:work-testing:2.12.0")`, `androidx.hilt:hilt-work:1.4.0`, and `ksp("androidx.hilt:hilt-compiler:1.4.0")`.
2. **Kotlin & Room 3 compatibility:** `work-runtime:2.12.0` declares `kotlin-stdlib:2.1.20` (same as `room3-runtime:3.0.3`, released 9 September 2026 and already compiling cleanly with `kotlin = "2.2.10"`). However, exact Kotlin bytecode metadata compatibility (`2.2.x`/`2.3.x` vs `2.4.x`) is **Not established - must be tested** on first Gradle compile; if a metadata mismatch ever occurs, the known fix is raising `kotlin` to `2.3.21` (`2026-11-29-stage1-library-versions.md` gotcha 5) or falling back to `2.11.2`. Room 2 inside WorkManager (`androidx.room`) coexists cleanly with Room 3 (`androidx.room3:3.0.3`) and `sqlite-framework:2.7.1`.
3. **Lazy startup & `CallScreeningService` safety:** Selectively remove **only** `androidx.work.WorkManagerInitializer` (`tools:node="remove"`) inside `androidx.startup.InitializationProvider` (`tools:node="merge"`), keeping `okhttp3.internal.platform.PlatformInitializer` intact (and adding `xmlns:tools="http://schemas.android.com/tools"` to `<manifest>`). Have `CallReadyApplication` implement `Configuration.Provider` using the Kotlin property `override val workManagerConfiguration: Configuration` (WorkManager 2.9.0+). Injecting `HiltWorkerFactory` passes lazy `Provider` wrappers and does not initialize WorkManager or instantiate DB/network graphs during `Application.onCreate()`, provided nothing in `Application.onCreate()` or `CallScreeningService` injects or calls `WorkManager.getInstance(...)`.
4. **`429 Retry-After` vs `Result.retry()`:** `OneTimeWorkRequest` with `setInitialDelay(delaySeconds, TimeUnit.SECONDS)` avoids `Result.retry()`'s fixed `BackoffPolicy` / `MIN_BACKOFF_MILLIS` (10s) doubling. **Crucial hazard:** `ExistingWorkPolicy.REPLACE` cancels **running** work of the same unique name as well as pending work, so (a) one-time sync/retry work MUST use a different unique name from `enqueueUniquePeriodicWork`, and (b) `SyncWorker` must not call `REPLACE` on its own currently-executing unique name before finishing.
5. **Backups & Android 16/17:** WorkManager stores `androidx.work.workdb` in `noBackupFilesDir`, and CallReady's `backup_rules.xml` and `data_extraction_rules.xml` already exclude `database .` and `sharedpref .`, so no backup rule edits are needed. Under Android 17 (`targetSdk = 37`), Memory Limiter enforces strict per-app RAM limits (`REASON_MEMORY_LIMITER`), which is relevant if a background sync parses a multi-megabyte account-limit JSON payload in memory.

---

## Findings

### 1. WorkManager versions (`work-runtime-ktx`, `work-testing`) and toolchain compatibility

| Item | Result | Source & date/version | Confidence |
|---|---|---|---|
| Latest stable WorkManager release | **`2.12.0`** (23 September 2026; after `2.12.0-alpha01` 2026-07-15, `2.12.0-beta01` 2026-07-29, `2.12.0-rc01` 2026-08-12). Prior maintenance patch: `2.11.2` (25 March 2026). Neither `2.12.1` nor `2.13.x` is released as of 9 December 2026 (one guide page snippet shows `"2.12.1" // or "2.12.0"` as a placeholder, but the release notes and Google Maven list `2.12.0` as latest stable). | https://developer.android.com/jetpack/androidx/releases/work (2.12.0, 2026-09-23; 2.11.2, 2026-03-25); https://dl.google.com/dl/android/maven2/androidx/work/work-runtime-ktx/maven-metadata.xml ; https://mvnrepository.com/artifact/androidx.work/work-runtime/2.12.0 | **Documented** |
| `work-runtime-ktx` vs `work-runtime` | Since WorkManager `2.9.0`, Kotlin and coroutine APIs (`CoroutineWorker`, `PeriodicWorkRequestBuilder`, `OneTimeWorkRequestBuilder`) moved into `androidx.work:work-runtime`, and `work-runtime-ktx` is an empty artifact depending on `work-runtime`. Declaring `androidx.work:work-runtime-ktx:2.12.0` or `androidx.work:work-runtime:2.12.0` provides identical classes. | https://developer.android.com/jetpack/androidx/releases/work (2.9.0); https://mvnrepository.com/artifact/androidx.work/work-runtime-ktx | **Documented** |
| `work-testing` stable version | **`androidx.work:work-testing:2.12.0`** (23 September 2026). | https://developer.android.com/jetpack/androidx/releases/work (2.12.0) | **Documented** |
| `kotlin-stdlib` dependency of `2.12.0` | `work-runtime:2.12.0`, `work-runtime-ktx:2.12.0`, `work-testing:2.12.0`, and `work-analytics:2.12.0` all declare `org.jetbrains.kotlin:kotlin-stdlib:2.1.20`. Release notes state no Kotlin compiler minimum above that. | https://mvnrepository.com/artifact/androidx.work/work-runtime/2.12.0 ; https://developer.android.com/jetpack/androidx/releases/work | **Documented** |
| Compatibility with `kotlin = "2.2.10"` | CallReady's `hilt-android:2.60.1` already raises runtime `kotlin-stdlib` to `2.3.21` (`2026-11-29-stage1-library-versions.md` line 255). AndroidX artifacts from September 2026 in the local Gradle cache (`androidx.room3:room3-runtime:3.0.3`, released 2026-09-09; `androidx.sqlite:sqlite:2.7.1`) also declare `kotlin-stdlib:2.1.20`, were built with Gradle 9.5.0, and compile cleanly with `kotlin = "2.2.10"`. Expect `2.12.0` to work with `2.2.10` (**Inferred**), **but** because `work-runtime:2.12.0`'s compiled `.class` `@Metadata` version is not in the local cache and could not be inspected offline, Kotlin metadata compatibility (`<= 2.3.x` vs `2.4.x`) is **Not established - must be tested** on the first Gradle compile. | Local cache `room3-runtime-3.0.3.module`, `sqlite-2.7.1.module`; `docs/decisions/2026-11-29-stage1-library-versions.md` (gotcha 5, line 255) | **Inferred** + **Not established - must be tested** |
| Fallback if `2.12.0` fails metadata check | If Gradle fails with `"Module was compiled with an incompatible version of Kotlin. The binary version of its metadata is 2.4.x, expected version is 2.2.0"`, either bump `kotlin` to `2.3.21` (with `kotlinxSerialization = "1.11.0"`) per `2026-11-29-stage1-library-versions.md` gotcha 5, or test `2.11.2` (2026-03-25). | `docs/decisions/2026-11-29-stage1-library-versions.md` (gotcha 5) | **Inferred** |
| `minSdk`, `compileSdk`, and AGP | `2.12.0` raised `minSdk` from API 23 to **API 24** (`2.11.0` had raised it from 21 to 23). WorkManager requires `compileSdk >= 33` (compiled with SDK 35+) and supports API 35/36/37. CallReady uses `minSdk = 29` (>= 24), `compileSdk = 37`, `agp = "9.4.1"`. | https://developer.android.com/jetpack/androidx/releases/work (2.11.0, 2.12.0); `android/app/build.gradle.kts` | **Documented** |
| Room 2 (transitive in WorkManager) vs Room 3 (`3.0.3`) | `work-runtime:2.12.0` has a runtime dependency on Room 2 (`androidx.room:room-runtime`). Room 3 (`androidx.room3:room3-runtime:3.0.3`) deliberately moved all artifacts and package names from `androidx.room` to `androidx.room3` specifically to avoid classpath conflicts with libraries like WorkManager that depend on Room 2 (**Documented**). In addition, CallReady's `androidx.sqlite:sqlite-framework:2.7.1` retains both `FrameworkSQLiteOpenHelperFactory` (Room 2 `SupportSQLite`) and `AndroidSQLiteDriver` (Room 3) (**Source**, local cache). | https://developer.android.com/training/data-storage/room/migrate-room-3 (Migrate from Room 2.x to Room 3.0); https://mvnrepository.com/artifact/androidx.work/work-runtime/2.12.0 ; local cache `sqlite-framework-android-2.7.1-sources.jar` | **Documented** + **Source** |

---

### 2. `androidx.hilt:hilt-work:1.4.0` + KSP `androidx.hilt:hilt-compiler:1.4.0` setup and lazy startup

| Item | Result | Source & date/version | Confidence |
|---|---|---|---|
| `hilt-work` and `hilt-compiler` versions | `androidx.hilt:hilt-work:1.4.0` + `ksp("androidx.hilt:hilt-compiler:1.4.0")` alongside `ksp("com.google.dagger:hilt-compiler:2.60.1")` (`androidxHilt = "1.4.0"` is already pinned in `android/gradle/libs.versions.toml`). AndroidX Hilt `1.4.0` (released 1 July 2026) requires KGP >= 2.2.0 (`kotlin = "2.2.10"` satisfies this). `hilt-lifecycle-viewmodel:1.4.0` in the local cache declares `kotlin-stdlib:2.2.20` and `hilt-android:2.59` and compiles with `kotlin = "2.2.10"` and `ksp = "2.3.14"`. | https://developer.android.com/jetpack/androidx/releases/hilt (1.4.0, 2026-07-01); local cache `hilt-lifecycle-viewmodel-1.4.0.module`; `android/gradle/libs.versions.toml` | **Documented** (version, KGP >= 2.2.0) + **Inferred** (`hilt-work` + `hilt-compiler:1.4.0` under KSP 2.3.14 — prove on first compile) |
| Why `androidx.hilt:hilt-compiler` is mandatory | Dagger's `com.google.dagger:hilt-compiler` alone does not generate the `WorkerAssistedFactory` bindings for `@HiltWorker`. Without `ksp("androidx.hilt:hilt-compiler:1.4.0")`, `HiltWorkerFactory` receives an empty map and WorkManager fails at runtime with `NoSuchMethodException: ...<init>(Context, WorkerParameters)` when falling back to default reflection. Per `2026-11-29-stage1-library-versions.md` gotcha 7, do not overwrite Hilt KSP processor arguments. | https://developer.android.com/training/dependency-injection/hilt-jetpack ; https://github.com/androidx/androidx (HiltWorkManager issues) | **Documented** |
| Worker annotations & signature | Annotate the worker class with `@HiltWorker` (`androidx.hilt.work.HiltWorker`) and its constructor with `@AssistedInject` (`dagger.assisted.AssistedInject`), annotating both `Context` and `WorkerParameters` with `@Assisted` (`dagger.assisted.Assisted`), extending `CoroutineWorker(appContext, workerParams)`. | https://developer.android.com/training/dependency-injection/hilt-jetpack | **Documented** |
| `Configuration.Provider` property signature (WorkManager 2.9.0+) | WorkManager `2.9.0` changed `Configuration.Provider` from `fun getWorkManagerConfiguration(): Configuration` to the Kotlin property `val workManagerConfiguration: Configuration`. Overriding `getWorkManagerConfiguration()` fails to compile (`'getWorkManagerConfiguration' overrides nothing`). | https://developer.android.com/training/dependency-injection/hilt-jetpack ; https://developer.android.com/jetpack/androidx/releases/work (2.9.0+) | **Documented** |
| `CallReadyApplication` wiring | `@HiltAndroidApp class CallReadyApplication : Application(), Configuration.Provider` with `@Inject lateinit var workerFactory: HiltWorkerFactory` and `override val workManagerConfiguration: Configuration get() = Configuration.Builder().setWorkerFactory(workerFactory).build()`. (Alternative: `by lazy { ... }` ensures `Configuration.Builder` and its default executor/dispatcher configuration are constructed at most once if `workManagerConfiguration` is read multiple times, provided it is never read before `super.onCreate()` injects `workerFactory`.) | https://developer.android.com/training/dependency-injection/hilt-jetpack ; WorkManager `Configuration` source (`androidx-main`) | **Documented** (`get() =`) + **Source** (`Configuration` default executor) |
| Startup cost during `Application.onCreate()` / `CallScreeningService` starts | 1. `@HiltAndroidApp` performs members injection during `super.onCreate()` (**Documented**, `dagger.dev/hilt/`).<br>2. `HiltWorkerFactory` injects `Map<String, Provider<WorkerAssistedFactory<? extends ListenableWorker>>>` (**Source**, `androidx-main`). Because the map values are `javax.inject.Provider` wrappers, injecting `HiltWorkerFactory` in `Application.onCreate()` does **not** instantiate any `Worker` or worker dependencies (`CallReadyDatabase`, `OkHttpClient`, `CallReadyApi`, `SyncRepository`) (**Inferred**).<br>3. With `WorkManagerInitializer` disabled, implementing `Configuration.Provider` enables **on-demand initialization**: WorkManager does **not** initialize during `Application.onCreate()`, does not open `androidx.work.workdb`, and does not call `workManagerConfiguration` until the **first** call to `WorkManager.getInstance(context)` (**Documented** + **Source**, `WorkManagerImpl.getInstance`).<br>4. **Hazard for S4-3 / S5-3:** If anything constructed during `Application.onCreate()` or injected by `CallScreeningService` (S5-3) eagerly injects `WorkManager` (calling `WorkManager.getInstance(context)`), it will trigger WorkManager initialization and open `androidx.work.workdb`. Keep `WorkManager` out of `Application.onCreate()` and out of the call-screening graph. | https://dagger.dev/hilt/quick-start ; https://developer.android.com/develop/background-work/workmanager/advanced/custom-configuration ; `WorkManagerImpl` & `HiltWorkerFactory` (`androidx-main`) | **Documented** + **Source** + **Inferred** |

---

### 3. Selective disabling of `WorkManagerInitializer` in `AndroidManifest.xml`

- **Current repo state (`2026-12-09`):** `android/app/src/main/AndroidManifest.xml` declares `<manifest xmlns:android="http://schemas.android.com/apk/res/android">` (no `xmlns:tools` declaration yet) and has no `InitializationProvider` element.
- **OkHttp's initializer (`okhttp-android:5.5.1`):** Verified directly in the local Gradle cache (`okhttp.aar` `AndroidManifest.xml` and `okhttp-android-5.5.1-sources.jar` `PlatformInitializer.kt`):
  - `okhttp.aar` merges into `<application>`:
    ```xml
    <provider
        android:name="androidx.startup.InitializationProvider"
        android:authorities="${applicationId}.androidx-startup"
        android:exported="false"
        tools:node="merge">
        <meta-data
            android:name="okhttp3.internal.platform.PlatformInitializer"
            android:value="androidx.startup" />
    </provider>
    ```
  - `PlatformInitializer.create(context)` sets `PlatformRegistry.applicationContext = context` and returns `Platform.get()` (no network calls, no database access) (**Source**).
- **WorkManager's initializer (`work-runtime`):** `work-runtime`'s manifest merges `<meta-data android:name="androidx.work.WorkManagerInitializer" android:value="androidx.startup" />` into the same `androidx.startup.InitializationProvider` (**Source**, `work/work-runtime/src/main/AndroidManifest.xml`, `androidx-main`).
- **Required manifest edit:** Removing the entire `InitializationProvider` node (`tools:node="remove"` on `<provider>`) would strip `PlatformInitializer` as well (**Documented** / **Inferred**). Use `tools:node="merge"` on `<provider>` and `tools:node="remove"` **only** on the `WorkManagerInitializer` `<meta-data>` element, adding `xmlns:tools="http://schemas.android.com/tools"` to `<manifest>`:

```xml
<manifest xmlns:android="http://schemas.android.com/apk/res/android"
    xmlns:tools="http://schemas.android.com/tools">
    ...
    <application ...>
        ...
        <provider
            android:name="androidx.startup.InitializationProvider"
            android:authorities="${applicationId}.androidx-startup"
            android:exported="false"
            tools:node="merge">
            <meta-data
                android:name="androidx.work.WorkManagerInitializer"
                android:value="androidx.startup"
                tools:node="remove" />
        </provider>
    </application>
</manifest>
```

- Source: `https://developer.android.com/develop/background-work/workmanager/advanced/custom-configuration` ; `https://github.com/androidx/androidx/blob/androidx-main/work/work-runtime/src/main/AndroidManifest.xml` ; local cache `okhttp.aar` (`AndroidManifest.xml`) and `startup-runtime-1.2.0.aar` (`AndroidManifest.xml`) — **Documented** + **Source**.

---

### 4. Periodic sync, `Retry-After` delayed work, backup exclusion, Android 16/17, and Robolectric testing

#### 4a. Periodic sync (`PeriodicWorkRequest`, `KEEP`, `NetworkType.CONNECTED`)

| Item | Result | Source | Confidence |
|---|---|---|---|
| Minimum repeat & flex intervals | `PeriodicWorkRequest.MIN_PERIODIC_INTERVAL_MILLIS` = **`15 * 60 * 1000L`** (15 minutes); shorter values are clamped to 15 minutes. `PeriodicWorkRequest.MIN_PERIODIC_FLEX_MILLIS` = **`5 * 60 * 1000L`** (5 minutes) when an explicit `flexInterval` is supplied. | https://developer.android.com/reference/androidx/work/PeriodicWorkRequest.Builder | **Documented** |
| 1-hour periodic sync | `PeriodicWorkRequestBuilder<SyncWorker>(1, TimeUnit.HOURS)` with `.setConstraints(Constraints.Builder().setRequiredNetworkType(NetworkType.CONNECTED).build())` omits a separate flex interval (so flex equals the 1-hour period), running once per 1-hour window when connected, subject to Doze/Standby deferrals. | https://developer.android.com/reference/androidx/work/PeriodicWorkRequest.Builder | **Documented** |
| `ExistingPeriodicWorkPolicy.KEEP` vs `UPDATE` | `enqueueUniquePeriodicWork(name, ExistingPeriodicWorkPolicy.KEEP, request)` preserves an existing pending or running periodic work item and ignores the new enqueue (avoiding resetting the 1-hour timer when `MainActivity` or app startup calls it repeatedly). `UPDATE` (added in 2.8.0 to replace deprecated `REPLACE`) updates constraints/input data on the existing schedule without resetting lineage. | https://developer.android.com/develop/background-work/workmanager/how-to/manage-work | **Documented** |
| Compatibility with server rate limit | `GET /api/sync` rate limit is `10` requests/minute per user (`SYNC_THROTTLE_RATE`, `backend/docs/api-contract.md`). A 1-hour periodic interval (or even the 15-minute floor) stays well below `10/min`. | `backend/docs/api-contract.md` | **Documented** |

#### 4b. `429 Retry-After` delayed work (`OneTimeWorkRequest` + `setInitialDelay` vs `Result.retry()`)

| Item | Result | Source | Confidence |
|---|---|---|---|
| `Result.retry()` backoff limits | `Result.retry()` takes no duration argument; it reschedules the **same** `WorkRequest` using its static `BackoffPolicy` (`EXPONENTIAL` by default, or `LINEAR`) and initial delay (`DEFAULT_BACKOFF_DELAY_MILLIS = 30_000L` = 30 s), clamped between `WorkRequest.MIN_BACKOFF_MILLIS` (**`10 * 1000L`** = 10 seconds) and `WorkRequest.MAX_BACKOFF_MILLIS` (**`5 * 60 * 60 * 1000L`** = 5 hours), scaling per `runAttemptCount`. It cannot apply a dynamic runtime `Retry-After` header value from the server's `429` response. | https://developer.android.com/reference/androidx/work/WorkRequest.Builder ; https://developer.android.com/develop/background-work/workers/getting-started | **Documented** |
| `OneTimeWorkRequest` + `setInitialDelay` | `OneTimeWorkRequestBuilder<SyncWorker>().setInitialDelay(delaySeconds, TimeUnit.SECONDS).setConstraints(...).build()` enforces a **minimum** wait of `delaySeconds` before eligibility (never runs early, not doubled exponentially, and not clamped by `MIN_BACKOFF_MILLIS`). WorkManager guarantees it will not run *before* `delaySeconds`, though constraints and Doze/Standby can delay it *past* `delaySeconds`. | https://developer.android.com/reference/androidx/work/WorkRequest.Builder | **Documented** |
| Server `429` contract & parser | `backend/docs/api-contract.md` returns `429` with `Retry-After: 60` (`SYNC_REFUSED_RETRY_SECONDS`) and `code` `"sync_in_flight"` or `"sync_busy"`, or DRF throttle `429` with `Retry-After` in seconds (`detail` only). `ApiErrorParser.parseRateLimit` already extracts `retryAfterSeconds: Long?` (`>= 0`). Per C-12 and `api-contract.md`, **neither `429` is a sign-out** (keep token and cache; only `401` signs out). If `Retry-After` is missing/zero on a `429`, use a non-zero fallback delay (e.g., 60 s) so a worker does not immediately spin against the server. | `backend/docs/api-contract.md` ; `android/app/src/main/java/au/com/callready/data/remote/ApiErrorParser.kt` ; `docs/decisions/2026-11-30-C-12-phone-cache-and-outbox.md` | **Documented** + **Inferred** (fallback floor) |
| **Hazard:** `ExistingWorkPolicy.REPLACE` cancels running work | `ExistingWorkPolicy.REPLACE` cancels and deletes **any unfinished (pending or currently running)** work sharing that exact unique name before inserting the new request (**Documented**).<br>Consequences for S4-3 (**Inferred**):<br>1. Keep the one-time sync/retry unique name (e.g. `"sync_retry"`) **separate** from the periodic unique name (`"sync_periodic"`), so `REPLACE` never disrupts the 1-hour periodic schedule.<br>2. **Do not have a worker running under unique name `"X"` enqueue a replacement with `ExistingWorkPolicy.REPLACE` under the same unique name `"X"` while `doWork()` is still executing**, because `REPLACE` immediately cancels the running worker's own coroutine! Either enqueue the retry under a distinct unique name (e.g., `"sync_immediate"` vs `"sync_retry"`), return a retry/scheduled outcome for the caller (`SyncCoordinator`) to enqueue after completion, or verify cancellation boundaries carefully in tests. | https://developer.android.com/develop/background-work/workmanager/how-to/manage-work | **Documented** (`REPLACE` cancels running work) + **Inferred** + **Not established - must be tested** |

#### 4c. WorkManager internal storage and backup exclusion

| Item | Result | Source | Confidence |
|---|---|---|---|
| WorkManager SQLite database location | WorkManager's internal Room 2 database (`WorkDatabase`) is named **`androidx.work.workdb`**. Since issue `b/114808216`, `WorkDatabasePathHelper` stores `androidx.work.workdb` (plus `-wal` and `-shm`) inside `Context.getNoBackupFilesDir()` (`no_backup/`) and migrates any legacy copy from `databases/` on initialization. | `androidx.work.impl.WorkDatabasePathHelper` (`androidx-main`) | **Source** |
| Auto Backup / D2D effect on `noBackupFilesDir` | Files in `getNoBackupFilesDir()` are **always excluded** from Android Auto Backup and device-to-device transfer, even if not listed in XML rules. | https://developer.android.com/identity/data/autobackup (recorded in C-24, 2a/2b) | **Documented** |
| WorkManager `SharedPreferences` | `IdGenerator` (`androidx.work.util.id`) and `PreferenceUtils` (`androidx.work.util.preferences`) historically create preference files under `sharedpref` (newer versions also store entries in `WorkDatabase` via `PreferenceDao`). | `IdGenerator.java` & `PreferenceUtils` (`androidx-main`) | **Source** |
| Current CallReady backup configuration | `AndroidManifest.xml` sets `android:allowBackup="false"`, and both `android/app/src/main/res/xml/backup_rules.xml` (Android 10-11) and `android/app/src/main/res/xml/data_extraction_rules.xml` (`<cloud-backup>` and `<device-transfer>`, Android 12+) already have `<exclude domain="database" path="." />` and `<exclude domain="sharedpref" path="." />`. **No backup-rule changes are needed for WorkManager.** | `android/app/src/main/AndroidManifest.xml`, `backup_rules.xml`, `data_extraction_rules.xml` | **Documented** + **Inferred** |

#### 4d. Android 16 (API 36) and Android 17 (API 37) background restrictions

| Item | Result | Source | Confidence |
|---|---|---|---|
| Standard worker execution limit | Standard non-foreground WorkManager jobs have an execution window of roughly **10 minutes** per run before the system stops them (`WorkInfo.getStopReason()` returns `STOP_REASON_TIMEOUT` in WorkManager 2.9.0+). CallReady's sync uses a 60 s OkHttp read timeout (`C-24` ruling 7) followed by one local Room write transaction, far below 10 minutes unless a huge response stalls on slow data. | https://developer.android.com/develop/background-work/workers/getting-started ; https://developer.android.com/reference/androidx/work/WorkInfo | **Documented** |
| Doze mode | When stationary, unplugged, and screen-off, Doze defers standard WorkManager jobs (`JobScheduler`) and network access until periodic **Doze maintenance windows**, which grow progressively farther apart (up to hours). `setInitialDelay` and 1-hour periodic intervals are minimum floors, not exact timers, when Dozing. | https://developer.android.com/training/monitoring-device-state/doze-standby | **Documented** |
| App Standby Buckets (battery only; lifted on charger) | Regular job runtime quotas & network rules on battery:<br>- **Active:** up to 20 min / 60-min window, unrestricted network.<br>- **Working set:** up to 10 min / 4-hr window, unrestricted network.<br>- **Frequent:** up to 10 min / 12-hr window, unrestricted network.<br>- **Rare:** up to 10 min / 24-hr window, background network disabled.<br>- **Restricted:** 1 job / day up to 10 min, background network disabled. | https://developer.android.com/topic/performance/appstandby | **Documented** |
| Android 16 (API 36, all apps) | Adjusts regular and expedited job execution runtime quotas based on App Standby Buckets and app state (including jobs started while top/visible or concurrent with a foreground service once the app transitions away), affecting `WorkManager`, `JobScheduler`, and `DownloadManager`. Adds `JobScheduler.getPendingJobReasons()` / `getPendingJobReasonsHistory()`. | https://developer.android.com/about/versions/16/behavior-changes-all | **Documented** |
| Android 17 (API 37, `targetSdk = 37`) | 1. Adds `JobDebugInfo` APIs for debugging `JobScheduler` jobs.<br>2. Enforces **Strict App Memory Limits (Memory Limiter)** across all apps via Linux cgroups (`memory.high` soft reclaim at 90% of platform limit, `memory.max` hard process kill at 100%, reported in `ApplicationExitInfo` as `REASON_MEMORY_LIMITER` / `"MemoryLimiter:AnonSwap"`). **Hazard for CallReady:** Per `C-12`, a sync at account limits (~108.8 MB JSON floor, up to ~490 MB worst-case) is parsed whole in memory before the Room write transaction; on Android 17, a background sync worker holding decoded JSON + DTOs + entities simultaneously could approach per-app memory limits at extreme account sizes. | https://developer.android.com/about/versions/17/behavior-changes-all ; https://developer.android.com/about/versions/17/behavior-changes-17 ; `docs/decisions/2026-11-30-C-12-phone-cache-and-outbox.md` | **Documented** (Android 17 features) + **Inferred** (sync memory interaction) |

#### 4e. Robolectric unit testing with `androidx.work:work-testing`

| Item | Result | Source | Confidence |
|---|---|---|---|
| Gradle setup for JVM Robolectric tests | Add `testImplementation(libs.androidx.work.testing)` (`androidx.work:work-testing:2.12.0`) alongside `robolectric` and `androidx.test.core`. `android/app/build.gradle.kts` already sets `testOptions.unitTests.isIncludeAndroidResources = true` and `--enable-native-access=ALL-UNNAMED`. | https://robolectric.org/getting-started/ ; `android/app/build.gradle.kts` | **Documented** |
| Testing `CoroutineWorker` logic (`TestListenableWorkerBuilder`) | Use `TestListenableWorkerBuilder<SyncWorker>(context).setWorkerFactory(factory).build()` and call `worker.doWork()` inside `runBlocking` or `runTest`. Does **not** require `WorkManagerTestInitHelper`, `WorkDatabase`, or `TestDriver`. Executes `CoroutineWorker` on `Dispatchers.Default` by default unless configured. | https://developer.android.com/develop/background-work/workers/testing-workers ; https://developer.android.com/reference/androidx/work/testing/TestListenableWorkerBuilder | **Documented** |
| Testing scheduling, `Retry-After` initial delay, unique work & constraints (`WorkManagerTestInitHelper` + `TestDriver`) | Call `WorkManagerTestInitHelper.initializeTestWorkManager(context, config)` in `@Before` (using `Configuration.Builder().setExecutor(SynchronousExecutor()).setWorkerFactory(...).build()`) and `WorkManagerTestInitHelper.closeWorkDatabase()` in `@After` to avoid SQLite/CloseGuard leaks between tests. Retrieve `WorkManagerTestInitHelper.getTestDriver(context)` and call `setInitialDelayMet(id)`, `setPeriodDelayMet(id)`, and `setAllConstraintsMet(id)`. | https://developer.android.com/reference/androidx/work/testing/WorkManagerTestInitHelper ; https://developer.android.com/develop/background-work/workers/integration-testing ; https://developer.android.com/develop/background-work/workmanager/how-to/testing/integration-tests | **Documented** |
| **CallReady Robolectric caveat** | Existing Robolectric tests (e.g. `DatabaseModuleTest`) run with manifest `CallReadyApplication` (which implements `Configuration.Provider`, while `WorkManagerInitializer` is disabled). Any test that touches code calling `WorkManager.getInstance(context)` *before* `WorkManagerTestInitHelper.initializeTestWorkManager(...)` runs will initialize real `WorkManagerImpl` instead of test mode (no `TestDriver`, non-synchronous executor). Always call `WorkManagerTestInitHelper.initializeTestWorkManager(...)` in `@Before` before resolving schedulers/repositories that call `WorkManager.getInstance(context)`, and call `closeWorkDatabase()` in `@After`. Whether `CoroutineWorker` under `WorkManagerTestInitHelper` with `SynchronousExecutor` also needs `setTaskExecutor(SynchronousExecutor())` or explicit `ListenableFuture`/dispatcher waiting under Robolectric 4.18.1 + SDK 37 must be verified in S4-3 tests. | `android/app/src/test/java/au/com/callready/di/DatabaseModuleTest.kt` ; `WorkManagerTestInitHelper` | **Inferred** + **Not established - must be tested** |

---

## Summary of open items for S4-3 build & test

1. **First Gradle build (`assembleDebug` / `testDebugUnitTest`):** Confirm `androidx.work:work-runtime-ktx:2.12.0`, `androidx.work:work-testing:2.12.0`, `androidx.hilt:hilt-work:1.4.0`, and `ksp("androidx.hilt:hilt-compiler:1.4.0")` resolve cleanly and compile without a Kotlin `2.4.x` metadata mismatch against `kotlin = "2.2.10"`.
2. **Merged manifest check:** Inspect the merged `AndroidManifest.xml` (or APK manifest via `aapt2` / merged manifest output) to confirm `PlatformInitializer` remains registered inside `androidx.startup.InitializationProvider` while `WorkManagerInitializer` is removed.
3. **Robolectric + `WorkManagerTestInitHelper` + `CoroutineWorker`:** Confirm test isolation (`initializeTestWorkManager` / `closeWorkDatabase`) alongside `CallReadyApplication` (`Configuration.Provider`) and `HiltWorkerFactory`, and verify `ExistingWorkPolicy.REPLACE` self-cancellation avoidance for `429 Retry-After` retries.
4. **Device check (on Benjamin's Android 16 phone):** Verify `CallScreeningService` cold process start does not initialize WorkManager (`androidx.work.workdb`), and test periodic + `429 Retry-After` rescheduling against `callready-hosted` over `adb reverse tcp:8443 tcp:8443`.

---

## Sources

Every source was consulted on 2026-12-09. Official `developer.android.com` pages checked via `search_web` do not expose raw Markdown "Last updated" headers in search summaries; release dates/versions from release notes and Maven metadata are given below.

- WorkManager Release Notes (`2.9.0`, `2.10.0`, `2.11.0`, `2.11.2` 2026-03-25, `2.12.0` 2026-09-23): https://developer.android.com/jetpack/androidx/releases/work
- AndroidX Hilt Release Notes (`1.4.0` 2026-07-01): https://developer.android.com/jetpack/androidx/releases/hilt
- Hilt and Jetpack integrations (WorkManager / `HiltWorkerFactory` / `@HiltWorker`): https://developer.android.com/training/dependency-injection/hilt-jetpack
- Dagger Hilt docs (`@HiltAndroidApp` injection timing): https://dagger.dev/hilt/quick-start
- Custom WorkManager configuration and on-demand initialization (`Configuration.Provider`, selective `WorkManagerInitializer` removal): https://developer.android.com/develop/background-work/workmanager/advanced/custom-configuration
- Manage work (`ExistingWorkPolicy.REPLACE`, `APPEND`, `APPEND_OR_REPLACE`, `ExistingPeriodicWorkPolicy.KEEP`, `UPDATE`): https://developer.android.com/develop/background-work/workmanager/how-to/manage-work
- Getting started with WorkManager: https://developer.android.com/develop/background-work/workers/getting-started
- `PeriodicWorkRequest.Builder` reference (`MIN_PERIODIC_INTERVAL_MILLIS`, `MIN_PERIODIC_FLEX_MILLIS`): https://developer.android.com/reference/androidx/work/PeriodicWorkRequest.Builder
- `WorkRequest.Builder` reference (`setInitialDelay`, `MIN_BACKOFF_MILLIS`, `MAX_BACKOFF_MILLIS`): https://developer.android.com/reference/androidx/work/WorkRequest.Builder
- `WorkInfo` reference (`getStopReason()`): https://developer.android.com/reference/androidx/work/WorkInfo
- Testing WorkManager (`WorkManagerTestInitHelper`, `TestDriver`, `TestListenableWorkerBuilder`, `SynchronousExecutor`): https://developer.android.com/develop/background-work/workers/testing-workers ; https://developer.android.com/develop/background-work/workers/integration-testing ; https://developer.android.com/develop/background-work/workmanager/how-to/testing/integration-tests ; https://developer.android.com/reference/androidx/work/testing/WorkManagerTestInitHelper ; https://developer.android.com/reference/androidx/work/testing/TestListenableWorkerBuilder
- Robolectric getting started: https://robolectric.org/getting-started/
- Migrate from Room 2.x to Room 3.0 (`androidx.room` vs `androidx.room3` coexistence with WorkManager): https://developer.android.com/training/data-storage/room/migrate-room-3
- Auto Backup (`getNoBackupFilesDir()`): https://developer.android.com/identity/data/autobackup
- Doze and App Standby: https://developer.android.com/training/monitoring-device-state/doze-standby
- App Standby Buckets: https://developer.android.com/topic/performance/appstandby
- Android 16 behavior changes (all apps — JobScheduler quota optimizations): https://developer.android.com/about/versions/16/behavior-changes-all
- Android 17 behavior changes (all apps & targeting 17 — `JobDebugInfo`, Strict App Memory Limits / `MemoryLimiter`): https://developer.android.com/about/versions/17/behavior-changes-all ; https://developer.android.com/about/versions/17/behavior-changes-17
- Google Maven metadata & Maven Repository listings (`2.12.0`, `kotlin-stdlib:2.1.20`, `room-runtime`): https://dl.google.com/dl/android/maven2/androidx/work/work-runtime-ktx/maven-metadata.xml ; https://dl.google.com/dl/android/maven2/androidx/work/work-runtime/2.12.0/work-runtime-2.12.0.pom ; https://mvnrepository.com/artifact/androidx.work/work-runtime/2.12.0 ; https://mvnrepository.com/artifact/androidx.work/work-runtime-ktx/2.12.0 ; https://mvnrepository.com/artifact/androidx.work/work-testing
- AndroidX / AOSP source (`androidx-main`): `work/work-runtime/src/main/AndroidManifest.xml` (https://github.com/androidx/androidx/blob/androidx-main/work/work-runtime/src/main/AndroidManifest.xml), `IdGenerator.java` (https://android.googlesource.com/platform/frameworks/support/+/androidx-main/work/work-runtime/src/main/java/androidx/work/impl/utils/IdGenerator.java), `WorkDatabasePathHelper`, `PreferenceUtils`, `WorkManagerImpl`, `HiltWorkerFactory`
- Local Gradle cache (`%USERPROFILE%\.gradle\caches\modules-2\files-2.1\`): `okhttp-android-5.5.1` (`okhttp.aar` `AndroidManifest.xml`, `okhttp-android-5.5.1-sources.jar` `PlatformInitializer.kt`), `startup-runtime-1.2.0` (`AndroidManifest.xml`), `hilt-lifecycle-viewmodel-1.4.0.module`, `hilt-lifecycle-viewmodel-compose-1.4.0.module`, `room3-runtime-3.0.3.module`, `sqlite-2.7.1.module`, `sqlite-framework-android-2.7.1-sources.jar`.

---

## Outcome after S4-3 build (2026-12-13)

1. **Dependencies and Kotlin 2.2.10 build:** Added `work = "2.12.0"` (`androidx.work:work-runtime-ktx` and `androidx.work:work-testing`) and `androidx.hilt:hilt-work` + `ksp("androidx.hilt:hilt-compiler:1.4.0")` via existing `androidxHilt = "1.4.0"` in `android/gradle/libs.versions.toml` and `android/app/build.gradle.kts`, leaving `kotlin = "2.2.10"` and `kotlinxSerialization = "1.9.0"` unchanged. Local Gradle cache metadata confirms `work-runtime-2.12.0` declares `kotlin-stdlib:2.1.20` and `androidx.room:room-runtime:2.7.0`, and `hilt-work:1.4.0` declares `kotlin-stdlib:2.2.20` and `hilt-android:2.59`. `.\gradlew.bat clean assembleDebug --console=plain` succeeded (`BUILD SUCCESSFUL`).
2. **Merged manifest:** Verified in `android/app/build/intermediates/merged_manifests/debug/processDebugManifest/AndroidManifest.xml` and `BackupAndNetworkConfigTest` that `android.permission.INTERNET` and `androidx.startup.InitializationProvider` with `okhttp3.internal.platform.PlatformInitializer` stay present while `androidx.work.WorkManagerInitializer` is removed via `tools:node="remove"`. `:app:mergeDebugUnitTestManifest` prints a benign warning because the main merge strips `WorkManagerInitializer` before the unit-test manifest merge runs; `.\gradlew.bat lint --console=plain` reported 0 errors (`21` warnings: `RedundantLabel: 1`, `AndroidGradlePluginVersion: 1`, `GradleDependency: 5`, `NewerVersionAvailable: 7`, `UnusedResources: 7`).
3. **Robolectric + `WorkManagerTestInitHelper` + `429` retry self-cancellation:** `.\gradlew.bat testDebugUnitTest --console=plain` passed (`49` suites, `510` tests, `0` failures, `0` errors, `0` skipped), including `SyncWorkerAndSchedulerTest`. Alternating `WorkManagerSyncScheduler` delayed retry enqueue names between `RETRY_SYNC_WORK_NAME` (`"callready_sync_retry"`) and `RETRY_SYNC_ALT_WORK_NAME` (`"callready_sync_retry_next"`), and delegating all retry scheduling and counterpart cancellation to `SyncCoordinator` under `scheduleMutex` with coalesced `highestRetryAttempt` tracking, avoids `ExistingWorkPolicy.REPLACE` self-cancellation on `429 Retry-After` retries even when foreground sync overlaps a running retry worker.
4. **Remaining manual check on device:** Item 4 above (confirming on Benjamin's Android 16 phone over `adb reverse tcp:8443 tcp:8443` that `CallScreeningService` cold start does not initialize WorkManager and exercising periodic/`429` retries against `callready-hosted`) stays open for manual testing on the physical device.
