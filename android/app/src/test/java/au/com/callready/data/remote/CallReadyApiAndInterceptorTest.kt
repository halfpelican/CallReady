package au.com.callready.data.remote

import androidx.test.ext.junit.runners.AndroidJUnit4
import au.com.callready.di.NetworkModule
import java.io.File
import java.io.IOException
import java.net.InetAddress
import java.security.KeyStore
import java.util.concurrent.CopyOnWriteArrayList
import javax.net.ssl.KeyManagerFactory
import javax.net.ssl.SSLContext
import javax.net.ssl.SSLHandshakeException
import javax.net.ssl.TrustManagerFactory
import javax.net.ssl.X509TrustManager
import kotlinx.coroutines.test.runTest
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import mockwebserver3.MockResponse
import mockwebserver3.MockWebServer
import okhttp3.Authenticator
import okhttp3.ConnectionSpec
import okhttp3.CookieJar
import okhttp3.Dns
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import retrofit2.converter.kotlinx.serialization.asConverterFactory
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import org.junit.runner.RunWith
import retrofit2.Invocation

/**
 * End-to-end tests of [CallReadyApi], [CallReadyRequestInterceptor], and [NetworkModule] over real
 * HTTPS via `mockwebserver3` using an ephemeral `keytool`-generated PKCS12 certificate in a temp
 * directory.
 */
@RunWith(AndroidJUnit4::class)
class CallReadyApiAndInterceptorTest {

    @get:Rule
    val tempFolder = TemporaryFolder()

    private class FakeCredentialsProvider(var token: String? = null) : TokenCredentialsProvider {
        override fun currentTokenBlocking(): String? = token
    }

    private class RecordingRejectionHandler : UnauthorizedTokenHandler {
        val rejected = CopyOnWriteArrayList<String>()
        override fun onTokenRejected(rejectedToken: String) {
            rejected += rejectedToken
        }
    }

    private lateinit var server: MockWebServer
    private lateinit var redirectTarget: MockWebServer
    private lateinit var serverSslContext: SSLContext
    private lateinit var clientSslContext: SSLContext
    private lateinit var clientTrustManager: X509TrustManager

    private val credentialsProvider = FakeCredentialsProvider()
    private val rejectionHandler = RecordingRejectionHandler()
    private val json = NetworkModule.provideJson()

    @Before
    fun setUp() {
        createEphemeralHttpsContexts()
        server = MockWebServer().apply {
            useHttps(serverSslContext.socketFactory)
            start(InetAddress.getByName("localhost"), 0)
        }
        redirectTarget = MockWebServer().apply {
            useHttps(serverSslContext.socketFactory)
            start(InetAddress.getByName("localhost"), 0)
        }
    }

    @After
    fun tearDown() {
        server.close()
        redirectTarget.close()
    }

    @Test
    fun `production OkHttpClient disables redirects, logging, cookies, authenticator and cleartext`() {
        val interceptor = NetworkModule.provideCallReadyRequestInterceptor(
            configuredOrigin = server.url("/"),
            credentialsProvider = credentialsProvider,
            unauthorizedTokenHandler = rejectionHandler,
        )
        val client = NetworkModule.provideOkHttpClient(interceptor)

        assertFalse(client.followRedirects)
        assertFalse(client.followSslRedirects)
        assertEquals(10_000, client.connectTimeoutMillis)
        assertEquals(10_000, client.readTimeoutMillis)
        assertEquals(10_000, client.writeTimeoutMillis)
        assertEquals(listOf(ConnectionSpec.MODERN_TLS), client.connectionSpecs)
        assertEquals(Authenticator.NONE, client.authenticator)
        assertEquals(CookieJar.NO_COOKIES, client.cookieJar)
        assertEquals(listOf(interceptor), client.interceptors)
        assertTrue(client.networkInterceptors.isEmpty())
    }

    @Test
    fun `signIn sends JSON without Authorization header, redacts toString and uses 10s read timeout`() = runTest {
        credentialsProvider.token = "synthetic-existing-token"
        server.enqueue(
            jsonResponse(
                code = 201,
                body = """
                {
                  "token": "synthetic-new-device-token-43chars",
                  "device": {
                    "id": "11111111-1111-4111-8111-111111111111",
                    "name": "Pixel 8",
                    "created_at": "2026-12-01T20:15:00+11:00"
                  }
                }
                """.trimIndent(),
            ),
        )

        val timeouts = mutableListOf<Int>()
        val invocationStrings = mutableListOf<String>()
        val api = buildApi(
            observedReadTimeouts = timeouts,
            observedInvocations = invocationStrings,
        )

        val requestDto = DeviceSignInRequest(
            email = "applicant@example.com",
            password = "Synthetic-Password-99!",
            deviceName = "Pixel 8",
        )
        assertEquals("DeviceSignInRequest(redacted)", requestDto.toString())

        val response = api.signIn(requestDto)

        assertTrue(response.isSuccessful)
        assertEquals(201, response.code())
        val body = response.body()!!
        assertEquals("synthetic-new-device-token-43chars", body.token)
        assertEquals("Pixel 8", body.device.name)
        assertFalse(body.toString().contains("synthetic-new-device-token-43chars"))

        val recorded = server.takeRequest()
        assertEquals("POST", recorded.method)
        assertEquals("/api/auth/device-token", recorded.url.encodedPath)
        assertNull(recorded.headers["Authorization"])
        assertEquals(listOf(10_000), timeouts)
        assertFalse(invocationStrings.single().contains("Synthetic-Password-99!"))
    }

    @Test
    fun `revokeDeviceToken attaches Bearer token, handles 204 and uses 10s read timeout`() = runTest {
        credentialsProvider.token = "synthetic-active-token"
        server.enqueue(MockResponse.Builder().code(204).build())

        val timeouts = mutableListOf<Int>()
        val api = buildApi(observedReadTimeouts = timeouts)

        val response = api.revokeDeviceToken()

        assertTrue(response.isSuccessful)
        assertEquals(204, response.code())
        val recorded = server.takeRequest()
        assertEquals("POST", recorded.method)
        assertEquals("/api/auth/device-token/revoke", recorded.url.encodedPath)
        assertEquals("Bearer synthetic-active-token", recorded.headers["Authorization"])
        assertEquals(listOf(10_000), timeouts)
    }

    @Test
    fun `401 on revokeDeviceToken does not trigger onTokenRejected`() = runTest {
        credentialsProvider.token = "synthetic-active-token"
        server.enqueue(MockResponse.Builder().code(401).build())
        val api = buildApi()

        val response = api.revokeDeviceToken()

        assertEquals(401, response.code())
        assertTrue(rejectionHandler.rejected.isEmpty())
    }

    @Test
    fun `sync attaches Bearer token, sets 60s read timeout and decodes full nested contract JSON`() = runTest {
        credentialsProvider.token = "synthetic-sync-token"
        server.enqueue(
            jsonResponse(
                code = 200,
                body = """
                [
                  {
                    "application_id": "app-uuid-1",
                    "role_title": "Graduate Data Analyst",
                    "employer": "Example Logistics Pty Ltd",
                    "role_type": "Graduate",
                    "source": "Seek",
                    "source_url": "https://jobs.example.com/listing/12345",
                    "status": "Contacted",
                    "applied_on": "2026-11-20",
                    "closes_on": null,
                    "next_step": "Phone screen with the recruiter.",
                    "next_step_due": "2026-12-05",
                    "resume_version_label": null,
                    "notes": null,
                    "created_at": "2026-11-20T09:15:00.123456+11:00",
                    "updated_at": "2026-11-21T14:02:11.654321+11:00",
                    "contacts": [
                      {
                        "contact_id": "contact-uuid-1",
                        "name": "Pat Placeholder",
                        "organisation": "Example Talent Partners",
                        "role": "Recruiter",
                        "email": null,
                        "phone_numbers": [
                          {"phone_number_id": "num-uuid-1", "e164": "+61370102481", "label": "desk"},
                          {"phone_number_id": "num-uuid-2", "e164": "+61491570156", "label": null}
                        ]
                      }
                    ],
                    "documents": [
                      {"document_id": "doc-uuid-1", "title": "Synthetic job ad: Graduate Data Analyst", "kind": "job_ad"}
                    ],
                    "meetings": [
                      {"meeting_id": "mtg-uuid-1", "title": "Synthetic phone screen", "meeting_date": "2026-11-25"}
                    ],
                    "prep_card": null
                  },
                  {
                    "application_id": "app-uuid-2",
                    "role_title": null,
                    "employer": null,
                    "role_type": null,
                    "source": null,
                    "source_url": null,
                    "status": null,
                    "applied_on": null,
                    "closes_on": null,
                    "next_step": null,
                    "next_step_due": null,
                    "resume_version_label": null,
                    "notes": null,
                    "created_at": "2026-11-19T09:15:00+11:00",
                    "updated_at": "2026-11-19T09:15:00+11:00",
                    "contacts": [],
                    "documents": [
                      {"document_id": "doc-uuid-2", "title": null, "kind": null}
                    ],
                    "meetings": [],
                    "prep_card": {"summary": "Synthetic card"}
                  }
                ]
                """.trimIndent(),
            ),
        )

        val timeouts = mutableListOf<Int>()
        val api = buildApi(observedReadTimeouts = timeouts)

        val response = api.sync()

        assertTrue(response.isSuccessful)
        assertEquals(listOf(60_000), timeouts)
        val recorded = server.takeRequest()
        assertEquals("GET", recorded.method)
        assertEquals("/api/sync", recorded.url.encodedPath)
        assertEquals("Bearer synthetic-sync-token", recorded.headers["Authorization"])

        val apps = response.body()!!
        assertEquals(2, apps.size)
        val first = apps[0]
        assertEquals("app-uuid-1", first.applicationId)
        assertEquals("Graduate Data Analyst", first.roleTitle)
        assertEquals("Example Logistics Pty Ltd", first.employer)
        assertEquals("Contacted", first.status)
        assertNull(first.closesOn)
        assertNull(first.resumeVersionLabel)
        assertNull(first.notes)
        assertEquals(1, first.contacts.size)
        assertEquals("+61370102481", first.contacts[0].phoneNumbers[0].e164)
        assertNull(first.contacts[0].phoneNumbers[1].label)
        assertEquals("job_ad", first.documents[0].kind)
        assertEquals("2026-11-25", first.meetings[0].meetingDate)
        assertNull(first.prepCard)

        val second = apps[1]
        assertNull(second.roleTitle)
        assertNull(second.documents[0].kind)
        assertEquals("Synthetic card", second.prepCard!!.jsonObject["summary"]!!.jsonPrimitive.content)
        assertFalse(JsonNull == second.prepCard)
    }

    @Test
    fun `origin guard rejects http, wrong host and wrong port before sending`() = runTest {
        credentialsProvider.token = "synthetic-token"
        val configuredOrigin = server.url("/")

        val wrongTargets = listOf(
            "http://localhost:${server.port}/",
            "https://127.0.0.1:${server.port}/",
            "https://localhost:${redirectTarget.port}/",
        )
        for (target in wrongTargets) {
            val interceptor = NetworkModule.provideCallReadyRequestInterceptor(
                configuredOrigin = configuredOrigin,
                credentialsProvider = credentialsProvider,
                unauthorizedTokenHandler = rejectionHandler,
            )
            val client = testHttpsClient(interceptor)
            val api = retrofit2.Retrofit.Builder()
                .baseUrl(target)
                .client(client)
                .addConverterFactory(json.asConverterFactory("application/json; charset=UTF-8".toMediaType()))
                .build()
                .create(CallReadyApi::class.java)

            val error = runCatching { api.sync() }.exceptionOrNull()
            assertTrue("Expected IOException for $target, got $error", error is IOException)
        }

        assertEquals(0, server.requestCount)
        assertEquals(0, redirectTarget.requestCount)
    }

    @Test
    fun `302 redirects to http localhost, another port or another host are never followed`() = runTest {
        credentialsProvider.token = "synthetic-token"
        val api = buildApi()
        val locations = listOf(
            "http://localhost:8443/api/sync",
            "https://localhost:${redirectTarget.port}/api/sync",
            "https://example.com/api/sync",
        )

        for (location in locations) {
            server.enqueue(
                MockResponse.Builder()
                    .code(302)
                    .addHeader("Location", location)
                    .build(),
            )
            val response = api.sync()
            assertEquals("Expected 302 returned for $location", 302, response.code())
        }

        assertEquals(3, server.requestCount)
        assertEquals(0, redirectTarget.requestCount)
    }

    @Test
    fun `401 on sync triggers onTokenRejected once without retry, while 403 does not`() = runTest {
        credentialsProvider.token = "synthetic-rejected-token"
        server.enqueue(
            MockResponse.Builder()
                .code(401)
                .addHeader("WWW-Authenticate", "Bearer")
                .addHeader("Content-Type", "application/json")
                .body("""{"detail":"This device is not signed in, or its sign-in has ended. Sign in again."}""")
                .build(),
        )
        server.enqueue(
            MockResponse.Builder()
                .code(403)
                .addHeader("Content-Type", "application/json")
                .body("""{"detail":"Forbidden."}""")
                .build(),
        )

        val api = buildApi()

        val first = api.sync()
        assertEquals(401, first.code())
        assertEquals(listOf("synthetic-rejected-token"), rejectionHandler.rejected)

        val second = api.sync()
        assertEquals(403, second.code())
        assertEquals(listOf("synthetic-rejected-token"), rejectionHandler.rejected)
        assertEquals(2, server.requestCount)
    }

    @Test
    fun `unmodified production OkHttpClient rejects untrusted self-signed certificate`() = runTest {
        server.enqueue(MockResponse.Builder().code(201).build())
        val baseUrl = server.url("/").toString()
        val interceptor = NetworkModule.provideCallReadyRequestInterceptor(
            configuredOrigin = server.url("/"),
            credentialsProvider = credentialsProvider,
            unauthorizedTokenHandler = rejectionHandler,
        )
        val productionClient = NetworkModule.provideOkHttpClient(interceptor)
            .newBuilder()
            .dns(localhostIpv4OnlyDns())
            .build()
        val retrofit = NetworkModule.provideRetrofit(baseUrl, productionClient, json)
        val api = NetworkModule.provideCallReadyApi(retrofit)

        val error = runCatching {
            api.signIn(DeviceSignInRequest("applicant@example.com", "SyntheticPw1!", "Pixel 8"))
        }.exceptionOrNull()

        assertTrue("Expected SSLHandshakeException, got $error", error is SSLHandshakeException)
    }

    private fun buildApi(
        observedReadTimeouts: MutableList<Int>? = null,
        observedInvocations: MutableList<String>? = null,
    ): CallReadyApi {
        val baseUrl = server.url("/").toString()
        val interceptor = NetworkModule.provideCallReadyRequestInterceptor(
            configuredOrigin = server.url("/"),
            credentialsProvider = credentialsProvider,
            unauthorizedTokenHandler = rejectionHandler,
        )
        val client = testHttpsClient(interceptor, observedReadTimeouts, observedInvocations)
        val retrofit = NetworkModule.provideRetrofit(baseUrl, client, json)
        return NetworkModule.provideCallReadyApi(retrofit)
    }

    private fun testHttpsClient(
        interceptor: CallReadyRequestInterceptor,
        observedReadTimeouts: MutableList<Int>? = null,
        observedInvocations: MutableList<String>? = null,
    ): OkHttpClient =
        NetworkModule.provideOkHttpClient(interceptor)
            .newBuilder()
            .dns(localhostIpv4OnlyDns())
            .sslSocketFactory(clientSslContext.socketFactory, clientTrustManager)
            .apply {
                if (observedReadTimeouts != null || observedInvocations != null) {
                    addInterceptor { chain ->
                        observedReadTimeouts?.add(chain.readTimeoutMillis())
                        observedInvocations?.add(chain.request().tag(Invocation::class.java)?.toString().orEmpty())
                        chain.proceed(chain.request())
                    }
                }
            }
            .build()

    private fun jsonResponse(code: Int, body: String): MockResponse =
        MockResponse.Builder()
            .code(code)
            .addHeader("Content-Type", "application/json")
            .body(body)
            .build()

    private fun createEphemeralHttpsContexts() {
        val keystoreFile = tempFolder.newFile("mockwebserver.p12")
        keystoreFile.delete()
        val keystorePassword = "test-keystore-pass".toCharArray()
        val keytool = resolveKeytoolPath()
        val process = ProcessBuilder(
            keytool,
            "-genkeypair",
            "-alias", "callready-test",
            "-keyalg", "RSA",
            "-keysize", "2048",
            "-validity", "1",
            "-storetype", "PKCS12",
            "-keystore", keystoreFile.absolutePath,
            "-storepass", String(keystorePassword),
            "-keypass", String(keystorePassword),
            "-dname", "CN=localhost, O=CallReady Test, C=AU",
            "-ext", "SAN=dns:localhost,ip:127.0.0.1",
        ).redirectErrorStream(true).start()
        val output = process.inputStream.bufferedReader().readText()
        val exitCode = process.waitFor()
        assertEquals("keytool failed: $output", 0, exitCode)

        val keyStore = KeyStore.getInstance("PKCS12").apply {
            keystoreFile.inputStream().use { load(it, keystorePassword) }
        }
        val kmf = KeyManagerFactory.getInstance(KeyManagerFactory.getDefaultAlgorithm()).apply {
            init(keyStore, keystorePassword)
        }
        val tmf = TrustManagerFactory.getInstance(TrustManagerFactory.getDefaultAlgorithm()).apply {
            init(keyStore)
        }
        clientTrustManager = tmf.trustManagers.filterIsInstance<X509TrustManager>().first()
        serverSslContext = SSLContext.getInstance("TLS").apply {
            init(kmf.keyManagers, null, null)
        }
        clientSslContext = SSLContext.getInstance("TLS").apply {
            init(null, arrayOf(clientTrustManager), null)
        }
    }

    private fun localhostIpv4OnlyDns(): Dns = Dns { hostname ->
        if (hostname == "localhost") {
            listOf(InetAddress.getByAddress("localhost", byteArrayOf(127, 0, 0, 1)))
        } else {
            Dns.SYSTEM.lookup(hostname)
        }
    }

    private fun resolveKeytoolPath(): String {
        val javaHome = System.getProperty("java.home") ?: error("java.home is not set")
        val exeName = if (System.getProperty("os.name").orEmpty().contains("Windows", ignoreCase = true)) {
            "keytool.exe"
        } else {
            "keytool"
        }
        val candidate = File(javaHome, "bin/$exeName")
        assertTrue("keytool not found at $candidate", candidate.isFile)
        return candidate.absolutePath
    }
}
