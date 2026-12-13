package au.com.callready.data.sync

import android.content.Context
import androidx.room3.useWriterConnection
import androidx.test.core.app.ApplicationProvider
import androidx.test.ext.junit.runners.AndroidJUnit4
import au.com.callready.data.auth.AuthState
import au.com.callready.data.auth.DeviceSessionCoordinator
import au.com.callready.data.auth.EncryptedPayload
import au.com.callready.data.auth.FileDeviceTokenStore
import au.com.callready.data.auth.SignOutReason
import au.com.callready.data.auth.StoredDeviceSession
import au.com.callready.data.auth.TokenCipher
import au.com.callready.data.local.RoomWriteTransactionRunner
import au.com.callready.data.local.entity.CallLogEntity
import au.com.callready.data.remote.ApiErrorParser
import au.com.callready.data.remote.CallReadyApi
import au.com.callready.data.remote.CallReadyRequestInterceptor
import au.com.callready.di.NetworkModule
import au.com.callready.testing.InMemoryDatabaseRule
import au.com.callready.testing.TestData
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
import mockwebserver3.MockResponse
import mockwebserver3.MockWebServer
import okhttp3.HttpUrl.Companion.toHttpUrl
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
 * Tests for [DefaultOutboxRetryRunner] and [UnconfiguredOutboxNoteSender] against an in-memory
 * Room database, fake senders, and an HTTPS [MockWebServer]-backed sender verifying 401/429
 * handling through [CallReadyRequestInterceptor].
 */
@RunWith(AndroidJUnit4::class)
class OutboxRetryRunnerTest {

    @get:Rule
    val dbRule = InMemoryDatabaseRule()

    @get:Rule
    val tempFolder = TemporaryFolder()

    private val context: Context = ApplicationProvider.getApplicationContext()
    private val tokenFile = File(context.noBackupFilesDir, FileDeviceTokenStore.FILE_NAME)
    private val json = NetworkModule.provideJson()
    private val fixedNow = Instant.parse("2026-12-09T03:30:00Z")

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
    fun `empty queue returns Empty without invoking sender`() = runTest {
        var sendCalls = 0
        val runner = createRunner(
            sender = object : OutboxNoteSender {
                override suspend fun send(note: CallLogEntity): OutboxSendResult {
                    sendCalls++
                    return OutboxSendResult.Accepted
                }
            },
        )

        assertEquals(OutboxDrainOutcome.Empty, runner.drainOutbox())
        assertEquals(0, sendCalls)
    }

    @Test
    fun `oldest-first ordering, Accepted deletes row, PermanentRefusal records attempt and marks refused and continues`() = runTest {
        val oldest = TestData.callLog(startedAt = Instant.parse("2026-12-09T01:00:00Z"))
        val middle = TestData.callLog(startedAt = Instant.parse("2026-12-09T02:00:00Z"))
        val newest = TestData.callLog(startedAt = Instant.parse("2026-12-09T03:00:00Z"))
        val alreadyRefused = TestData.callLog(startedAt = Instant.parse("2026-12-08T00:00:00Z"))
            .copy(refused = true, attemptCount = 2)
        dbRule.database.callLogDao().insert(newest)
        dbRule.database.callLogDao().insert(oldest)
        dbRule.database.callLogDao().insert(middle)
        dbRule.database.callLogDao().insert(alreadyRefused)

        val sentOrder = mutableListOf<String>()
        val runner = createRunner(
            sender = object : OutboxNoteSender {
                override suspend fun send(note: CallLogEntity): OutboxSendResult {
                    sentOrder += note.id
                    return when (note.id) {
                        oldest.id -> OutboxSendResult.Accepted
                        middle.id -> OutboxSendResult.PermanentRefusal(400)
                        newest.id -> OutboxSendResult.Accepted
                        else -> error("unexpected note ${note.id}")
                    }
                }
            },
        )

        assertEquals(OutboxDrainOutcome.AllProcessed, runner.drainOutbox())
        assertEquals(listOf(oldest.id, middle.id, newest.id), sentOrder)

        assertNull(dbRule.database.callLogDao().getById(oldest.id))
        assertNull(dbRule.database.callLogDao().getById(newest.id))

        val refusedMiddle = dbRule.database.callLogDao().getById(middle.id)!!
        assertTrue(refusedMiddle.refused)
        assertEquals(1, refusedMiddle.attemptCount)
        assertEquals(fixedNow, refusedMiddle.lastAttemptAt)

        // Already-refused row was skipped and untouched
        assertEquals(alreadyRefused, dbRule.database.callLogDao().getById(alreadyRefused.id))
    }

    @Test
    fun `TransientFailure records attempt and stops pass without sending subsequent notes`() = runTest {
        val first = TestData.callLog(startedAt = Instant.parse("2026-12-09T01:00:00Z"))
        val second = TestData.callLog(startedAt = Instant.parse("2026-12-09T02:00:00Z"))
        dbRule.database.callLogDao().insert(first)
        dbRule.database.callLogDao().insert(second)

        val sentIds = mutableListOf<String>()
        val runner = createRunner(
            sender = object : OutboxNoteSender {
                override suspend fun send(note: CallLogEntity): OutboxSendResult {
                    sentIds += note.id
                    return OutboxSendResult.TransientFailure
                }
            },
        )

        assertEquals(OutboxDrainOutcome.TransientFailure, runner.drainOutbox())
        assertEquals(listOf(first.id), sentIds)

        val updatedFirst = dbRule.database.callLogDao().getById(first.id)!!
        assertFalse(updatedFirst.refused)
        assertEquals(1, updatedFirst.attemptCount)
        assertEquals(fixedNow, updatedFirst.lastAttemptAt)

        val untouchedSecond = dbRule.database.callLogDao().getById(second.id)!!
        assertEquals(0, untouchedSecond.attemptCount)
        assertNull(untouchedSecond.lastAttemptAt)
    }

    @Test
    fun `RateLimited records attempt, preserves token, honours Retry-After with clamp, and stops pass`() = runTest {
        val first = TestData.callLog(startedAt = Instant.parse("2026-12-09T01:00:00Z"))
        val second = TestData.callLog(startedAt = Instant.parse("2026-12-09T02:00:00Z"))
        dbRule.database.callLogDao().insert(first)
        dbRule.database.callLogDao().insert(second)

        val sentIds = mutableListOf<String>()
        var nextRetry: Long? = 42L
        val runner = createRunner(
            sender = object : OutboxNoteSender {
                override suspend fun send(note: CallLogEntity): OutboxSendResult {
                    sentIds += note.id
                    return OutboxSendResult.RateLimited(nextRetry)
                }
            },
        )

        assertEquals(OutboxDrainOutcome.RateLimited(42L), runner.drainOutbox())
        assertEquals(listOf(first.id), sentIds)
        assertEquals(1, dbRule.database.callLogDao().getById(first.id)!!.attemptCount)
        assertTrue(tokenFile.exists())

        nextRetry = null
        assertEquals(OutboxDrainOutcome.RateLimited(60L), runner.drainOutbox())
        nextRetry = 9_999L
        assertEquals(OutboxDrainOutcome.RateLimited(3_600L), runner.drainOutbox())
    }

    @Test
    fun `Unauthorized via real HTTPS MockWebServer keeps outbox note deliverable and stops pass`() = runTest {
        val note = TestData.callLog(startedAt = Instant.parse("2026-12-09T01:00:00Z"))
        val second = TestData.callLog(startedAt = Instant.parse("2026-12-09T02:00:00Z"))
        dbRule.database.callLogDao().insert(note)
        dbRule.database.callLogDao().insert(second)

        val dispatcher = StandardTestDispatcher(testScheduler)
        val tokenStore = FileDeviceTokenStore(context, SoftwareAesGcmTokenCipher(), json, dispatcher)
        tokenStore.writeBlocking(StoredDeviceSession("synthetic-outbox-tok", "dev-1", "Pixel 8"))
        val coordinator = DeviceSessionCoordinator(tokenStore, dispatcher)
        coordinator.refreshFromStorage()

        val baseUrl = server.url("/").toString()
        val interceptor = CallReadyRequestInterceptor(
            configuredOrigin = baseUrl.toHttpUrl(),
            credentialsProvider = coordinator,
            unauthorizedTokenHandler = coordinator,
        )
        val client = NetworkModule.provideOkHttpClient(interceptor)
            .newBuilder()
            .sslSocketFactory(clientSslContext.socketFactory, clientTrustManager)
            .build()
        val api = NetworkModule.provideCallReadyApi(NetworkModule.provideRetrofit(baseUrl, client, json))
        val errorParser = ApiErrorParser(json)

        // Test sender hitting the HTTPS MockWebServer through CallReadyRequestInterceptor (via @RequiresDeviceToken)
        val httpsSender = object : OutboxNoteSender {
            override suspend fun send(note: CallLogEntity): OutboxSendResult {
                // Uses sync endpoint path on MockWebServer solely to exercise real OkHttp + interceptor 401 path.
                val resp = api.sync()
                return when (resp.code()) {
                    401 -> OutboxSendResult.Unauthorized
                    429 -> OutboxSendResult.RateLimited(
                        errorParser.parseRateLimit(resp.headers(), resp.errorBody()?.string()).retryAfterSeconds,
                    )
                    in 200..299 -> OutboxSendResult.Accepted
                    400 -> OutboxSendResult.PermanentRefusal(400)
                    else -> OutboxSendResult.TransientFailure
                }
            }
        }

        server.enqueue(MockResponse.Builder().code(401).addHeader("WWW-Authenticate", "Bearer").build())

        val runner = DefaultOutboxRetryRunner(
            callLogDao = dbRule.database.callLogDao(),
            writeTransactionRunner = RoomWriteTransactionRunner(dbRule.database),
            sender = httpsSender,
            sessionCoordinator = coordinator,
            configuredOrigin = baseUrl.toHttpUrl(),
            clock = Clock.fixed(fixedNow, ZoneOffset.UTC),
            ioDispatcher = dispatcher,
        )

        assertEquals(OutboxDrainOutcome.Unauthorized, runner.drainOutbox())
        assertEquals(1, server.requestCount)
        assertEquals(AuthState.SignedOut(SignOutReason.TokenRejected), coordinator.authState.value)

        // Note remains deliverable (refused = 0) and is never deleted on 401
        val kept = dbRule.database.callLogDao().getById(note.id)!!
        assertFalse(kept.refused)
        assertNotNull(dbRule.database.callLogDao().getById(second.id))
    }

    @Test
    fun `UnconfiguredOutboxNoteSender returns RouteNotConfigured with zero DB mutations`() = runTest {
        val note = TestData.callLog()
        dbRule.database.callLogDao().insert(note)

        val runner = createRunner(sender = UnconfiguredOutboxNoteSender())

        assertEquals(OutboxDrainOutcome.RouteNotConfigured, runner.drainOutbox())
        assertEquals(note, dbRule.database.callLogDao().getById(note.id))
    }

    @Test
    fun `unexpected non-cancellation sender exception maps to TransientFailure and records attempt`() = runTest {
        val note = TestData.callLog().copy(whoCalled = "Pat Placeholder", outcome = "Synthetic note text")
        dbRule.database.callLogDao().insert(note)

        val runner = createRunner(
            sender = object : OutboxNoteSender {
                override suspend fun send(note: CallLogEntity): OutboxSendResult {
                    throw IllegalStateException("simulated bug containing ${note.whoCalled}")
                }
            },
        )

        assertEquals(OutboxDrainOutcome.TransientFailure, runner.drainOutbox())
        val updated = dbRule.database.callLogDao().getById(note.id)!!
        assertFalse(updated.refused)
        assertEquals(1, updated.attemptCount)
    }

    @Test
    fun `single-flight mutex serializes overlapping drainOutbox calls`() = runBlocking {
        val note = TestData.callLog()
        dbRule.database.callLogDao().insert(note)

        val enteredSend = CountDownLatch(1)
        val allowSendReturn = CountDownLatch(1)
        var sendCount = 0

        val dispatcher = Dispatchers.IO
        val tokenStore = FileDeviceTokenStore(context, SoftwareAesGcmTokenCipher(), json, dispatcher)
        tokenStore.writeBlocking(StoredDeviceSession("synthetic-mutex-tok", "dev-1", "Pixel 8"))
        val coordinator = DeviceSessionCoordinator(tokenStore, dispatcher)
        coordinator.refreshFromStorage()

        val runner = DefaultOutboxRetryRunner(
            callLogDao = dbRule.database.callLogDao(),
            writeTransactionRunner = RoomWriteTransactionRunner(dbRule.database),
            sender = object : OutboxNoteSender {
                override suspend fun send(note: CallLogEntity): OutboxSendResult {
                    sendCount++
                    enteredSend.countDown()
                    assertTrue(allowSendReturn.await(5, TimeUnit.SECONDS))
                    return OutboxSendResult.Accepted
                }
            },
            sessionCoordinator = coordinator,
            configuredOrigin = server.url("/"),
            clock = Clock.fixed(fixedNow, ZoneOffset.UTC),
            ioDispatcher = dispatcher,
        )

        val first = async(Dispatchers.IO) { runner.drainOutbox() }
        assertTrue(enteredSend.await(5, TimeUnit.SECONDS))

        val second = async(Dispatchers.IO) { runner.drainOutbox() }
        Thread.sleep(50)
        allowSendReturn.countDown()

        assertEquals(OutboxDrainOutcome.AllProcessed, first.await())
        assertEquals(OutboxDrainOutcome.Empty, second.await())
        assertEquals(1, sendCount)
    }

    @Test
    fun `corrupted questionsAsked JSON in call_log returns TransientFailure without throwing and lets cache sync proceed`() = runTest {
        val note = TestData.callLog()
        dbRule.database.callLogDao().insert(note)
        dbRule.database.useWriterConnection { connection ->
            connection.usePrepared("UPDATE call_log SET questionsAsked = ? WHERE id = ?") { stmt ->
                stmt.bindText(1, "{corrupted-json")
                stmt.bindText(2, note.id)
                stmt.step()
            }
        }

        val dispatcher = StandardTestDispatcher(testScheduler)
        val tokenStore = FileDeviceTokenStore(context, SoftwareAesGcmTokenCipher(), json, dispatcher)
        tokenStore.writeBlocking(StoredDeviceSession("synthetic-corrupt-tok", "dev-1", "Pixel 8"))
        val sessionCoordinator = DeviceSessionCoordinator(tokenStore, dispatcher)
        sessionCoordinator.refreshFromStorage()

        val runner = DefaultOutboxRetryRunner(
            callLogDao = dbRule.database.callLogDao(),
            writeTransactionRunner = RoomWriteTransactionRunner(dbRule.database),
            sender = UnconfiguredOutboxNoteSender(),
            sessionCoordinator = sessionCoordinator,
            configuredOrigin = server.url("/"),
            clock = Clock.fixed(fixedNow, ZoneOffset.UTC),
            ioDispatcher = dispatcher,
        )

        assertEquals(OutboxDrainOutcome.TransientFailure, runner.drainOutbox())

        var cacheSyncCalls = 0
        val syncCoordinator = SyncCoordinator(
            syncRepository = object : SyncRepository {
                override suspend fun syncCache(): SyncOutcome {
                    cacheSyncCalls++
                    return SyncOutcome.Success
                }
            },
            outboxRetryRunner = runner,
            sessionCoordinator = sessionCoordinator,
            syncWorkScheduler = object : SyncWorkScheduler {
                override fun schedulePeriodicSync() = Unit
                override fun scheduleDelayedRetry(delaySeconds: Long, nextAttempt: Int) = Unit
                override fun cancelRetryWork() = Unit
                override fun cancelCompletedRetryCounterpart(activeAttempt: Int) = Unit
                override fun cancelAll() = Unit
            },
            clock = Clock.fixed(fixedNow, ZoneOffset.UTC),
            ioDispatcher = dispatcher,
        )
        syncCoordinator.requestManualSync()
        assertEquals(1, cacheSyncCalls)
    }

    @Test
    fun `signOut mid-send before RateLimited returns SignedOut without recording attempt`() = runBlocking {
        val note = TestData.callLog()
        dbRule.database.callLogDao().insert(note)

        val dispatcher = Dispatchers.IO
        val tokenStore = FileDeviceTokenStore(context, SoftwareAesGcmTokenCipher(), json, dispatcher)
        tokenStore.writeBlocking(StoredDeviceSession("synthetic-mid-send-tok", "dev-1", "Pixel 8"))
        val coordinator = DeviceSessionCoordinator(tokenStore, dispatcher)
        coordinator.refreshFromStorage()

        val runner = DefaultOutboxRetryRunner(
            callLogDao = dbRule.database.callLogDao(),
            writeTransactionRunner = RoomWriteTransactionRunner(dbRule.database),
            sender = object : OutboxNoteSender {
                override suspend fun send(note: CallLogEntity): OutboxSendResult {
                    coordinator.clearTokenOnly()
                    coordinator.markSignedOutByUser()
                    return OutboxSendResult.RateLimited(60L)
                }
            },
            sessionCoordinator = coordinator,
            configuredOrigin = server.url("/"),
            clock = Clock.fixed(fixedNow, ZoneOffset.UTC),
            ioDispatcher = dispatcher,
        )

        assertEquals(OutboxDrainOutcome.SignedOut, runner.drainOutbox())
        val untouched = dbRule.database.callLogDao().getById(note.id)!!
        assertEquals(0, untouched.attemptCount)
        assertNull(untouched.lastAttemptAt)
    }

    private suspend fun TestScope.createRunner(sender: OutboxNoteSender): DefaultOutboxRetryRunner {
        val dispatcher = StandardTestDispatcher(testScheduler)
        val tokenStore = FileDeviceTokenStore(context, SoftwareAesGcmTokenCipher(), json, dispatcher)
        tokenStore.writeBlocking(StoredDeviceSession("synthetic-outbox-tok", "dev-1", "Pixel 8"))
        val coordinator = DeviceSessionCoordinator(tokenStore, dispatcher)
        coordinator.refreshFromStorage()
        return DefaultOutboxRetryRunner(
            callLogDao = dbRule.database.callLogDao(),
            writeTransactionRunner = RoomWriteTransactionRunner(dbRule.database),
            sender = sender,
            sessionCoordinator = coordinator,
            configuredOrigin = server.url("/"),
            clock = Clock.fixed(fixedNow, ZoneOffset.UTC),
            ioDispatcher = dispatcher,
        )
    }

    private fun createHttpsContexts() {
        val keystoreFile = tempFolder.newFile("outbox-test.p12")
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
            "-alias", "callready-outbox-test",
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
