package au.com.callready.data.remote

import retrofit2.Response
import retrofit2.http.Body
import retrofit2.http.GET
import retrofit2.http.POST

/**
 * Marks a [CallReadyApi] method that authenticates with the stored `Authorization: Bearer` token.
 * Methods without this annotation must never receive a Bearer header.
 */
@Target(AnnotationTarget.FUNCTION)
@Retention(AnnotationRetention.RUNTIME)
annotation class RequiresDeviceToken

/**
 * Marks a [CallReadyApi] method that needs a 60-second read timeout instead of the 10-second default
 * (C-24 ruling 7, because `GET /api/sync` can exceed 10 seconds to first byte at account limits).
 */
@Target(AnnotationTarget.FUNCTION)
@Retention(AnnotationRetention.RUNTIME)
annotation class SyncReadTimeout

/**
 * Retrofit description of the CallReady backend routes used by CR-06 (`backend/docs/api-contract.md`).
 *
 * Paths are relative (no leading slash) so they resolve against the configured base URL,
 * including any path prefix it has.
 *
 * Never call this from the incoming-call path: call screening is local-only (SPEC section 6).
 */
interface CallReadyApi {

    /** `POST /api/auth/device-token`: anonymous sign-in with email, password and device label. */
    @POST("api/auth/device-token")
    suspend fun signIn(@Body body: DeviceSignInRequest): Response<DeviceTokenResponse>

    /** `POST /api/auth/device-token/revoke`: revokes the calling device token (204 No Content). */
    @RequiresDeviceToken
    @POST("api/auth/device-token/revoke")
    suspend fun revokeDeviceToken(): Response<Unit>

    /** `GET /api/sync`: full cache snapshot of applications, contacts, numbers, links and prep cards. */
    @RequiresDeviceToken
    @SyncReadTimeout
    @GET("api/sync")
    suspend fun sync(): Response<List<SyncApplicationDto>>
}
