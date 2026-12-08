package au.com.callready.di

import au.com.callready.BuildConfig
import au.com.callready.data.remote.CallReadyApi
import au.com.callready.data.remote.CallReadyRequestInterceptor
import au.com.callready.data.remote.TokenCredentialsProvider
import au.com.callready.data.remote.UnauthorizedTokenHandler
import dagger.Module
import dagger.Provides
import dagger.hilt.InstallIn
import dagger.hilt.components.SingletonComponent
import java.util.concurrent.TimeUnit
import javax.inject.Qualifier
import javax.inject.Singleton
import kotlinx.serialization.json.Json
import okhttp3.ConnectionSpec
import okhttp3.HttpUrl
import okhttp3.HttpUrl.Companion.toHttpUrl
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import retrofit2.Retrofit
import retrofit2.converter.kotlinx.serialization.asConverterFactory
import retrofit2.create

/** Marks the backend base URL string so it cannot be confused with any other String binding. */
@Qualifier
@Retention(AnnotationRetention.BINARY)
annotation class BackendBaseUrl

/**
 * Networking graph: Json -> [CallReadyRequestInterceptor] -> OkHttpClient -> Retrofit -> [CallReadyApi].
 *
 * Nothing on the incoming-call path may depend on anything provided here (SPEC section 6).
 *
 * Transport rules (C-02, C-21, C-24):
 * - HTTPS only, validated against the configured origin on every request.
 * - Redirects disabled globally (`followRedirects(false)` and `followSslRedirects(false)`).
 * - 10 s connect/read/write defaults; `@SyncReadTimeout` extends read timeout to 60 s per call.
 * - No `HttpLoggingInterceptor`, no `Authenticator`, and no `CookieJar`.
 * - Per-device Bearer tokens are attached only to routes annotated `@RequiresDeviceToken`.
 */
@Module
@InstallIn(SingletonComponent::class)
object NetworkModule {

    private const val DEFAULT_TIMEOUT_SECONDS = 10L
    private val JsonMediaType = "application/json; charset=UTF-8".toMediaType()

    @Provides
    @BackendBaseUrl
    fun provideBackendBaseUrl(): String = BuildConfig.BACKEND_BASE_URL

    @Provides
    @Singleton
    fun provideConfiguredOrigin(@BackendBaseUrl baseUrl: String): HttpUrl {
        val origin = baseUrl.toHttpUrl()
        require(origin.scheme == "https") { "Backend base URL must use HTTPS" }
        return origin
    }

    @Provides
    @Singleton
    fun provideJson(): Json = Json {
        // The backend may add fields; older app builds must keep working.
        ignoreUnknownKeys = true
    }

    @Provides
    @Singleton
    fun provideCallReadyRequestInterceptor(
        configuredOrigin: HttpUrl,
        credentialsProvider: TokenCredentialsProvider,
        unauthorizedTokenHandler: UnauthorizedTokenHandler,
    ): CallReadyRequestInterceptor = CallReadyRequestInterceptor(
        configuredOrigin = configuredOrigin,
        credentialsProvider = credentialsProvider,
        unauthorizedTokenHandler = unauthorizedTokenHandler,
    )

    @Provides
    @Singleton
    fun provideOkHttpClient(
        requestInterceptor: CallReadyRequestInterceptor,
    ): OkHttpClient = OkHttpClient.Builder()
        .connectionSpecs(listOf(ConnectionSpec.MODERN_TLS))
        .followRedirects(false)
        .followSslRedirects(false)
        .connectTimeout(DEFAULT_TIMEOUT_SECONDS, TimeUnit.SECONDS)
        .readTimeout(DEFAULT_TIMEOUT_SECONDS, TimeUnit.SECONDS)
        .writeTimeout(DEFAULT_TIMEOUT_SECONDS, TimeUnit.SECONDS)
        .addInterceptor(requestInterceptor)
        .build()

    @Provides
    @Singleton
    fun provideRetrofit(
        @BackendBaseUrl baseUrl: String,
        client: OkHttpClient,
        json: Json,
    ): Retrofit {
        val origin = baseUrl.toHttpUrl()
        require(origin.scheme == "https") { "Backend base URL must use HTTPS" }
        return Retrofit.Builder()
            .baseUrl(baseUrl)
            .client(client)
            .addConverterFactory(json.asConverterFactory(JsonMediaType))
            .build()
    }

    @Provides
    @Singleton
    fun provideCallReadyApi(retrofit: Retrofit): CallReadyApi = retrofit.create()
}
