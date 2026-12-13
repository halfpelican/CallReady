package au.com.callready.data.auth

import android.content.Context
import androidx.test.core.app.ApplicationProvider
import androidx.test.ext.junit.runners.AndroidJUnit4
import au.com.callready.data.local.CacheWriteCoordinator
import au.com.callready.data.local.RoomWriteTransactionRunner
import au.com.callready.data.local.WriteTransactionRunner
import au.com.callready.data.remote.ApiErrorParser
import au.com.callready.data.remote.CallReadyApi
import au.com.callready.data.remote.CallReadyRequestInterceptor
import au.com.callready.data.sync.SyncSessionLifecycle
import au.com.callready.di.NetworkModule
import au.com.callready.testing.InMemoryDatabaseRule
import au.com.callready.testing.TestData
import au.com.callready.testing.dump
import au.com.callready.testing.insertSyncedGraph
import java.io.File
import java.net.InetAddress
import java.security.KeyStore
import java.security.ProviderException
import java.security.SecureRandom
import java.time.Instant
import kotlinx.coroutines.flow.first
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.spec.GCMParameterSpec
import javax.net.ssl.KeyManagerFactory
import javax.net.ssl.SSLContext
import javax.net.ssl.TrustManagerFactory
import javax.net.ssl.X509TrustManager
import kotlinx.coroutines.test.StandardTestDispatcher
import kotlinx.coroutines.test.TestScope
import kotlinx.coroutines.test.runTest
import mockwebserver3.MockResponse
import mockwebserver3.MockWebServer
import okhttp3.HttpUrl.Companion.toHttpUrl
import okhttp3.OkHttpClient
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import org.junit.runner.RunWith

/**
 * Integration tests for [DefaultAuthRepository] covering token sign-in contract responses, encrypted
 * token persistence, single-transaction sign-out (online and offline), 401 token rejection, and
 * corrupted token recovery against an in-memory Room database and an HTTPS [MockWebServer].
 */
@RunWith(AndroidJUnit4::class)
class AuthRepositoryTest {

    @get:Rule
    val dbRule = InMemoryDatabaseRule()

    @get:Rule
    val tempFolder = TemporaryFolder()

    private val context: Context = ApplicationProvider.getApplicationContext()
    private val tokenFile = File(context.noBackupFilesDir, FileDeviceTokenStore.FILE_NAME)
    private val json = NetworkModule.provideJson()

    private lateinit var server: MockWebServer
    private lateinit var serverSslContext: SSLContext
    private lateinit var clientSslContext: SSLContext
    private lateinit var clientTrustManager: X509TrustManager

    private class SoftwareAesGcmTokenCipher : TokenCipher {
        private val key = KeyGenerator.getInstance("AES").apply { init(256) }.generateKey()
        private val random = SecureRandom()

        override fun encrypt(plaintext: ByteArray, associatedData: ByteArray): EncryptedPayload {
            val iv = ByteArray(12).also { random.nextBytes(it) }
            val cipher = Cipher.getInstance("AES/GCM/NoPadding")
            cipher.init(Cipher.ENCRYPT_MODE, key, GCMParameterSpec(128, iv))
            cipher.updateAAD(associatedData)
            return EncryptedPayload(iv = iv, ciphertext = cipher.doFinal(plaintext))
        }

        override fun decrypt(payload: EncryptedPayload, associatedData: ByteArray): ByteArray {
            val cipher = Cipher.getInstance("AES/GCM/NoPadding")
            cipher.init(Cipher.DECRYPT_MODE, key, GCMParameterSpec(128, payload.iv))
            cipher.updateAAD(associatedData)
            return cipher.doFinal(payload.ciphertext)
        }
    }

    @Before
    fun setUp() {
        createHttpsContexts()
        server = MockWebServer().apply {
            useHttps(serverSslContext.socketFactory)
            start(InetAddress.getByName("localhost"), 0)
        }
    }

    @After
    fun tearDown() {
        server.close()
        tokenFile.delete()
    }

    @Test
    fun `refreshFromStorage emits SignedOut when absent and SignedIn when stored`() = runTest {
        val harness = createHarness()
        harness.repository.refreshFromStorage()
        assertEquals(AuthState.SignedOut(null), harness.repository.authState.value)

        val session = StoredDeviceSession(
            token = "synthetic-stored-token",
            deviceId = "device-uuid-1",
            deviceName = "Pixel 8",
        )
        harness.tokenStore.write(session)
        harness.repository.refreshFromStorage()

        assertEquals(
            AuthState.SignedIn(deviceId = "device-uuid-1", deviceName = "Pixel 8"),
            harness.repository.authState.value,
        )
    }

    @Test
    fun `unreadable token sets UnreadableToken, deletes token file, and preserves cache and outbox`() = runTest {
        val synced = dbRule.database.insertSyncedGraph()
        val demo = TestData.application(isDemo = true).also { dbRule.database.applicationDao().insert(it) }
        val beforeDump = dbRule.database.dump()
        tokenFile.writeBytes(byteArrayOf(99, 1, 2, 3))

        val harness = createHarness()
        harness.repository.refreshFromStorage()

        assertEquals(AuthState.SignedOut(SignOutReason.UnreadableToken), harness.repository.authState.value)
        assertFalse(tokenFile.exists())
        assertEquals(beforeDump, dbRule.database.dump())
        assertNotNull(dbRule.database.applicationDao().getById(synced.applicationId))
        assertNotNull(dbRule.database.applicationDao().getById(demo.id))
        assertNotNull(dbRule.database.callLogDao().getById(synced.callLogId))
    }

    @Test
    fun `signIn trims email and deviceName, preserves password whitespace, stores encrypted token`() = runTest {
        server.enqueue(
            jsonResponse(
                code = 201,
                body = """
                {
                  "token": "synthetic-device-token-1234567890",
                  "device": {
                    "id": "device-uuid-2",
                    "name": "Pixel 8",
                    "created_at": "2026-12-08T09:00:00+11:00"
                  }
                }
                """.trimIndent(),
            ),
        )
        val harness = createHarness()

        val result = harness.repository.signIn(
            email = "  applicant@example.com  ",
            password = "  pass word  ",
            deviceName = "  Pixel 8  ",
        )

        assertEquals(SignInResult.Success("device-uuid-2", "Pixel 8"), result)
        assertEquals(AuthState.SignedIn("device-uuid-2", "Pixel 8"), harness.repository.authState.value)
        val recordedBody = server.takeRequest().body!!.utf8()
        assertTrue(recordedBody.contains("\"email\":\"applicant@example.com\""))
        assertTrue(recordedBody.contains("\"password\":\"  pass word  \""))
        assertTrue(recordedBody.contains("\"device_name\":\"Pixel 8\""))
        assertEquals(
            TokenReadResult.Present(StoredDeviceSession("synthetic-device-token-1234567890", "device-uuid-2", "Pixel 8")),
            harness.tokenStore.read(),
        )
    }

    @Test
    fun `signIn maps all contract failures without storing a token`() = runTest {
        val harness = createHarness()

        // 400 validation errors
        server.enqueue(
            jsonResponse(
                400,
                """{"email":["Enter a valid email address."],"device_name":["Blank."],"non_field_errors":["General issue."]}""",
            ),
        )
        assertEquals(
            SignInResult.ValidationError(
                emailErrors = listOf("Enter a valid email address."),
                passwordErrors = emptyList(),
                deviceNameErrors = listOf("Blank."),
                generalError = "General issue.",
            ),
            harness.repository.signIn("bad", "pw", ""),
        )

        // 400 empty JSON {} falls back to UnexpectedServerError(400)
        server.enqueue(jsonResponse(400, """{}"""))
        assertEquals(
            SignInResult.UnexpectedServerError(400),
            harness.repository.signIn("a@example.com", "pw", "Phone"),
        )

        // 400 plain-text non-JSON falls back to UnexpectedServerError(400)
        server.enqueue(
            MockResponse.Builder()
                .code(400)
                .addHeader("Content-Type", "text/plain")
                .body("Bad Request")
                .build(),
        )
        assertEquals(
            SignInResult.UnexpectedServerError(400),
            harness.repository.signIn("a@example.com", "pw", "Phone"),
        )

        // ProviderException during encrypted token save maps to StorageError
        val storageFailHarness = createHarness(
            tokenCipher = object : TokenCipher {
                override fun encrypt(plaintext: ByteArray, associatedData: ByteArray) =
                    throw ProviderException("synthetic keystore encrypt failure")

                override fun decrypt(payload: EncryptedPayload, associatedData: ByteArray) =
                    throw ProviderException("synthetic keystore decrypt failure")
            },
        )
        server.enqueue(
            jsonResponse(
                201,
                """{"token":"synthetic-tok","device":{"id":"dev-9","name":"Pixel 8","created_at":"2026-12-08T09:00:00+11:00"}}""",
            ),
        )
        assertEquals(
            SignInResult.StorageError,
            storageFailHarness.repository.signIn("a@example.com", "pw", "Pixel 8"),
        )
        assertTrue(storageFailHarness.repository.authState.value !is AuthState.SignedIn)

        // 401 invalid credentials
        server.enqueue(jsonResponse(401, """{"detail":"Invalid email or password."}"""))
        assertEquals(SignInResult.InvalidCredentials, harness.repository.signIn("a@example.com", "pw", "Phone"))

        // 403 account_locked with retry_after
        server.enqueue(jsonResponse(403, """{"detail":"Locked.","code":"account_locked","retry_after":812}"""))
        assertEquals(SignInResult.AccountLocked(812), harness.repository.signIn("a@example.com", "pw", "Phone"))

        // 403 without account_locked code must NOT match English detail text
        server.enqueue(jsonResponse(403, """{"detail":"This account is locked.","code":"other_reason"}"""))
        assertEquals(SignInResult.UnexpectedServerError(403), harness.repository.signIn("a@example.com", "pw", "Phone"))

        // 409 too_many_devices
        server.enqueue(jsonResponse(409, """{"detail":"Too many.","code":"too_many_devices"}"""))
        assertEquals(SignInResult.TooManyDevices, harness.repository.signIn("a@example.com", "pw", "Phone"))

        // 429 rate limited with Retry-After header
        server.enqueue(
            MockResponse.Builder()
                .code(429)
                .addHeader("Retry-After", "45")
                .addHeader("Content-Type", "application/json")
                .body("""{"detail":"Request was throttled."}""")
                .build(),
        )
        assertEquals(SignInResult.RateLimited(45), harness.repository.signIn("a@example.com", "pw", "Phone"))

        // 302 redirect rejected
        server.enqueue(MockResponse.Builder().code(302).addHeader("Location", "http://localhost:8443/").build())
        assertEquals(SignInResult.RedirectNotAllowed, harness.repository.signIn("a@example.com", "pw", "Phone"))

        // 502 server error
        server.enqueue(MockResponse.Builder().code(502).build())
        assertEquals(SignInResult.UnexpectedServerError(502), harness.repository.signIn("a@example.com", "pw", "Phone"))

        // Untrusted TLS certificate
        val untrustedHarness = createHarness(trustTestCert = false)
        assertEquals(SignInResult.TlsError, untrustedHarness.repository.signIn("a@example.com", "pw", "Phone"))

        // Unconfigured placeholder host
        val unconfiguredHarness = createHarness(baseUrlOverride = "https://backend.invalid/")
        assertEquals(SignInResult.ServerNotConfigured, unconfiguredHarness.repository.signIn("a@example.com", "pw", "Phone"))

        // Network failure after server closed
        server.close()
        assertEquals(SignInResult.NetworkError, harness.repository.signIn("a@example.com", "pw", "Phone"))

        assertFalse(tokenFile.exists())
    }

    @Test
    fun `online signOut calls revoke, clears token, deletes synced rows and syncState, preserves demo and outbox`() = runTest {
        val synced = dbRule.database.insertSyncedGraph()
        val demo = TestData.application(isDemo = true).also { dbRule.database.applicationDao().insert(it) }

        val harness = createHarness()
        harness.tokenStore.write(StoredDeviceSession("synthetic-signout-token", "dev-1", "Pixel 8"))
        harness.repository.refreshFromStorage()

        server.enqueue(MockResponse.Builder().code(204).build())

        harness.repository.signOut()

        val revokeRequest = server.takeRequest()
        assertEquals("/api/auth/device-token/revoke", revokeRequest.url.encodedPath)
        assertEquals("Bearer synthetic-signout-token", revokeRequest.headers["Authorization"])

        assertEquals(AuthState.SignedOut(SignOutReason.SignedOutByUser), harness.repository.authState.value)
        assertEquals(1, harness.syncLifecycle.onSignedOutCalls)
        assertFalse(tokenFile.exists())
        assertNull(dbRule.database.applicationDao().getById(synced.applicationId))
        assertNull(dbRule.database.contactDao().getById(synced.contactId))
        assertNull(dbRule.database.syncStateDao().get())
        // Preserved: demo rows and outbox notes.
        assertNotNull(dbRule.database.applicationDao().getById(demo.id))
        assertNotNull(dbRule.database.callLogDao().getById(synced.callLogId))
        assertNotNull(dbRule.database.callLogDao().getById(synced.unlinkedCallLogId))
    }

    @Test
    fun `offline signOut still clears local token, synced cache and syncState, keeping demo and outbox`() = runTest {
        val synced = dbRule.database.insertSyncedGraph()
        val demo = TestData.application(isDemo = true).also { dbRule.database.applicationDao().insert(it) }

        val harness = createHarness()
        harness.tokenStore.write(StoredDeviceSession("synthetic-offline-token", "dev-1", "Pixel 8"))
        harness.repository.refreshFromStorage()
        server.close()

        harness.repository.signOut()

        assertEquals(AuthState.SignedOut(SignOutReason.SignedOutByUser), harness.repository.authState.value)
        assertEquals(1, harness.syncLifecycle.onSignedOutCalls)
        assertFalse(tokenFile.exists())
        assertNull(dbRule.database.applicationDao().getById(synced.applicationId))
        assertNull(dbRule.database.syncStateDao().get())
        assertNotNull(dbRule.database.applicationDao().getById(demo.id))
        assertNotNull(dbRule.database.callLogDao().getById(synced.callLogId))
        assertNotNull(dbRule.database.callLogDao().getById(synced.unlinkedCallLogId))
    }

    @Test
    fun `401 on sync signs out with TokenRejected and keeps synced cache and outbox untouched`() = runTest {
        val synced = dbRule.database.insertSyncedGraph()
        val beforeDump = dbRule.database.dump()

        val harness = createHarness()
        harness.tokenStore.write(StoredDeviceSession("synthetic-revoked-token", "dev-1", "Pixel 8"))
        harness.repository.refreshFromStorage()
        server.enqueue(MockResponse.Builder().code(401).addHeader("WWW-Authenticate", "Bearer").build())

        val syncResponse = harness.api.sync()

        assertEquals(401, syncResponse.code())
        assertEquals(1, server.requestCount)
        assertEquals(AuthState.SignedOut(SignOutReason.TokenRejected), harness.repository.authState.value)
        assertFalse(tokenFile.exists())
        assertEquals(beforeDump, dbRule.database.dump())
        assertNotNull(dbRule.database.applicationDao().getById(synced.applicationId))
        assertNotNull(dbRule.database.callLogDao().getById(synced.callLogId))
    }

    @Test
    fun `stale token rejection does not remove a newer signed-in session`() = runTest {
        val harness = createHarness()
        val newerSession = StoredDeviceSession("synthetic-newer-token", "dev-2", "Pixel 9")
        harness.tokenStore.write(newerSession)
        harness.repository.refreshFromStorage()

        harness.repository.onTokenRejected("synthetic-older-token")

        assertEquals(AuthState.SignedIn("dev-2", "Pixel 9"), harness.repository.authState.value)
        assertEquals(TokenReadResult.Present(newerSession), harness.tokenStore.read())
    }

    @Test
    fun `observeUnsentNoteCount and observeLastSyncedAt reflect database state`() = runTest {
        val harness = createHarness()
        assertEquals(0, harness.repository.observeUnsentNoteCount().first())
        assertNull(harness.repository.observeLastSyncedAt().first())

        val syncedAt = Instant.parse("2026-12-08T09:00:00Z")
        dbRule.database.callLogDao().insert(TestData.callLog())
        dbRule.database.syncStateDao().upsert(TestData.syncState(syncedAt))

        assertEquals(1, harness.repository.observeUnsentNoteCount().first())
        assertEquals(syncedAt, harness.repository.observeLastSyncedAt().first())
    }

    private class RecordingSyncSessionLifecycle : SyncSessionLifecycle {
        var onSignedOutCalls = 0
        override suspend fun onSignedOut() {
            onSignedOutCalls++
        }
    }

    private data class Harness(
        val tokenStore: FileDeviceTokenStore,
        val api: CallReadyApi,
        val repository: DefaultAuthRepository,
        val syncLifecycle: RecordingSyncSessionLifecycle,
    )

    private fun TestScope.createHarness(
        trustTestCert: Boolean = true,
        baseUrlOverride: String? = null,
        writeTransactionRunner: WriteTransactionRunner = RoomWriteTransactionRunner(dbRule.database),
        tokenCipher: TokenCipher = SoftwareAesGcmTokenCipher(),
    ): Harness {
        val dispatcher = StandardTestDispatcher(testScheduler)
        val tokenStore = FileDeviceTokenStore(
            context = context,
            tokenCipher = tokenCipher,
            json = json,
            ioDispatcher = dispatcher,
        )
        val coordinator = DeviceSessionCoordinator(tokenStore, dispatcher)
        val baseUrl = baseUrlOverride ?: server.url("/").toString()
        val interceptor = CallReadyRequestInterceptor(
            configuredOrigin = baseUrl.toHttpUrl(),
            credentialsProvider = coordinator,
            unauthorizedTokenHandler = coordinator,
        )
        val client: OkHttpClient = NetworkModule.provideOkHttpClient(interceptor).let { prod ->
            if (trustTestCert) {
                prod.newBuilder().sslSocketFactory(clientSslContext.socketFactory, clientTrustManager).build()
            } else {
                prod
            }
        }
        val retrofit = NetworkModule.provideRetrofit(baseUrl, client, json)
        val api = NetworkModule.provideCallReadyApi(retrofit)
        val syncLifecycle = RecordingSyncSessionLifecycle()
        val repository = DefaultAuthRepository(
            api = api,
            sessionCoordinator = coordinator,
            apiErrorParser = ApiErrorParser(json),
            configuredOrigin = baseUrl.toHttpUrl(),
            cacheWriteCoordinator = CacheWriteCoordinator(),
            writeTransactionRunner = writeTransactionRunner,
            syncSessionLifecycle = syncLifecycle,
            applicationDao = dbRule.database.applicationDao(),
            callLogDao = dbRule.database.callLogDao(),
            syncStateDao = dbRule.database.syncStateDao(),
            ioDispatcher = dispatcher,
        )
        return Harness(tokenStore, api, repository, syncLifecycle)
    }

    private fun jsonResponse(code: Int, body: String): MockResponse =
        MockResponse.Builder()
            .code(code)
            .addHeader("Content-Type", "application/json")
            .body(body)
            .build()

    private fun createHttpsContexts() {
        val keystoreFile = tempFolder.newFile("auth-repo-test.p12")
        keystoreFile.delete()
        val password = "test-keystore-pass".toCharArray()
        val exeName = if (System.getProperty("os.name").orEmpty().contains("Windows", ignoreCase = true)) {
            "keytool.exe"
        } else {
            "keytool"
        }
        val keytool = File(System.getProperty("java.home")!!, "bin/$exeName").absolutePath
        val process = ProcessBuilder(
            keytool,
            "-genkeypair",
            "-alias", "callready-repo-test",
            "-keyalg", "RSA",
            "-keysize", "2048",
            "-validity", "1",
            "-storetype", "PKCS12",
            "-keystore", keystoreFile.absolutePath,
            "-storepass", String(password),
            "-keypass", String(password),
            "-dname", "CN=localhost, O=CallReady Test, C=AU",
            "-ext", "SAN=dns:localhost,ip:127.0.0.1",
        ).redirectErrorStream(true).start()
        val output = process.inputStream.bufferedReader().readText()
        assertEquals("keytool failed: $output", 0, process.waitFor())

        val ks = KeyStore.getInstance("PKCS12").apply {
            keystoreFile.inputStream().use { load(it, password) }
        }
        val kmf = KeyManagerFactory.getInstance(KeyManagerFactory.getDefaultAlgorithm()).apply { init(ks, password) }
        val tmf = TrustManagerFactory.getInstance(TrustManagerFactory.getDefaultAlgorithm()).apply { init(ks) }
        clientTrustManager = tmf.trustManagers.filterIsInstance<X509TrustManager>().first()
        serverSslContext = SSLContext.getInstance("TLS").apply { init(kmf.keyManagers, null, null) }
        clientSslContext = SSLContext.getInstance("TLS").apply { init(null, arrayOf(clientTrustManager), null) }
    }
}
