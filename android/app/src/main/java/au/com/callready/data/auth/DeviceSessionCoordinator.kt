package au.com.callready.data.auth

import au.com.callready.data.remote.TokenCredentialsProvider
import au.com.callready.data.remote.UnauthorizedTokenHandler
import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock

/**
 * Shared singleton holding [authState] and coordinating reads, writes and 401 rejections against
 * [DeviceTokenStore].
 *
 * Kept below [au.com.callready.data.remote.CallReadyApi] in the dependency graph so OkHttp's
 * interceptor and [DefaultAuthRepository] share one source of truth with zero circular Hilt
 * dependencies.
 */
@Singleton
class DeviceSessionCoordinator @Inject constructor(
    private val tokenStore: DeviceTokenStore,
) : TokenCredentialsProvider, UnauthorizedTokenHandler {

    private val stateLock = Any()
    private val sessionMutex = Mutex()
    private val _authState = MutableStateFlow<AuthState>(AuthState.Loading)

    val authState: StateFlow<AuthState> = _authState.asStateFlow()

    suspend fun refreshFromStorage() {
        sessionMutex.withLock {
            val result = tokenStore.read()
            synchronized(stateLock) {
                when (result) {
                    is TokenReadResult.Present -> {
                        _authState.value = AuthState.SignedIn(
                            deviceId = result.session.deviceId,
                            deviceName = result.session.deviceName,
                        )
                    }
                    TokenReadResult.Absent -> {
                        val current = _authState.value
                        if (current is AuthState.Loading || current is AuthState.SignedIn) {
                            _authState.value = AuthState.SignedOut(reason = null)
                        }
                    }
                    TokenReadResult.Corrupted -> {
                        _authState.value = AuthState.SignedOut(reason = SignOutReason.UnreadableToken)
                    }
                }
            }
        }
    }

    suspend fun saveSignedInSession(session: StoredDeviceSession) {
        sessionMutex.withLock {
            tokenStore.write(session)
            synchronized(stateLock) {
                _authState.value = AuthState.SignedIn(
                    deviceId = session.deviceId,
                    deviceName = session.deviceName,
                )
            }
        }
    }

    suspend fun clearTokenOnly() {
        sessionMutex.withLock {
            tokenStore.clear()
        }
    }

    fun markSignedOutByUser() {
        synchronized(stateLock) {
            _authState.value = AuthState.SignedOut(reason = SignOutReason.SignedOutByUser)
        }
    }

    override fun currentTokenBlocking(): String? = synchronized(stateLock) {
        when (val result = tokenStore.readIfUninitializedBlocking()) {
            is TokenReadResult.Present -> {
                if (_authState.value is AuthState.Loading) {
                    _authState.value = AuthState.SignedIn(
                        deviceId = result.session.deviceId,
                        deviceName = result.session.deviceName,
                    )
                }
                result.session.token
            }
            TokenReadResult.Absent -> {
                if (_authState.value is AuthState.Loading) {
                    _authState.value = AuthState.SignedOut(reason = null)
                }
                null
            }
            TokenReadResult.Corrupted -> {
                _authState.value = AuthState.SignedOut(reason = SignOutReason.UnreadableToken)
                null
            }
        }
    }

    override fun onTokenRejected(rejectedToken: String) {
        synchronized(stateLock) {
            if (tokenStore.clearIfTokenMatchesBlocking(rejectedToken)) {
                _authState.value = AuthState.SignedOut(reason = SignOutReason.TokenRejected)
            }
        }
    }
}
