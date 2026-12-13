package au.com.callready.data.auth

import au.com.callready.data.remote.TokenCredentialsProvider
import au.com.callready.data.remote.UnauthorizedTokenHandler
import au.com.callready.di.IoDispatcher
import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.CoroutineDispatcher
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.withContext

/**
 * Snapshot of an active signed-in session used to detect whether sign-out or token rejection
 * occurred while an operation (such as a sync HTTP request) was in flight.
 */
data class ActiveSessionSnapshot(
    val generation: Long,
    val token: String,
) {
    override fun toString(): String = "ActiveSessionSnapshot(generation=$generation, token=redacted)"
}

/**
 * Shared singleton holding [authState] and coordinating reads, writes and 401 rejections against
 * [DeviceTokenStore].
 *
 * All storage I/O and [_authState] transitions share [stateLock] (lock hierarchy strictly
 * `stateLock -> tokenStore.lock`), eliminating split-lock windows between startup storage reads,
 * sign-in writes, sign-out clears, and OkHttp 401 token rejections.
 *
 * Kept below [au.com.callready.data.remote.CallReadyApi] in the dependency graph so OkHttp's
 * interceptor, [DefaultAuthRepository], and sync components share one source of truth with zero
 * circular Hilt dependencies.
 */
@Singleton
class DeviceSessionCoordinator @Inject constructor(
    private val tokenStore: DeviceTokenStore,
    @param:IoDispatcher private val ioDispatcher: CoroutineDispatcher,
) : TokenCredentialsProvider, UnauthorizedTokenHandler {

    private val stateLock = Any()
    private var sessionGeneration: Long = 0L
    private val _authState = MutableStateFlow<AuthState>(AuthState.Loading)

    val authState: StateFlow<AuthState> = _authState.asStateFlow()

    suspend fun refreshFromStorage() {
        withContext(ioDispatcher) {
            synchronized(stateLock) {
                applyStorageReadResultLocked(tokenStore.readBlocking())
            }
        }
    }

    suspend fun saveSignedInSession(session: StoredDeviceSession) {
        withContext(ioDispatcher) {
            synchronized(stateLock) {
                tokenStore.writeBlocking(session)
                sessionGeneration++
                _authState.value = AuthState.SignedIn(
                    deviceId = session.deviceId,
                    deviceName = session.deviceName,
                )
            }
        }
    }

    suspend fun clearTokenOnly() {
        withContext(ioDispatcher) {
            synchronized(stateLock) {
                tokenStore.clearBlocking()
                sessionGeneration++
            }
        }
    }

    suspend fun markSignedOutByUser() {
        withContext(ioDispatcher) {
            synchronized(stateLock) {
                sessionGeneration++
                _authState.value = AuthState.SignedOut(reason = SignOutReason.SignedOutByUser)
            }
        }
    }

    suspend fun activeSessionSnapshot(): ActiveSessionSnapshot? =
        withContext(ioDispatcher) {
            synchronized(stateLock) {
                when (val result = tokenStore.readIfUninitializedBlocking()) {
                    is TokenReadResult.Present -> {
                        if (_authState.value is AuthState.Loading) {
                            _authState.value = AuthState.SignedIn(
                                deviceId = result.session.deviceId,
                                deviceName = result.session.deviceName,
                            )
                        }
                        if (_authState.value is AuthState.SignedIn) {
                            ActiveSessionSnapshot(
                                generation = sessionGeneration,
                                token = result.session.token,
                            )
                        } else {
                            null
                        }
                    }
                    TokenReadResult.Absent -> {
                        transitionToAbsentLocked()
                        null
                    }
                    TokenReadResult.Corrupted -> {
                        transitionToCorruptedLocked()
                        null
                    }
                }
            }
        }

    suspend fun isSessionStillActive(snapshot: ActiveSessionSnapshot): Boolean =
        withContext(ioDispatcher) {
            synchronized(stateLock) {
                if (sessionGeneration != snapshot.generation) {
                    return@synchronized false
                }
                if (_authState.value !is AuthState.SignedIn) {
                    return@synchronized false
                }
                val current = tokenStore.readIfUninitializedBlocking()
                current is TokenReadResult.Present && current.session.token == snapshot.token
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
                if (_authState.value is AuthState.SignedIn) {
                    result.session.token
                } else {
                    null
                }
            }
            TokenReadResult.Absent -> {
                transitionToAbsentLocked()
                null
            }
            TokenReadResult.Corrupted -> {
                transitionToCorruptedLocked()
                null
            }
        }
    }

    override fun onTokenRejected(rejectedToken: String) {
        synchronized(stateLock) {
            if (tokenStore.clearIfTokenMatchesBlocking(rejectedToken)) {
                sessionGeneration++
                _authState.value = AuthState.SignedOut(reason = SignOutReason.TokenRejected)
            }
        }
    }

    private fun applyStorageReadResultLocked(result: TokenReadResult) {
        when (result) {
            is TokenReadResult.Present -> {
                if (_authState.value is AuthState.SignedOut) {
                    sessionGeneration++
                }
                _authState.value = AuthState.SignedIn(
                    deviceId = result.session.deviceId,
                    deviceName = result.session.deviceName,
                )
            }
            TokenReadResult.Absent -> transitionToAbsentLocked()
            TokenReadResult.Corrupted -> transitionToCorruptedLocked()
        }
    }

    private fun transitionToAbsentLocked() {
        val current = _authState.value
        if (current is AuthState.Loading || current is AuthState.SignedIn) {
            sessionGeneration++
            _authState.value = AuthState.SignedOut(reason = null)
        }
    }

    private fun transitionToCorruptedLocked() {
        sessionGeneration++
        _authState.value = AuthState.SignedOut(reason = SignOutReason.UnreadableToken)
    }
}
