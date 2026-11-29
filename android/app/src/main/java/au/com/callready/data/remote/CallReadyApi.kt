package au.com.callready.data.remote

import retrofit2.http.GET

/**
 * Retrofit description of the CallReady backend (SPEC section 7).
 *
 * Paths are relative (no leading slash) so they resolve against the configured
 * base URL, including any path prefix it has.
 *
 * Never call this from the incoming-call path: call screening is local-only.
 */
interface CallReadyApi {
    /** `GET /health`: liveness check. */
    @GET("health")
    suspend fun health(): HealthResponse
}
