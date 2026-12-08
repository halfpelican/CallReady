package au.com.callready.data.remote

import java.io.IOException
import java.util.concurrent.TimeUnit
import okhttp3.HttpUrl
import okhttp3.Interceptor
import okhttp3.Response
import retrofit2.Invocation

/** Supplies the current device Bearer token synchronously for OkHttp requests. */
interface TokenCredentialsProvider {
    fun currentTokenBlocking(): String?
}

/** Handles `401` rejections on token-authenticated routes (other than self-revoke). */
interface UnauthorizedTokenHandler {
    fun onTokenRejected(rejectedToken: String)
}

/**
 * Application interceptor enforcing CallReady's transport, token-scoping and timeout rules (C-02,
 * C-21 S4-2 item 5, C-24 rulings 5-7):
 *
 * 1. Blocks any request whose target is not `https` matching [configuredOrigin]'s host and port.
 * 2. Attaches `Authorization: Bearer <token>` ONLY to [CallReadyApi] methods annotated with
 *    [RequiresDeviceToken], and removes any `Authorization` header elsewhere.
 * 3. Applies a 60-second read timeout to methods annotated with [SyncReadTimeout].
 * 4. Calls [unauthorizedTokenHandler] on `401` for token routes other than `revokeDeviceToken`,
 *    without retrying, and never treats `403` as a sign-out.
 */
class CallReadyRequestInterceptor(
    private val configuredOrigin: HttpUrl,
    private val credentialsProvider: TokenCredentialsProvider,
    private val unauthorizedTokenHandler: UnauthorizedTokenHandler,
) : Interceptor {

    init {
        require(configuredOrigin.scheme == "https") {
            "Configured origin must use HTTPS"
        }
    }

    override fun intercept(chain: Interceptor.Chain): Response {
        val original = chain.request()
        if (original.url.scheme != "https" ||
            original.url.host != configuredOrigin.host ||
            original.url.port != configuredOrigin.port
        ) {
            throw IOException("Request blocked: target does not match configured HTTPS origin.")
        }

        val method = original.tag(Invocation::class.java)?.method()
        val requiresToken = method?.isAnnotationPresent(RequiresDeviceToken::class.java) == true
        val isSyncTimeout = method?.isAnnotationPresent(SyncReadTimeout::class.java) == true
        val isSelfRevoke = method?.declaringClass == CallReadyApi::class.java &&
            method.name == SELF_REVOKE_METHOD_NAME

        val sentToken = if (requiresToken) {
            credentialsProvider.currentTokenBlocking()?.takeIf { it.isNotBlank() }
        } else {
            null
        }

        val updatedRequest = original.newBuilder().apply {
            if (sentToken != null) {
                header(HEADER_AUTHORIZATION, "$BEARER_PREFIX$sentToken")
            } else {
                removeHeader(HEADER_AUTHORIZATION)
            }
        }.build()

        val effectiveChain = if (isSyncTimeout) {
            chain.withReadTimeout(SYNC_READ_TIMEOUT_SECONDS, TimeUnit.SECONDS)
        } else {
            chain
        }

        val response = effectiveChain.proceed(updatedRequest)

        if (requiresToken && !isSelfRevoke && sentToken != null && response.code == HTTP_UNAUTHORIZED) {
            unauthorizedTokenHandler.onTokenRejected(sentToken)
        }

        return response
    }

    companion object {
        const val SYNC_READ_TIMEOUT_SECONDS = 60
        private const val HEADER_AUTHORIZATION = "Authorization"
        private const val BEARER_PREFIX = "Bearer "
        private const val HTTP_UNAUTHORIZED = 401
        private const val SELF_REVOKE_METHOD_NAME = "revokeDeviceToken"
    }
}
