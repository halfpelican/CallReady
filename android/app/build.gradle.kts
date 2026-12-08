plugins {
    alias(libs.plugins.android.application)
    alias(libs.plugins.kotlin.compose)
    alias(libs.plugins.kotlin.serialization)
    alias(libs.plugins.ksp)
    alias(libs.plugins.hilt)
    alias(libs.plugins.androidx.room3)
}

/**
 * Copies the demo set's `.json` and `.txt` files from the repo's top-level `demo-data/` into
 * [outputDir]`/demo-data/`, which AGP registers as a generated assets directory. The app then reads
 * them as `assets/demo-data/...`. `demo-data/` stays the only copy in git; the README is not bundled.
 */
abstract class BundleDemoDataAssets : DefaultTask() {
    @get:InputDirectory
    @get:PathSensitive(PathSensitivity.RELATIVE)
    abstract val demoDataDir: DirectoryProperty

    @get:OutputDirectory
    abstract val outputDir: DirectoryProperty

    @get:Inject
    abstract val fileSystem: FileSystemOperations

    @TaskAction
    fun bundle() {
        fileSystem.sync {
            from(demoDataDir) {
                include("**/*.json", "**/*.txt")
            }
            into(outputDir.dir("demo-data"))
        }
    }
}

/**
 * Hands the raw `demo-data/` directory to the unit tests (system property `callready.demoDataDir`)
 * for the guard test that scans every file, and declares it as a test input so that editing a demo
 * file re-runs the tests.
 */
class DemoDataDirectoryArgument(
    @get:InputDirectory
    @get:PathSensitive(PathSensitivity.RELATIVE)
    val directory: File,
) : CommandLineArgumentProvider {
    override fun asArguments(): Iterable<String> = listOf("-Dcallready.demoDataDir=${directory.absolutePath}")
}

/**
 * Hands the repo's `shared/phone-number-cases.json` to the unit tests (system property
 * `callready.phoneNumberCases`), and declares it as a test input so that editing a case re-runs
 * them. The server's suite reads the same file (C-12, "Phone numbers are compared as exact text").
 */
class PhoneNumberCasesArgument(
    @get:InputFile
    @get:PathSensitive(PathSensitivity.RELATIVE)
    val file: File,
) : CommandLineArgumentProvider {
    override fun asArguments(): Iterable<String> = listOf("-Dcallready.phoneNumberCases=${file.absolutePath}")
}

// The synthetic demo set. It lives once, at the repo root, so the server's demo corpus (S2-6) reads
// the same files as the app.
val demoDataSourceDir: Directory = layout.projectDirectory.dir("../../demo-data")

// The number cases both normalisers are held to. Read by the tests only, never bundled.
val phoneNumberCasesFile: RegularFile = layout.projectDirectory.file("../../shared/phone-number-cases.json")

// Backend base URL baked into BuildConfig. The default is a reserved, unresolvable
// placeholder (.invalid, RFC 2606), not a real endpoint. Override per machine with
// -Pcallready.backendBaseUrl=... or in ~/.gradle/gradle.properties (never commit a real URL
// together with credentials). Retrofit requires the value to end with "/".
val backendBaseUrl: String = providers.gradleProperty("callready.backendBaseUrl")
    .getOrElse("https://backend.invalid/")
require(backendBaseUrl.endsWith("/")) { "callready.backendBaseUrl must end with '/'" }

android {
    namespace = "au.com.callready"
    compileSdk {
        version = release(37)
    }

    defaultConfig {
        applicationId = "au.com.callready"
        minSdk = 29
        targetSdk = 37
        versionCode = 1
        versionName = "1.0"

        testInstrumentationRunner = "androidx.test.runner.AndroidJUnitRunner"

        buildConfigField("String", "BACKEND_BASE_URL", "\"$backendBaseUrl\"")
    }

    buildTypes {
        release {
            optimization {
                enable = false
            }
        }
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    buildFeatures {
        compose = true
        buildConfig = true
    }
    testOptions {
        unitTests {
            // Robolectric needs merged resources and the manifest on the unit-test classpath.
            isIncludeAndroidResources = true
            all {
                // Robolectric loads its native SQLite/graphics runtime with System.load. JDK 24+
                // warns about that (and will later block it) unless native access is granted.
                it.jvmArgs("--enable-native-access=ALL-UNNAMED")
                it.jvmArgumentProviders.add(DemoDataDirectoryArgument(demoDataSourceDir.asFile))
                it.jvmArgumentProviders.add(PhoneNumberCasesArgument(phoneNumberCasesFile.asFile))
            }
        }
    }
}

androidComponents {
    onVariants { variant ->
        val bundleDemoData = tasks.register<BundleDemoDataAssets>(
            "bundle${variant.name.replaceFirstChar { it.uppercaseChar() }}DemoDataAssets",
        ) {
            demoDataDir.set(demoDataSourceDir)
        }
        // Every variant, release included: demo mode must work on a fresh install (SPEC section 9).
        variant.sources.assets?.addGeneratedSourceDirectory(bundleDemoData, BundleDemoDataAssets::outputDir)
    }
}

room3 {
    // Exported schemas are committed so migrations can be written and tested: the outbox's in
    // S6-4b, and every table's once v0.1 is tagged.
    schemaDirectory("$projectDir/schemas")
}

dependencies {
    implementation(platform(libs.androidx.compose.bom))
    implementation(libs.androidx.activity.compose)
    implementation(libs.androidx.compose.material3)
    implementation(libs.androidx.compose.ui)
    implementation(libs.androidx.compose.ui.graphics)
    implementation(libs.androidx.compose.ui.tooling.preview)
    implementation(libs.androidx.core.ktx)
    implementation(libs.androidx.lifecycle.runtime.ktx)
    implementation(libs.androidx.lifecycle.runtime.compose)
    implementation(libs.androidx.lifecycle.viewmodel.compose)

    // Coroutines
    implementation(platform(libs.kotlinx.coroutines.bom))
    implementation(libs.kotlinx.coroutines.android)

    // Hilt (annotation processing through KSP; kapt is not supported with built-in Kotlin)
    implementation(libs.hilt.android)
    ksp(libs.hilt.compiler)
    implementation(libs.androidx.hilt.lifecycle.viewmodel.compose)

    // Room 3 (entities, DAOs and the database class arrive in S1-2)
    implementation(libs.androidx.room3.runtime)
    implementation(libs.androidx.sqlite.framework)
    ksp(libs.androidx.room3.compiler)

    // Networking
    implementation(libs.retrofit)
    implementation(libs.retrofit.converter.kotlinx.serialization)
    implementation(libs.okhttp)
    implementation(libs.kotlinx.serialization.json)

    // Phone-number parsing and E.164 formatting. Plain-JVM library: metadata is read from
    // classpath resources, so the normaliser needs no Context and is tested without Robolectric.
    implementation(libs.libphonenumber)

    testImplementation(libs.junit)
    testImplementation(libs.kotlinx.coroutines.test)
    testImplementation(libs.turbine)
    testImplementation(libs.okhttp.mockwebserver3)
    testImplementation(libs.robolectric)
    testImplementation(libs.androidx.test.core)
    testImplementation(libs.androidx.junit)

    androidTestImplementation(platform(libs.androidx.compose.bom))
    androidTestImplementation(libs.androidx.compose.ui.test.junit4)
    androidTestImplementation(libs.androidx.espresso.core)
    androidTestImplementation(libs.androidx.junit)
    debugImplementation(libs.androidx.compose.ui.test.manifest)
    debugImplementation(libs.androidx.compose.ui.tooling)
}
