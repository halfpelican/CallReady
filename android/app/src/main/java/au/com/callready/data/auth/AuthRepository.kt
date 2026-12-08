package au.com.callready.data.auth

import android.util.Log
import au.com.callready.data.local.WriteTransactionRunner
import au.com.callready.data.local.dao.ApplicationDao
import au.com.callready.data.local.dao.CallLogDao
import au.com.callready.data.local.dao.SyncStateDao
import au.com.callready.data.remote.ApiErrorParser
import au.com.callready.data.remote.CallReadyApi
import au.com.callready.data.remote.DeviceSignInRequest
import au.com.callready.di.IoDispatcher
import java.io.IOException
import java.security.GeneralSecurityException
import java.security.ProviderException
import java.security.cert.CertificateException
import java.time.Instant
import javax.inject.Inject
import javax.inject.Singleton
import javax.net.ssl.SSLException
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineDispatcher
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.withContext
import kotlinx.serialization.SerializationException
import okhttp3.HttpUrl

/**
 * Current authentication state of this device. Never contains raw tokens or passwords.
 */
sealed interface AuthState {
    data object Loading : AuthState
    data class SignedOut(val reason: SignOutReason? = null) : AuthState
    data class SignedIn(
        val deviceId: String,
        val deviceName: String,
    ) : AuthState
}

/** Explains why the user is on the sign-in screen after previously signing in or failing token read. */
enum class SignOutReason {
    SignedOutByUser,
    TokenRejected,
    UnreadableToken,
}

/** Result of an explicit sign-in attempt against `POST /api/auth/device-token`. */
sealed interface SignInResult {
    data class Success(val deviceId: String, val deviceName: String) : SignInResult

    data class ValidationError(
        val emailErrors: List<String> = emptyList(),
        val passwordErrors: List<String> = emptyList(),
        val deviceNameErrors: List<String> = emptyList(),
        val generalError: String? = null,
    ) : SignInResult

    data object InvalidCredentials : SignInResult

    data class AccountLocked(val retryAfterSeconds: Int?) : SignInResult

    data object TooManyDevices : SignInResult

    data class RateLimited(val retryAfterSeconds: Long?) : SignInResult

    data class UnexpectedServerError(val statusCode: Int) : SignInResult

    data object RedirectNotAllowed : SignInResult

    data object TlsError : SignInResult

    data object NetworkError : SignInResult

    data object StorageError : SignInResult

    data object ServerNotConfigured : SignInResult
}

/** Coordinates device token sign-in, sign-out and storage state (C-02, C-12, C-24). */
interface AuthRepository {
    val authState: StateFlow<AuthState>
    fun observeUnsentNoteCount(): Flow<Int>
    fun observeLastSyncedAt(): Flow<Instant?>
    suspend fun refreshFromStorage()
    suspend fun signIn(email: String, password: String, deviceName: String): SignInResult
    suspend fun signOut()
    fun onTokenRejected(rejectedToken: String)
}

@Singleton
class DefaultAuthRepository @Inject constructor(
    private val api: CallReadyApi,
    private val sessionCoordinator: DeviceSessionCoordinator,
    private val apiErrorParser: ApiErrorParser,
    private val configuredOrigin: HttpUrl,
    private val writeTransactionRunner: WriteTransactionRunner,
    private val applicationDao: ApplicationDao,
    private val callLogDao: CallLogDao,
    private val syncStateDao: SyncStateDao,
    @param:IoDispatcher private val ioDispatcher: CoroutineDispatcher,
) : AuthRepository {

    override val authState: StateFlow<AuthState> = sessionCoordinator.authState

    override fun observeUnsentNoteCount(): Flow<Int> =
        callLogDao.observeAll().map { it.size }

    override fun observeLastSyncedAt(): Flow<Instant?> =
        syncStateDao.observe().map { it?.lastSucceededAt }

    override suspend fun refreshFromStorage() {
        sessionCoordinator.refreshFromStorage()
    }

    override suspend fun signIn(
        email: String,
        password: String,
        deviceName: String,
    ): SignInResult {
        if (configuredOrigin.host.equals(UNCONFIGURED_HOST, ignoreCase = true)) {
            return SignInResult.ServerNotConfigured
        }

        val request = DeviceSignInRequest(
            email = email.trim(),
            password = password,
            deviceName = deviceName.trim(),
        )

        val response = try {
            api.signIn(request)
        } catch (e: CancellationException) {
            throw e
        } catch (e: SSLException) {
            safeLogWarning("Device sign-in TLS failure: ${e::class.java.simpleName}")
            return SignInResult.TlsError
        } catch (e: IOException) {
            safeLogWarning("Device sign-in I/O failure: ${e::class.java.simpleName}")
            return if (hasTlsCause(e)) SignInResult.TlsError else SignInResult.NetworkError
        } catch (e: SerializationException) {
            safeLogWarning("Device sign-in parse failure: ${e::class.java.simpleName}")
            return SignInResult.UnexpectedServerError(statusCode = 0)
        }

        if (response.isSuccessful) {
            val body = response.body()
            if (body == null ||
                body.token.isBlank() ||
                body.device.id.isBlank() ||
                body.device.name.isBlank()
            ) {
                return SignInResult.UnexpectedServerError(response.code())
            }
            return try {
                sessionCoordinator.saveSignedInSession(
                    StoredDeviceSession(
                        token = body.token,
                        deviceId = body.device.id,
                        deviceName = body.device.name,
                    ),
                )
                SignInResult.Success(deviceId = body.device.id, deviceName = body.device.name)
            } catch (e: CancellationException) {
                throw e
            } catch (e: GeneralSecurityException) {
                safeLogWarning("Device token save failed: ${e::class.java.simpleName}")
                SignInResult.StorageError
            } catch (e: ProviderException) {
                safeLogWarning("Device token save failed: ${e::class.java.simpleName}")
                SignInResult.StorageError
            } catch (e: IOException) {
                safeLogWarning("Device token save failed: ${e::class.java.simpleName}")
                SignInResult.StorageError
            } catch (e: IllegalArgumentException) {
                safeLogWarning("Device token save failed: ${e::class.java.simpleName}")
                SignInResult.StorageError
            }
        }

        val rawError = runCatching { response.errorBody()?.string() }.getOrNull()
        return when (val code = response.code()) {
            400 -> {
                val parsed = apiErrorParser.parseValidationError(rawError)
                if (parsed.emailErrors.isEmpty() &&
                    parsed.passwordErrors.isEmpty() &&
                    parsed.deviceNameErrors.isEmpty() &&
                    parsed.generalError == null
                ) {
                    SignInResult.UnexpectedServerError(code)
                } else {
                    SignInResult.ValidationError(
                        emailErrors = parsed.emailErrors,
                        passwordErrors = parsed.passwordErrors,
                        deviceNameErrors = parsed.deviceNameErrors,
                        generalError = parsed.generalError,
                    )
                }
            }
            401 -> SignInResult.InvalidCredentials
            403 -> {
                val coded = apiErrorParser.parseCodedError(rawError)
                if (coded.code == ApiErrorParser.CODE_ACCOUNT_LOCKED) {
                    SignInResult.AccountLocked(coded.retryAfterSeconds)
                } else {
                    SignInResult.UnexpectedServerError(code)
                }
            }
            409 -> {
                val coded = apiErrorParser.parseCodedError(rawError)
                if (coded.code == ApiErrorParser.CODE_TOO_MANY_DEVICES) {
                    SignInResult.TooManyDevices
                } else {
                    SignInResult.UnexpectedServerError(code)
                }
            }
            429 -> {
                val rate = apiErrorParser.parseRateLimit(response.headers(), rawError)
                SignInResult.RateLimited(rate.retryAfterSeconds)
            }
            in 300..399 -> SignInResult.RedirectNotAllowed
            else -> SignInResult.UnexpectedServerError(code)
        }
    }

    override suspend fun signOut() {
        val hasToken = withContext(ioDispatcher) {
            sessionCoordinator.currentTokenBlocking() != null
        }
        if (hasToken && !configuredOrigin.host.equals(UNCONFIGURED_HOST, ignoreCase = true)) {
            try {
                api.revokeDeviceToken()
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                // Offline or server failure must never block local sign-out (C-02).
                safeLogWarning("Device token revoke failed: ${e::class.java.simpleName}")
            }
        }

        sessionCoordinator.clearTokenOnly()
        writeTransactionRunner.inWriteTransaction {
            applicationDao.deleteAllSynced()
            syncStateDao.clear()
        }
        sessionCoordinator.markSignedOutByUser()
    }

    override fun onTokenRejected(rejectedToken: String) {
        sessionCoordinator.onTokenRejected(rejectedToken)
    }

    private fun hasTlsCause(error: Throwable): Boolean {
        val queue = ArrayDeque<Throwable>()
        val visited = HashSet<Throwable>()
        queue.add(error)
        while (queue.isNotEmpty() && visited.size < MAX_EXCEPTION_NODES) {
            val current = queue.removeFirst()
            if (!visited.add(current)) continue
            if (current is SSLException || current is CertificateException) {
                return true
            }
            current.cause?.let { queue.add(it) }
            current.suppressedExceptions.forEach { queue.add(it) }
        }
        return false
    }

    private fun safeLogWarning(message: String) {
        try {
            Log.w(TAG, message)
        } catch (_: Throwable) {
            // Plain-JVM unit tests without Robolectric stub out android.util.Log.
        }
    }

    companion object {
        const val UNCONFIGURED_HOST = "backend.invalid"
        private const val TAG = "AuthRepository"
        private const val MAX_EXCEPTION_NODES = 16
    }
}
