package au.com.callready.data.sync

import android.content.Context
import android.database.sqlite.SQLiteException
import androidx.test.core.app.ApplicationProvider
import androidx.test.ext.junit.runners.AndroidJUnit4
import au.com.callready.data.auth.AuthState
import au.com.callready.data.auth.DefaultAuthRepository
import au.com.callready.data.auth.DeviceSessionCoordinator
import au.com.callready.data.auth.EncryptedPayload
import au.com.callready.data.auth.FileDeviceTokenStore
import au.com.callready.data.auth.SignOutReason
import au.com.callready.data.auth.StoredDeviceSession
import au.com.callready.data.auth.TokenCipher
import au.com.callready.data.auth.TokenReadResult
import au.com.callready.data.local.CacheWriteCoordinator
import au.com.callready.data.local.RoomWriteTransactionRunner
import au.com.callready.data.local.WriteTransactionRunner
import au.com.callready.data.local.entity.ApplicationEntity
import au.com.callready.data.local.entity.ApplicationStatus
import au.com.callready.data.local.entity.ContactEntity
import au.com.callready.data.local.entity.DocumentKind
import au.com.callready.data.local.entity.PhoneNumberEntity
import au.com.callready.data.remote.ApiErrorParser
import au.com.callready.data.remote.CallReadyApi
import au.com.callready.data.remote.CallReadyRequestInterceptor
import au.com.callready.di.NetworkModule
import au.com.callready.testing.InMemoryDatabaseRule
import au.com.callready.testing.TestData
import au.com.callready.testing.dump
import java.io.File
import java.net.InetAddress
import java.security.KeyStore
import java.security.SecureRandom
import java.time.Clock
import java.time.Instant
import java.time.ZoneOffset
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.spec.GCMParameterSpec
import javax.net.ssl.KeyManagerFactory
import javax.net.ssl.SSLContext
import javax.net.ssl.TrustManagerFactory
import javax.net.ssl.X509TrustManager
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.async
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.test.StandardTestDispatcher
import kotlinx.coroutines.test.TestScope
import kotlinx.coroutines.test.runTest
import mockwebserver3.Dispatcher
import mockwebserver3.MockResponse
import mockwebserver3.MockWebServer
import mockwebserver3.RecordedRequest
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
 * Integration tests for [DefaultSyncRepository] against an in-memory Room database and an HTTPS
 * [MockWebServer], covering single-transaction cache replacement, error preservation, 401/403/429
 * handling, single-flight coalescing, and concurrent sign-out cancellation.
 */
@RunWith(AndroidJUnit4::class)
class SyncRepositoryTest {

    @get:Rule
    val dbRule = InMemoryDatabaseRule()

    @get:Rule
    val tempFolder = TemporaryFolder()

    private val context: Context = ApplicationProvider.getApplicationContext()
    private val tokenFile = File(context.noBackupFilesDir, FileDeviceTokenStore.FILE_NAME)
    private val json = NetworkModule.provideJson()
    private val fixedNow = Instant.parse("2026-12-09T03:00:00Z")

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

    private class RecordingSessionLifecycle : SyncSessionLifecycle {
        var onSignedOutCalls = 0
        override suspend fun onSignedOut() {
            onSignedOutCalls++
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
    fun `200 replaces cache atomically, preserves kept children, demo rows and outbox, and updates sync_state`() = runTest {
        // Seed initial synced graph with UUIDs, a demo row, and outbox notes.
        val keptApp = ApplicationEntity(
            id = UUID_APP_KEPT,
            roleTitle = "Old Role Title",
            employer = "Example Kept Pty Ltd",
            status = ApplicationStatus.APPLIED,
            createdAt = Instant.parse("2026-11-20T01:00:00Z"),
            updatedAt = Instant.parse("2026-11-20T01:00:00Z"),
            isDemo = false,
        )
        val droppedApp = ApplicationEntity(
            id = UUID_APP_DROPPED,
            roleTitle = "Dropped Role",
            employer = "Example Dropped Pty Ltd",
            status = ApplicationStatus.REJECTED,
            createdAt = Instant.parse("2026-11-19T01:00:00Z"),
            updatedAt = Instant.parse("2026-11-19T01:00:00Z"),
            isDemo = false,
        )
        dbRule.database.applicationDao().upsertAll(listOf(keptApp, droppedApp))
        val keptContact = ContactEntity(UUID_CONTACT_KEPT, UUID_APP_KEPT, "Kept Recruiter")
        val droppedContact = ContactEntity(UUID_CONTACT_DROPPED, UUID_APP_KEPT, "Dropped Recruiter")
        dbRule.database.contactDao().upsertAll(listOf(keptContact, droppedContact))
        val keptNumber = PhoneNumberEntity(UUID_NUM_KEPT, UUID_CONTACT_KEPT, TestData.MOBILE_1, "old")
        val droppedNumber = PhoneNumberEntity(UUID_NUM_DROPPED, UUID_CONTACT_KEPT, TestData.MOBILE_2, "dropped")
        dbRule.database.phoneNumberDao().upsertAll(listOf(keptNumber, droppedNumber))
        // Stale prep card on keptApp (should be deleted since server returns prep_card: null)
        dbRule.database.prepCardDao().upsert(TestData.prepCard(UUID_APP_KEPT))
        // Old linked doc/meeting on keptApp
        dbRule.database.linkedDocumentDao().insertAll(
            listOf(TestData.linkedDocument(UUID_APP_KEPT, documentId = UUID_DOC_OLD, title = "Old doc")),
        )
        dbRule.database.linkedMeetingDao().insertAll(
            listOf(TestData.linkedMeeting(UUID_APP_KEPT, meetingId = UUID_MTG_OLD, title = "Old mtg")),
        )

        val demoApp = TestData.application(isDemo = true).also { dbRule.database.applicationDao().insert(it) }
        val outboxNote = TestData.callLog(applicationId = UUID_APP_DROPPED, e164 = TestData.MOBILE_2)
            .also { dbRule.database.callLogDao().insert(it) }

        val harness = createSignedInHarness()
        server.enqueue(
            jsonResponse(
                200,
                """
                [
                  {
                    "application_id": "$UUID_APP_KEPT",
                    "role_title": "Updated Role Title",
                    "employer": "Example Kept Pty Ltd",
                    "role_type": "Graduate",
                    "source": "Seek",
                    "source_url": null,
                    "status": "Offer",
                    "applied_on": "2026-11-20",
                    "closes_on": null,
                    "next_step": "Review offer",
                    "next_step_due": "2026-12-15",
                    "resume_version_label": null,
                    "notes": null,
                    "created_at": "2026-11-20T01:00:00Z",
                    "updated_at": "2026-12-09T02:00:00Z",
                    "contacts": [
                      {
                        "contact_id": "$UUID_CONTACT_KEPT",
                        "name": "Kept Recruiter",
                        "organisation": "Example Partners",
                        "role": null,
                        "email": null,
                        "phone_numbers": [
                          {"phone_number_id": "$UUID_NUM_KEPT", "e164": "${TestData.MOBILE_1}", "label": "mobile"}
                        ]
                      }
                    ],
                    "documents": [
                      {"document_id": "$UUID_DOC_NEW_1", "title": "Updated Ad", "kind": "job_ad"},
                      {"document_id": "$UUID_DOC_NEW_2", "title": "Resume", "kind": "resume"}
                    ],
                    "meetings": [
                      {"meeting_id": "$UUID_MTG_NEW", "title": "Offer Call", "meeting_date": "2026-12-08"}
                    ],
                    "prep_card": null
                  },
                  {
                    "application_id": "$UUID_APP_NEW",
                    "role_title": "Brand New Role",
                    "employer": "Example New Pty Ltd",
                    "role_type": null,
                    "source": null,
                    "source_url": null,
                    "status": "Applied",
                    "applied_on": "2026-12-01",
                    "closes_on": null,
                    "next_step": null,
                    "next_step_due": null,
                    "resume_version_label": null,
                    "notes": null,
                    "created_at": "2026-12-01T00:00:00Z",
                    "updated_at": "2026-12-01T00:00:00Z",
                    "contacts": [
                      {
                        "contact_id": "$UUID_CONTACT_NEW",
                        "name": "New Recruiter",
                        "organisation": null,
                        "role": null,
                        "email": null,
                        "phone_numbers": [
                          {"phone_number_id": "$UUID_NUM_NEW", "e164": "${TestData.MOBILE_3}", "label": null}
                        ]
                      }
                    ],
                    "documents": [],
                    "meetings": [],
                    "prep_card": null
                  }
                ]
                """.trimIndent(),
            ),
        )

        val outcome = harness.syncRepository.syncCache()

        assertEquals(SyncOutcome.Success, outcome)
        assertNull(dbRule.database.applicationDao().getById(UUID_APP_DROPPED))
        assertNull(dbRule.database.contactDao().getById(UUID_CONTACT_DROPPED))
        assertNull(dbRule.database.phoneNumberDao().getById(UUID_NUM_DROPPED))
        assertNull(dbRule.database.prepCardDao().getForApplication(UUID_APP_KEPT))

        val updatedApp = dbRule.database.applicationDao().getById(UUID_APP_KEPT)!!
        assertEquals("Updated Role Title", updatedApp.roleTitle)
        assertEquals(ApplicationStatus.OFFER, updatedApp.status)
        assertFalse(updatedApp.isDemo)
        assertNotNull(dbRule.database.applicationDao().getById(UUID_APP_NEW))
        assertEquals("mobile", dbRule.database.phoneNumberDao().getById(UUID_NUM_KEPT)!!.label)
        assertEquals(
            listOf(UUID_DOC_NEW_1 to 0, UUID_DOC_NEW_2 to 1),
            dbRule.database.linkedDocumentDao().getForApplication(UUID_APP_KEPT).map { it.documentId to it.position },
        )
        assertEquals(
            listOf(UUID_MTG_NEW),
            dbRule.database.linkedMeetingDao().getForApplication(UUID_APP_KEPT).map { it.meetingId },
        )
        assertEquals(DocumentKind.JOB_AD, dbRule.database.linkedDocumentDao().getForApplication(UUID_APP_KEPT)[0].kind)
        assertEquals(fixedNow, dbRule.database.syncStateDao().get()!!.lastSucceededAt)

        // Demo and outbox untouched
        assertEquals(demoApp, dbRule.database.applicationDao().getById(demoApp.id))
        assertEquals(outboxNote, dbRule.database.callLogDao().getById(outboxNote.id))
    }

    @Test
    fun `empty 200 clears synced cache, updates sync_state, and keeps demo rows and outbox`() = runTest {
        val synced = ApplicationEntity(
            id = UUID_APP_KEPT,
            roleTitle = "Synced Role",
            employer = "Example Pty Ltd",
            status = ApplicationStatus.APPLIED,
            createdAt = Instant.parse("2026-11-20T01:00:00Z"),
            updatedAt = Instant.parse("2026-11-20T01:00:00Z"),
        )
        dbRule.database.applicationDao().upsertAll(listOf(synced))
        val demo = TestData.application(isDemo = true).also { dbRule.database.applicationDao().insert(it) }
        val note = TestData.callLog(applicationId = UUID_APP_KEPT).also { dbRule.database.callLogDao().insert(it) }

        val harness = createSignedInHarness()
        server.enqueue(jsonResponse(200, "[]"))

        val outcome = harness.syncRepository.syncCache()

        assertEquals(SyncOutcome.Success, outcome)
        assertEquals(emptyList<String>(), dbRule.database.applicationDao().syncedIds())
        assertEquals(fixedNow, dbRule.database.syncStateDao().get()!!.lastSucceededAt)
        assertEquals(demo, dbRule.database.applicationDao().getById(demo.id))
        assertEquals(note, dbRule.database.callLogDao().getById(note.id))
    }

    @Test
    fun `failed syncs leave database dump and sync_state completely untouched`() = runTest {
        val existing = ApplicationEntity(
            id = UUID_APP_KEPT,
            roleTitle = "Kept Role",
            employer = "Example Pty Ltd",
            status = ApplicationStatus.INTERVIEW,
            createdAt = Instant.parse("2026-11-20T01:00:00Z"),
            updatedAt = Instant.parse("2026-11-20T01:00:00Z"),
        )
        dbRule.database.applicationDao().upsertAll(listOf(existing))
        dbRule.database.syncStateDao().upsert(TestData.syncState(Instant.parse("2026-12-01T00:00:00Z")))
        val beforeDump = dbRule.database.dump()

        val harness = createSignedInHarness()

        // 500 Internal Server Error
        server.enqueue(MockResponse.Builder().code(500).build())
        assertEquals(SyncOutcome.ServerError(500), harness.syncRepository.syncCache())
        assertEquals(beforeDump, dbRule.database.dump())

        // Malformed JSON
        server.enqueue(jsonResponse(200, """[{"not":"valid"}"""))
        assertEquals(SyncOutcome.InvalidPayload, harness.syncRepository.syncCache())
        assertEquals(beforeDump, dbRule.database.dump())

        // Invalid UUID (demo: id)
        server.enqueue(jsonResponse(200, validSingleAppJson(applicationId = "demo:grad-1")))
        assertEquals(SyncOutcome.InvalidPayload, harness.syncRepository.syncCache())
        assertEquals(beforeDump, dbRule.database.dump())

        // Oversized row (> 256 KiB)
        val hugeNotes = "x".repeat(SyncPayloadValidator.MAX_ROW_TEXT_UTF8_BYTES + 1)
        server.enqueue(jsonResponse(200, validSingleAppJson(notes = hugeNotes)))
        assertEquals(SyncOutcome.InvalidPayload, harness.syncRepository.syncCache())
        assertEquals(beforeDump, dbRule.database.dump())

        // Mid-transaction SQLiteException failure rolls back completely
        val failingTxHarness = createSignedInHarness(
            writeTransactionRunner = object : WriteTransactionRunner {
                override suspend fun <R> inWriteTransaction(block: suspend () -> R): R {
                    return dbRule.database.let { database ->
                        RoomWriteTransactionRunner(database).inWriteTransaction {
                            block()
                            throw SQLiteException("simulated mid-sync failure")
                        }
                    }
                }
            },
        )
        server.enqueue(jsonResponse(200, validSingleAppJson(applicationId = UUID_APP_NEW)))
        assertEquals(SyncOutcome.LocalStorageError, failingTxHarness.syncRepository.syncCache())
        assertEquals(beforeDump, dbRule.database.dump())

        // Read timeout (simulated via short test read timeout interceptor after CallReadyRequestInterceptor)
        val timeoutHarness = createSignedInHarness(shortReadTimeoutMs = 50)
        server.enqueue(
            MockResponse.Builder()
                .code(200)
                .headersDelay(250, TimeUnit.MILLISECONDS)
                .addHeader("Content-Type", "application/json")
                .body("[]")
                .build(),
        )
        assertEquals(SyncOutcome.NetworkError, timeoutHarness.syncRepository.syncCache())
        assertEquals(beforeDump, dbRule.database.dump())
    }

    @Test
    fun `401 signs out preserving cache and outbox, while 403, 405, 302 and TLS error do not sign out`() = runTest {
        val existing = ApplicationEntity(
            id = UUID_APP_KEPT,
            roleTitle = "Kept Role",
            employer = "Example Pty Ltd",
            status = ApplicationStatus.APPLIED,
            createdAt = Instant.parse("2026-11-20T01:00:00Z"),
            updatedAt = Instant.parse("2026-11-20T01:00:00Z"),
        )
        dbRule.database.applicationDao().upsertAll(listOf(existing))
        val note = TestData.callLog(applicationId = UUID_APP_KEPT).also { dbRule.database.callLogDao().insert(it) }
        val beforeDump = dbRule.database.dump()

        val harness = createSignedInHarness()

        // 403 does not sign out
        server.enqueue(MockResponse.Builder().code(403).build())
        assertEquals(SyncOutcome.ServerError(403), harness.syncRepository.syncCache())
        assertTrue(harness.sessionCoordinator.authState.value is AuthState.SignedIn)
        assertTrue(tokenFile.exists())

        // 405 does not sign out
        server.enqueue(MockResponse.Builder().code(405).build())
        assertEquals(SyncOutcome.ServerError(405), harness.syncRepository.syncCache())
        assertTrue(harness.sessionCoordinator.authState.value is AuthState.SignedIn)

        // 302 redirect does not sign out
        server.enqueue(MockResponse.Builder().code(302).addHeader("Location", "http://localhost:8443/").build())
        assertEquals(SyncOutcome.RedirectNotAllowed, harness.syncRepository.syncCache())
        assertTrue(harness.sessionCoordinator.authState.value is AuthState.SignedIn)

        // Untrusted TLS does not sign out
        val untrusted = createSignedInHarness(trustTestCert = false)
        assertEquals(SyncOutcome.TlsError, untrusted.syncRepository.syncCache())
        assertTrue(untrusted.sessionCoordinator.authState.value is AuthState.SignedIn)
        assertTrue(tokenFile.exists())

        // 401 triggers TokenRejected, clears token, preserves cache and outbox
        server.enqueue(MockResponse.Builder().code(401).addHeader("WWW-Authenticate", "Bearer").build())
        assertEquals(SyncOutcome.Unauthorized, harness.syncRepository.syncCache())
        assertEquals(AuthState.SignedOut(SignOutReason.TokenRejected), harness.sessionCoordinator.authState.value)
        assertFalse(tokenFile.exists())
        assertEquals(beforeDump, dbRule.database.dump())
        assertNotNull(dbRule.database.callLogDao().getById(note.id))
    }

    @Test
    fun `429 handles sync_in_flight, sync_busy and DRF throttle with fallback and max clamp, without signing out`() = runTest {
        val harness = createSignedInHarness()

        // sync_in_flight with Retry-After: 60
        server.enqueue(
            MockResponse.Builder()
                .code(429)
                .addHeader("Retry-After", "60")
                .addHeader("Content-Type", "application/json")
                .body("""{"detail":"Already running.","code":"sync_in_flight"}""")
                .build(),
        )
        assertEquals(
            SyncOutcome.RateLimited(SyncThrottleReason.SyncInFlight, 60L),
            harness.syncRepository.syncCache(),
        )

        // sync_busy with Retry-After: 45
        server.enqueue(
            MockResponse.Builder()
                .code(429)
                .addHeader("Retry-After", "45")
                .addHeader("Content-Type", "application/json")
                .body("""{"detail":"Busy.","code":"sync_busy"}""")
                .build(),
        )
        assertEquals(
            SyncOutcome.RateLimited(SyncThrottleReason.SyncBusy, 45L),
            harness.syncRepository.syncCache(),
        )

        // DRF throttle with missing Retry-After -> default 60
        server.enqueue(
            MockResponse.Builder()
                .code(429)
                .addHeader("Content-Type", "application/json")
                .body("""{"detail":"Throttled."}""")
                .build(),
        )
        assertEquals(
            SyncOutcome.RateLimited(SyncThrottleReason.RateLimit, 60L),
            harness.syncRepository.syncCache(),
        )

        // Retry-After: 0 -> default 60
        server.enqueue(
            MockResponse.Builder()
                .code(429)
                .addHeader("Retry-After", "0")
                .body("""{"detail":"Throttled."}""")
                .build(),
        )
        assertEquals(
            SyncOutcome.RateLimited(SyncThrottleReason.RateLimit, 60L),
            harness.syncRepository.syncCache(),
        )

        // Retry-After: 99999 -> clamped to 3600
        server.enqueue(
            MockResponse.Builder()
                .code(429)
                .addHeader("Retry-After", "99999")
                .body("""{"detail":"Throttled."}""")
                .build(),
        )
        assertEquals(
            SyncOutcome.RateLimited(SyncThrottleReason.RateLimit, 3_600L),
            harness.syncRepository.syncCache(),
        )

        // Oversized 429 error body (> 64 KiB) is bounded safely and preserves RateLimited without signing out
        val oversizedBody = """{"code":"sync_busy","detail":"${"x".repeat(128 * 1024)}"}"""
        server.enqueue(
            MockResponse.Builder()
                .code(429)
                .addHeader("Content-Type", "application/json")
                .body(oversizedBody)
                .build(),
        )
        assertEquals(
            SyncOutcome.RateLimited(SyncThrottleReason.RateLimit, 60L),
            harness.syncRepository.syncCache(),
        )

        assertTrue(harness.sessionCoordinator.authState.value is AuthState.SignedIn)
        assertTrue(tokenFile.exists())
    }

    @Test
    fun `single-flight coalescing sends only one HTTP GET when two syncCache calls overlap`() = runBlocking {
        val syncStarted = CountDownLatch(1)
        val allowResponse = CountDownLatch(1)
        server.dispatcher = object : Dispatcher() {
            override fun dispatch(request: RecordedRequest): MockResponse {
                syncStarted.countDown()
                assertTrue(allowResponse.await(5, TimeUnit.SECONDS))
                return jsonResponse(200, "[]")
            }
        }

        val harness = createBlockingHarness()
        val first = async(Dispatchers.IO) { harness.syncRepository.syncCache() }
        assertTrue(syncStarted.await(5, TimeUnit.SECONDS))

        val second = async(Dispatchers.IO) { harness.syncRepository.syncCache() }
        Thread.sleep(60)
        allowResponse.countDown()

        assertEquals(SyncOutcome.Success, first.await())
        assertEquals(SyncOutcome.Success, second.await())
        assertEquals(1, server.requestCount)
    }

    @Test
    fun `signOut racing with in-flight sync aborts cache write so cache stays cleared`() = runBlocking {
        val syncStarted = CountDownLatch(1)
        val allowSyncResponse = CountDownLatch(1)
        server.dispatcher = object : Dispatcher() {
            override fun dispatch(request: RecordedRequest): MockResponse {
                return when (request.url.encodedPath) {
                    "/api/sync" -> {
                        syncStarted.countDown()
                        assertTrue(allowSyncResponse.await(5, TimeUnit.SECONDS))
                        jsonResponse(200, validSingleAppJson(applicationId = UUID_APP_NEW))
                    }
                    "/api/auth/device-token/revoke" -> MockResponse.Builder().code(204).build()
                    else -> MockResponse.Builder().code(404).build()
                }
            }
        }

        val harness = createBlockingHarness()
        val syncJob = async(Dispatchers.IO) { harness.syncRepository.syncCache() }
        assertTrue(syncStarted.await(5, TimeUnit.SECONDS))

        // User signs out while GET /api/sync is waiting on server response.
        harness.authRepository.signOut()
        assertEquals(AuthState.SignedOut(SignOutReason.SignedOutByUser), harness.sessionCoordinator.authState.value)

        // Now server finishes returning 200 JSON; sync must detect invalidated session and abort write.
        allowSyncResponse.countDown()
        assertEquals(SyncOutcome.SignedOut, syncJob.await())

        assertEquals(emptyList<String>(), dbRule.database.applicationDao().syncedIds())
        assertNull(dbRule.database.syncStateDao().get())
        assertEquals(TokenReadResult.Absent, harness.tokenStore.readBlocking())
    }

    private data class Harness(
        val tokenStore: FileDeviceTokenStore,
        val sessionCoordinator: DeviceSessionCoordinator,
        val authRepository: DefaultAuthRepository,
        val syncRepository: DefaultSyncRepository,
    )

    private suspend fun TestScope.createSignedInHarness(
        trustTestCert: Boolean = true,
        writeTransactionRunner: WriteTransactionRunner = RoomWriteTransactionRunner(dbRule.database),
        shortReadTimeoutMs: Int? = null,
    ): Harness = createHarnessWithDispatcher(
        dispatcher = StandardTestDispatcher(testScheduler),
        trustTestCert = trustTestCert,
        writeTransactionRunner = writeTransactionRunner,
        shortReadTimeoutMs = shortReadTimeoutMs,
    )

    private suspend fun createBlockingHarness(): Harness = createHarnessWithDispatcher(
        dispatcher = Dispatchers.IO,
        trustTestCert = true,
        writeTransactionRunner = RoomWriteTransactionRunner(dbRule.database),
        shortReadTimeoutMs = null,
    )

    private suspend fun createHarnessWithDispatcher(
        dispatcher: kotlinx.coroutines.CoroutineDispatcher,
        trustTestCert: Boolean,
        writeTransactionRunner: WriteTransactionRunner,
        shortReadTimeoutMs: Int?,
    ): Harness {
        val tokenStore = FileDeviceTokenStore(
            context = context,
            tokenCipher = SoftwareAesGcmTokenCipher(),
            json = json,
            ioDispatcher = dispatcher,
        )
        val session = StoredDeviceSession("synthetic-sync-token", "dev-1", "Pixel 8")
        tokenStore.writeBlocking(session)
        val sessionCoordinator = DeviceSessionCoordinator(tokenStore, dispatcher)
        sessionCoordinator.refreshFromStorage()

        val baseUrl = server.url("/").toString()
        val interceptor = CallReadyRequestInterceptor(
            configuredOrigin = baseUrl.toHttpUrl(),
            credentialsProvider = sessionCoordinator,
            unauthorizedTokenHandler = sessionCoordinator,
        )
        val client = NetworkModule.provideOkHttpClient(interceptor).newBuilder().apply {
            if (trustTestCert) {
                sslSocketFactory(clientSslContext.socketFactory, clientTrustManager)
            }
            if (shortReadTimeoutMs != null) {
                addInterceptor { chain ->
                    chain.withReadTimeout(shortReadTimeoutMs, TimeUnit.MILLISECONDS).proceed(chain.request())
                }
            }
        }.build()
        val api: CallReadyApi = NetworkModule.provideCallReadyApi(
            NetworkModule.provideRetrofit(baseUrl, client, json),
        )
        val cacheWriteCoordinator = CacheWriteCoordinator()
        val apiErrorParser = ApiErrorParser(json)

        val authRepository = DefaultAuthRepository(
            api = api,
            sessionCoordinator = sessionCoordinator,
            apiErrorParser = apiErrorParser,
            configuredOrigin = baseUrl.toHttpUrl(),
            cacheWriteCoordinator = cacheWriteCoordinator,
            writeTransactionRunner = writeTransactionRunner,
            syncSessionLifecycle = RecordingSessionLifecycle(),
            applicationDao = dbRule.database.applicationDao(),
            callLogDao = dbRule.database.callLogDao(),
            syncStateDao = dbRule.database.syncStateDao(),
            ioDispatcher = dispatcher,
        )
        val syncRepository = DefaultSyncRepository(
            api = api,
            sessionCoordinator = sessionCoordinator,
            apiErrorParser = apiErrorParser,
            configuredOrigin = baseUrl.toHttpUrl(),
            validator = SyncPayloadValidator(),
            cacheWriteCoordinator = cacheWriteCoordinator,
            writeTransactionRunner = writeTransactionRunner,
            applicationDao = dbRule.database.applicationDao(),
            contactDao = dbRule.database.contactDao(),
            phoneNumberDao = dbRule.database.phoneNumberDao(),
            linkedDocumentDao = dbRule.database.linkedDocumentDao(),
            linkedMeetingDao = dbRule.database.linkedMeetingDao(),
            prepCardDao = dbRule.database.prepCardDao(),
            syncStateDao = dbRule.database.syncStateDao(),
            clock = Clock.fixed(fixedNow, ZoneOffset.UTC),
            ioDispatcher = dispatcher,
        )
        return Harness(tokenStore, sessionCoordinator, authRepository, syncRepository)
    }

    private fun validSingleAppJson(
        applicationId: String = UUID_APP_NEW,
        notes: String? = null,
    ): String {
        val notesJson = if (notes == null) "null" else "\"$notes\""
        return """
        [
          {
            "application_id": "$applicationId",
            "role_title": "Graduate Analyst",
            "employer": "Example Pty Ltd",
            "status": "Applied",
            "created_at": "2026-12-01T00:00:00Z",
            "updated_at": "2026-12-01T00:00:00Z",
            "notes": $notesJson,
            "contacts": [],
            "documents": [],
            "meetings": [],
            "prep_card": null
          }
        ]
        """.trimIndent()
    }

    private fun jsonResponse(code: Int, body: String): MockResponse =
        MockResponse.Builder()
            .code(code)
            .addHeader("Content-Type", "application/json")
            .body(body)
            .build()

    private fun createHttpsContexts() {
        val keystoreFile = tempFolder.newFile("sync-repo-test.p12")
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
            "-alias", "callready-sync-test",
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

    private companion object {
        const val UUID_APP_KEPT = "11111111-1111-4111-8111-111111111101"
        const val UUID_APP_DROPPED = "11111111-1111-4111-8111-111111111102"
        const val UUID_APP_NEW = "11111111-1111-4111-8111-111111111103"
        const val UUID_CONTACT_KEPT = "22222222-2222-4222-8222-222222222201"
        const val UUID_CONTACT_DROPPED = "22222222-2222-4222-8222-222222222202"
        const val UUID_CONTACT_NEW = "22222222-2222-4222-8222-222222222203"
        const val UUID_NUM_KEPT = "33333333-3333-4333-8333-333333333301"
        const val UUID_NUM_DROPPED = "33333333-3333-4333-8333-333333333302"
        const val UUID_NUM_NEW = "33333333-3333-4333-8333-333333333303"
        const val UUID_DOC_OLD = "44444444-4444-4444-8444-444444444401"
        const val UUID_DOC_NEW_1 = "44444444-4444-4444-8444-444444444402"
        const val UUID_DOC_NEW_2 = "44444444-4444-4444-8444-444444444403"
        const val UUID_MTG_OLD = "55555555-5555-4555-8555-555555555501"
        const val UUID_MTG_NEW = "55555555-5555-4555-8555-555555555502"
    }
}
