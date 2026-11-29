package au.com.callready.di

import au.com.callready.BuildConfig
import au.com.callready.data.remote.CallReadyApi
import dagger.Module
import dagger.Provides
import dagger.hilt.InstallIn
import dagger.hilt.components.SingletonComponent
import javax.inject.Qualifier
import javax.inject.Singleton
import kotlinx.serialization.json.Json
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
 * Networking graph: Json -> OkHttpClient -> Retrofit -> [CallReadyApi].
 *
 * Nothing on the incoming-call path may depend on anything provided here.
 * Timeouts and the shared-secret auth header are added by the ticket that first
 * calls the backend (S5-1).
 */
@Module
@InstallIn(SingletonComponent::class)
object NetworkModule {

    private val JsonMediaType = "application/json; charset=UTF-8".toMediaType()

    @Provides
    @BackendBaseUrl
    fun provideBackendBaseUrl(): String = BuildConfig.BACKEND_BASE_URL

    @Provides
    @Singleton
    fun provideJson(): Json = Json {
        // The backend may add fields; older app builds must keep working.
        ignoreUnknownKeys = true
    }

    @Provides
    @Singleton
    fun provideOkHttpClient(): OkHttpClient = OkHttpClient.Builder().build()

    @Provides
    @Singleton
    fun provideRetrofit(
        @BackendBaseUrl baseUrl: String,
        client: OkHttpClient,
        json: Json,
    ): Retrofit = Retrofit.Builder()
        .baseUrl(baseUrl)
        .client(client)
        .addConverterFactory(json.asConverterFactory(JsonMediaType))
        .build()

    @Provides
    @Singleton
    fun provideCallReadyApi(retrofit: Retrofit): CallReadyApi = retrofit.create()
}
