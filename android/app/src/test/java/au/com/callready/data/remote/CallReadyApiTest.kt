package au.com.callready.data.remote

import androidx.test.ext.junit.runners.AndroidJUnit4
import au.com.callready.di.NetworkModule
import kotlinx.coroutines.test.runTest
import mockwebserver3.MockResponse
import mockwebserver3.MockWebServer
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith
import retrofit2.HttpException

/**
 * Exercises the production Retrofit wiring from [NetworkModule] (Json config, converter
 * factory, OkHttp client) against a local MockWebServer. No real network is used.
 *
 * This is also the check that kotlinx.serialization 1.9.0 and its compiler plugin work
 * with the project's Kotlin version: the `@Serializable` [HealthResponse] must decode.
 *
 * Runs under Robolectric because OkHttp 5 resolves to its Android artifact
 * (okhttp-android), which calls android.util.Log on start-up. On the plain JVM that hits
 * the unmocked android.jar stub and prints a long stack trace; under Robolectric OkHttp
 * gets a working Android framework, the same platform code path it uses on a device.
 */
@RunWith(AndroidJUnit4::class)
class CallReadyApiTest {

    private lateinit var server: MockWebServer
    private lateinit var api: CallReadyApi

    @Before
    fun setUp() {
        server = MockWebServer()
        server.start()
        val retrofit = NetworkModule.provideRetrofit(
            baseUrl = server.url("/").toString(),
            client = NetworkModule.provideOkHttpClient(),
            json = NetworkModule.provideJson(),
        )
        api = NetworkModule.provideCallReadyApi(retrofit)
    }

    @After
    fun tearDown() {
        server.close()
    }

    @Test
    fun `health sends GET to the health path and decodes the body`() = runTest {
        server.enqueue(jsonResponse("""{"status":"ok"}"""))

        val response = api.health()

        assertEquals(HealthResponse(status = "ok"), response)
        val request = server.takeRequest()
        assertEquals("GET", request.method)
        assertEquals("/health", request.url.encodedPath)
    }

    @Test
    fun `health ignores fields the app does not know about`() = runTest {
        server.enqueue(jsonResponse("""{"status":"ok","version":"0.1.0","extra":{"nested":true}}"""))

        val response = api.health()

        assertEquals(HealthResponse(status = "ok"), response)
    }

    @Test
    fun `health surfaces a non-2xx response as HttpException`() = runTest {
        server.enqueue(MockResponse.Builder().code(503).build())

        val error = runCatching { api.health() }.exceptionOrNull()

        assertTrue("expected HttpException but got $error", error is HttpException)
        assertEquals(503, (error as HttpException).code())
    }

    private fun jsonResponse(body: String): MockResponse = MockResponse.Builder()
        .addHeader("Content-Type", "application/json")
        .body(body)
        .build()
}
