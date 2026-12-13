package au.com.callready.data.sync

import android.util.Log
import au.com.callready.data.auth.ActiveSessionSnapshot
import au.com.callready.data.auth.DeviceSessionCoordinator
import au.com.callready.di.IoDispatcher
import java.time.Clock
import java.time.Duration
import java.time.Instant
import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineDispatcher
import kotlinx.coroutines.CoroutineExceptionHandler
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.CoroutineStart
import kotlinx.coroutines.Deferred
import kotlinx.coroutines.NonCancellable
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.async
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext

/**
 * Lifecycle notification invoked by [au.com.callready.data.auth.DefaultAuthRepository.signOut]
 * without introducing a Hilt dependency cycle through [SyncCoordinator].
 */
interface SyncSessionLifecycle {
    suspend fun onSignedOut()
}

/** Non-alarming error categories surfaced on [au.com.callready.ui.auth.SignedInScreen]. */
sealed interface SyncUiError {
    data object NetworkError : SyncUiError
    data object TlsError : SyncUiError
    data object RedirectNotAllowed : SyncUiError
    data object InvalidPayload : SyncUiError
    data object LocalStorageError : SyncUiError
    data class ServerError(val statusCode: Int) : SyncUiError
}

/** Current foreground/background sync status observed by the signed-in UI. */
sealed interface SyncUiStatus {
    data object Idle : SyncUiStatus
    data object Syncing : SyncUiStatus
    data class RateLimited(
        val retryAfterSeconds: Long,
        val reason: SyncThrottleReason,
    ) : SyncUiStatus
    data class Failed(val error: SyncUiError) : SyncUiStatus
}

/** Result returned to [SyncWorker] so it can map WorkManager outcomes cleanly. */
sealed interface BackgroundSyncOutcome {
    data object Success : BackgroundSyncOutcome
    data object Unauthorized : BackgroundSyncOutcome
    data object SignedOut : BackgroundSyncOutcome
    data class RateLimited(val retryAfterSeconds: Long, val attempt: Int) : BackgroundSyncOutcome
    data object TransientFailure : BackgroundSyncOutcome
    data object NonRetryableFailure : BackgroundSyncOutcome
}

/**
 * Coordinates foreground, manual, post-sign-in, and WorkManager sync passes with single-flight
 * coalescing, `429 Retry-After` cooldown tracking, and outbox-before-pull ordering (CR-06, C-12, C-26).
 *
 * Lock discipline:
 * - [passMutex] is a short leaf lock protecting only [activePass] and [ActivePass.highestRetryAttempt].
 * - [scheduleMutex] serializes all cooldown state, [_syncUiStatus], and [SyncWorkScheduler] calls
 *   strictly with [DeviceSessionCoordinator.isSessionStillActive] / `activeSessionSnapshot` checks.
 * - [passMutex] and [scheduleMutex] are NEVER nested.
 */
@Singleton
class SyncCoordinator @Inject constructor(
    private val syncRepository: SyncRepository,
    private val outboxRetryRunner: OutboxRetryRunner,
    private val sessionCoordinator: DeviceSessionCoordinator,
    private val syncWorkScheduler: SyncWorkScheduler,
    private val clock: Clock,
    @param:IoDispatcher private val ioDispatcher: CoroutineDispatcher,
) : SyncSessionLifecycle {

    private sealed interface PassOutcome {
        data class Success(val outboxTransientFailure: Boolean = false) : PassOutcome
        data object Unauthorized : PassOutcome
        data object SignedOut : PassOutcome
        data object NotConfigured : PassOutcome
        data class RateLimited(
            val retryAfterSeconds: Long,
            val reason: SyncThrottleReason,
        ) : PassOutcome
        data object TransientFailure : PassOutcome
        data object NonRetryableFailure : PassOutcome
    }

    private data class ActivePass(
        val sessionGeneration: Long,
        var highestRetryAttempt: Int,
        val deferred: Deferred<PassOutcome>,
    )

    private val coordinatorExceptionHandler = CoroutineExceptionHandler { _, throwable ->
        safeLogWarning("Uncaught SyncCoordinator coroutine failure: ${throwable::class.java.simpleName}")
    }
    private val coordinatorScope = CoroutineScope(
        SupervisorJob() + ioDispatcher + coordinatorExceptionHandler,
    )
    private val passMutex = Mutex()
    private val scheduleMutex = Mutex()

    private var activePass: ActivePass? = null
    private var retryNotBefore: Instant? = null
    private var retryReason: SyncThrottleReason? = null
    private var cooldownGeneration: Long? = null

    private val _syncUiStatus = MutableStateFlow<SyncUiStatus>(SyncUiStatus.Idle)
    val syncUiStatus: StateFlow<SyncUiStatus> = _syncUiStatus.asStateFlow()

    override suspend fun onSignedOut() {
        scheduleMutex.withLock {
            clearCooldownLocked()
            _syncUiStatus.value = SyncUiStatus.Idle
            syncWorkScheduler.cancelAll()
        }
    }

    /**
     * Called when the app transitions from background to foreground. When signed out, returns
     * immediately without initializing WorkManager, Room, or Retrofit.
     */
    suspend fun onAppForegrounded() {
        try {
            val snapshot = sessionCoordinator.activeSessionSnapshot() ?: run {
                scheduleMutex.withLock {
                    if (sessionCoordinator.activeSessionSnapshot() == null) {
                        clearCooldownLocked()
                        _syncUiStatus.value = SyncUiStatus.Idle
                    }
                }
                return
            }
            val shouldSync = scheduleMutex.withLock {
                if (!sessionCoordinator.isSessionStillActive(snapshot)) {
                    false
                } else {
                    syncWorkScheduler.schedulePeriodicSync()
                    currentCooldownRemainingSecondsLocked(snapshot.generation) == null
                }
            }
            if (shouldSync) {
                runSingleFlightPass(
                    snapshot = snapshot,
                    rateLimitRetryAttempt = 0,
                )
            }
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            safeLogWarning("Foreground sync failed: ${e::class.java.simpleName}")
        }
    }

    /** Called immediately after a successful sign-in to schedule periodic sync and pull once. */
    suspend fun onSignedIn() {
        try {
            val snapshot = sessionCoordinator.activeSessionSnapshot() ?: return
            joinPriorSessionPass(snapshot.generation)
            val stillActive = scheduleMutex.withLock {
                if (!sessionCoordinator.isSessionStillActive(snapshot)) {
                    false
                } else {
                    clearCooldownLocked()
                    _syncUiStatus.value = SyncUiStatus.Idle
                    syncWorkScheduler.schedulePeriodicSync()
                    true
                }
            }
            if (stillActive) {
                runSingleFlightPass(
                    snapshot = snapshot,
                    rateLimitRetryAttempt = 0,
                )
            }
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            safeLogWarning("Post-sign-in sync failed: ${e::class.java.simpleName}")
        }
    }

    /** Triggered by the user tapping "Sync now" on the signed-in screen. */
    suspend fun requestManualSync() {
        try {
            val snapshot = sessionCoordinator.activeSessionSnapshot() ?: run {
                scheduleMutex.withLock {
                    if (sessionCoordinator.activeSessionSnapshot() == null) {
                        clearCooldownLocked()
                        _syncUiStatus.value = SyncUiStatus.Idle
                    }
                }
                return
            }
            val running = passMutex.withLock {
                val current = activePass
                if (current != null &&
                    current.sessionGeneration == snapshot.generation &&
                    current.deferred.isActive
                ) {
                    // Leave highestRetryAttempt intact when manual sync joins an active pass.
                    current.deferred
                } else {
                    null
                }
            }
            if (running != null) {
                running.await()
                return
            }
            val inCooldown = scheduleMutex.withLock {
                if (!sessionCoordinator.isSessionStillActive(snapshot)) {
                    return
                }
                val cooldown = currentCooldownRemainingSecondsLocked(snapshot.generation)
                if (cooldown != null) {
                    _syncUiStatus.value = SyncUiStatus.RateLimited(cooldown.first, cooldown.second)
                    true
                } else {
                    false
                }
            }
            if (inCooldown) {
                return
            }
            runSingleFlightPass(
                snapshot = snapshot,
                rateLimitRetryAttempt = 0,
            )
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            safeLogWarning("Manual sync failed: ${e::class.java.simpleName}")
        }
    }

    /** Executed by [SyncWorker] for periodic (`attempt == 0`) or delayed retry (`attempt > 0`) runs. */
    suspend fun runBackgroundSync(rateLimitRetryAttempt: Int): BackgroundSyncOutcome {
        return try {
            val snapshot = sessionCoordinator.activeSessionSnapshot() ?: run {
                scheduleMutex.withLock {
                    if (sessionCoordinator.activeSessionSnapshot() == null) {
                        clearCooldownLocked()
                        _syncUiStatus.value = SyncUiStatus.Idle
                        syncWorkScheduler.cancelAll()
                    }
                }
                return BackgroundSyncOutcome.SignedOut
            }
            if (rateLimitRetryAttempt == 0) {
                val earlyOutcome = scheduleMutex.withLock {
                    when {
                        !sessionCoordinator.isSessionStillActive(snapshot) -> BackgroundSyncOutcome.SignedOut
                        currentCooldownRemainingSecondsLocked(snapshot.generation) != null -> BackgroundSyncOutcome.Success
                        else -> null
                    }
                }
                if (earlyOutcome != null) {
                    return earlyOutcome
                }
            }
            when (
                val outcome = runSingleFlightPass(
                    snapshot = snapshot,
                    rateLimitRetryAttempt = rateLimitRetryAttempt,
                )
            ) {
                is PassOutcome.Success -> if (outcome.outboxTransientFailure) {
                    BackgroundSyncOutcome.TransientFailure
                } else {
                    BackgroundSyncOutcome.Success
                }
                PassOutcome.Unauthorized -> BackgroundSyncOutcome.Unauthorized
                PassOutcome.SignedOut -> BackgroundSyncOutcome.SignedOut
                PassOutcome.NotConfigured -> BackgroundSyncOutcome.NonRetryableFailure
                is PassOutcome.RateLimited -> BackgroundSyncOutcome.RateLimited(
                    retryAfterSeconds = outcome.retryAfterSeconds,
                    attempt = rateLimitRetryAttempt,
                )
                PassOutcome.TransientFailure -> {
                    if (!sessionCoordinator.isSessionStillActive(snapshot)) {
                        BackgroundSyncOutcome.SignedOut
                    } else {
                        BackgroundSyncOutcome.TransientFailure
                    }
                }
                PassOutcome.NonRetryableFailure -> BackgroundSyncOutcome.NonRetryableFailure
            }
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            safeLogWarning("Background sync failed: ${e::class.java.simpleName}")
            if (sessionCoordinator.activeSessionSnapshot() == null) {
                BackgroundSyncOutcome.SignedOut
            } else {
                BackgroundSyncOutcome.NonRetryableFailure
            }
        }
    }

    private suspend fun joinPriorSessionPass(currentGeneration: Long) {
        val existingFromPriorSession = passMutex.withLock {
            val current = activePass
            if (current != null &&
                current.sessionGeneration != currentGeneration &&
                current.deferred.isActive
            ) {
                current.deferred
            } else {
                null
            }
        }
        existingFromPriorSession?.join()
    }

    private suspend fun runSingleFlightPass(
        snapshot: ActiveSessionSnapshot,
        rateLimitRetryAttempt: Int,
    ): PassOutcome {
        joinPriorSessionPass(snapshot.generation)

        val deferred = passMutex.withLock {
            val current = activePass
            if (current != null &&
                current.sessionGeneration == snapshot.generation &&
                current.deferred.isActive
            ) {
                if (rateLimitRetryAttempt > current.highestRetryAttempt) {
                    current.highestRetryAttempt = rateLimitRetryAttempt
                }
                current.deferred
            } else {
                lateinit var holder: ActivePass
                val created = coordinatorScope.async(start = CoroutineStart.LAZY) {
                    try {
                        executePassSafely(snapshot, holder)
                    } finally {
                        withContext(NonCancellable) {
                            passMutex.withLock {
                                if (activePass === holder) {
                                    activePass = null
                                }
                            }
                        }
                    }
                }
                holder = ActivePass(
                    sessionGeneration = snapshot.generation,
                    highestRetryAttempt = rateLimitRetryAttempt,
                    deferred = created,
                )
                activePass = holder
                created.start()
                created
            }
        }
        return deferred.await()
    }

    private suspend fun executePassSafely(
        snapshot: ActiveSessionSnapshot,
        holder: ActivePass,
    ): PassOutcome = try {
        executePass(snapshot, holder)
    } catch (e: CancellationException) {
        throw e
    } catch (e: Exception) {
        safeLogWarning("Sync pass error: ${e::class.java.simpleName}")
        scheduleMutex.withLock {
            if (!sessionCoordinator.isSessionStillActive(snapshot)) {
                PassOutcome.SignedOut
            } else {
                _syncUiStatus.value = SyncUiStatus.Failed(SyncUiError.LocalStorageError)
                PassOutcome.NonRetryableFailure
            }
        }
    }

    private suspend fun executePass(
        snapshot: ActiveSessionSnapshot,
        holder: ActivePass,
    ): PassOutcome {
        val stillActiveAtStart = scheduleMutex.withLock {
            if (!sessionCoordinator.isSessionStillActive(snapshot)) {
                false
            } else {
                _syncUiStatus.value = SyncUiStatus.Syncing
                true
            }
        }
        if (!stillActiveAtStart) {
            return PassOutcome.SignedOut
        }

        val outboxOutcome = outboxRetryRunner.drainOutbox()
        when (outboxOutcome) {
            OutboxDrainOutcome.Unauthorized -> return handleUnauthorized(snapshot)
            OutboxDrainOutcome.SignedOut -> return handleSignedOut()
            OutboxDrainOutcome.NotConfigured -> return handleNotConfigured(snapshot)
            is OutboxDrainOutcome.RateLimited -> return handleRateLimited(
                snapshot = snapshot,
                holder = holder,
                retryAfterSeconds = outboxOutcome.retryAfterSeconds,
                reason = SyncThrottleReason.RateLimit,
            )
            OutboxDrainOutcome.Empty,
            OutboxDrainOutcome.AllProcessed,
            OutboxDrainOutcome.RouteNotConfigured,
            OutboxDrainOutcome.TransientFailure,
            -> Unit
        }

        return when (val cacheOutcome = syncRepository.syncCache()) {
            SyncOutcome.Success -> {
                val outboxFailedTransiently = outboxOutcome == OutboxDrainOutcome.TransientFailure
                val effectiveAttempt = passMutex.withLock { holder.highestRetryAttempt }
                scheduleMutex.withLock {
                    if (!sessionCoordinator.isSessionStillActive(snapshot)) {
                        PassOutcome.SignedOut
                    } else {
                        clearCooldownLocked()
                        _syncUiStatus.value = SyncUiStatus.Idle
                        if (!outboxFailedTransiently) {
                            if (effectiveAttempt > 0) {
                                syncWorkScheduler.cancelCompletedRetryCounterpart(effectiveAttempt)
                            } else {
                                syncWorkScheduler.cancelRetryWork()
                            }
                        }
                        PassOutcome.Success(outboxTransientFailure = outboxFailedTransiently)
                    }
                }
            }
            SyncOutcome.Unauthorized -> handleUnauthorized(snapshot)
            SyncOutcome.SignedOut -> handleSignedOut()
            SyncOutcome.NotConfigured -> handleNotConfigured(snapshot)
            is SyncOutcome.RateLimited -> handleRateLimited(
                snapshot = snapshot,
                holder = holder,
                retryAfterSeconds = cacheOutcome.retryAfterSeconds,
                reason = cacheOutcome.reason,
            )
            SyncOutcome.NetworkError -> handleFailure(snapshot, SyncUiError.NetworkError, PassOutcome.TransientFailure)
            SyncOutcome.TlsError -> handleFailure(snapshot, SyncUiError.TlsError, PassOutcome.NonRetryableFailure)
            SyncOutcome.RedirectNotAllowed -> handleFailure(snapshot, SyncUiError.RedirectNotAllowed, PassOutcome.NonRetryableFailure)
            SyncOutcome.InvalidPayload -> handleFailure(snapshot, SyncUiError.InvalidPayload, PassOutcome.NonRetryableFailure)
            SyncOutcome.LocalStorageError -> handleFailure(snapshot, SyncUiError.LocalStorageError, PassOutcome.NonRetryableFailure)
            is SyncOutcome.ServerError -> {
                val outcome = if (cacheOutcome.statusCode >= 500 || cacheOutcome.statusCode == HTTP_REQUEST_TIMEOUT) {
                    PassOutcome.TransientFailure
                } else {
                    PassOutcome.NonRetryableFailure
                }
                handleFailure(snapshot, SyncUiError.ServerError(cacheOutcome.statusCode), outcome)
            }
        }
    }

    private suspend fun handleUnauthorized(snapshot: ActiveSessionSnapshot): PassOutcome =
        scheduleMutex.withLock {
            val activeGeneration = sessionCoordinator.activeSessionSnapshot()?.generation
            if (activeGeneration == null || activeGeneration == snapshot.generation) {
                clearCooldownLocked()
                _syncUiStatus.value = SyncUiStatus.Idle
                syncWorkScheduler.cancelAll()
            }
            PassOutcome.Unauthorized
        }

    private suspend fun handleSignedOut(): PassOutcome =
        scheduleMutex.withLock {
            if (sessionCoordinator.activeSessionSnapshot() == null) {
                clearCooldownLocked()
                _syncUiStatus.value = SyncUiStatus.Idle
                syncWorkScheduler.cancelAll()
            }
            PassOutcome.SignedOut
        }

    private suspend fun handleNotConfigured(snapshot: ActiveSessionSnapshot): PassOutcome =
        scheduleMutex.withLock {
            if (!sessionCoordinator.isSessionStillActive(snapshot)) {
                PassOutcome.SignedOut
            } else {
                _syncUiStatus.value = SyncUiStatus.Idle
                PassOutcome.NotConfigured
            }
        }

    private suspend fun handleRateLimited(
        snapshot: ActiveSessionSnapshot,
        holder: ActivePass,
        retryAfterSeconds: Long,
        reason: SyncThrottleReason,
    ): PassOutcome {
        val effectiveAttempt = passMutex.withLock { holder.highestRetryAttempt }
        return scheduleMutex.withLock {
            if (!sessionCoordinator.isSessionStillActive(snapshot)) {
                PassOutcome.SignedOut
            } else {
                recordCooldownLocked(
                    sessionGeneration = snapshot.generation,
                    retryAfterSeconds = retryAfterSeconds,
                    reason = reason,
                )
                _syncUiStatus.value = SyncUiStatus.RateLimited(
                    retryAfterSeconds = retryAfterSeconds,
                    reason = reason,
                )
                if (effectiveAttempt < SyncWorkScheduler.MAX_RATE_LIMIT_RETRY_ATTEMPTS) {
                    syncWorkScheduler.scheduleDelayedRetry(
                        delaySeconds = retryAfterSeconds,
                        nextAttempt = effectiveAttempt + 1,
                    )
                }
                PassOutcome.RateLimited(
                    retryAfterSeconds = retryAfterSeconds,
                    reason = reason,
                )
            }
        }
    }

    private suspend fun handleFailure(
        snapshot: ActiveSessionSnapshot,
        uiError: SyncUiError,
        outcome: PassOutcome,
    ): PassOutcome = scheduleMutex.withLock {
        if (!sessionCoordinator.isSessionStillActive(snapshot)) {
            PassOutcome.SignedOut
        } else {
            _syncUiStatus.value = SyncUiStatus.Failed(uiError)
            outcome
        }
    }

    private fun currentCooldownRemainingSecondsLocked(
        currentSessionGeneration: Long,
    ): Pair<Long, SyncThrottleReason>? {
        if (cooldownGeneration != currentSessionGeneration) {
            clearCooldownLocked()
            return null
        }
        val until = retryNotBefore ?: return null
        val now = clock.instant()
        if (!now.isBefore(until)) {
            clearCooldownLocked()
            return null
        }
        val millis = Duration.between(now, until).toMillis()
        val remainingSeconds = ((millis + 999L) / 1_000L).coerceAtLeast(1L)
        return remainingSeconds to (retryReason ?: SyncThrottleReason.RateLimit)
    }

    private fun recordCooldownLocked(
        sessionGeneration: Long,
        retryAfterSeconds: Long,
        reason: SyncThrottleReason,
    ) {
        retryNotBefore = clock.instant().plusSeconds(retryAfterSeconds.coerceAtLeast(1L))
        retryReason = reason
        cooldownGeneration = sessionGeneration
    }

    private fun clearCooldownLocked() {
        retryNotBefore = null
        retryReason = null
        cooldownGeneration = null
    }

    private fun safeLogWarning(message: String) {
        try {
            Log.w(TAG, message)
        } catch (_: Throwable) {
            // Plain-JVM unit tests without Robolectric stub out android.util.Log.
        }
    }

    private companion object {
        const val TAG = "SyncCoordinator"
        const val HTTP_REQUEST_TIMEOUT = 408
    }
}
