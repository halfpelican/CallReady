package au.com.callready.data.sync

import android.util.Log
import au.com.callready.data.auth.DefaultAuthRepository
import au.com.callready.data.auth.DeviceSessionCoordinator
import au.com.callready.data.local.WriteTransactionRunner
import au.com.callready.data.local.dao.CallLogDao
import au.com.callready.data.remote.ApiErrorParser
import au.com.callready.di.IoDispatcher
import java.time.Clock
import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineDispatcher
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import okhttp3.HttpUrl

/** Summary of a single outbox drain pass across deliverable `call_log` entries. */
sealed interface OutboxDrainOutcome {
    data object Empty : OutboxDrainOutcome
    data object AllProcessed : OutboxDrainOutcome
    data object NotConfigured : OutboxDrainOutcome
    data object SignedOut : OutboxDrainOutcome
    data object Unauthorized : OutboxDrainOutcome
    data class RateLimited(val retryAfterSeconds: Long) : OutboxDrainOutcome
    data object TransientFailure : OutboxDrainOutcome
    data object RouteNotConfigured : OutboxDrainOutcome
}

/** Drains deliverable outbox notes oldest-first under the C-12 retry and refusal rules. */
interface OutboxRetryRunner {
    suspend fun drainOutbox(): OutboxDrainOutcome
}

@Singleton
class DefaultOutboxRetryRunner @Inject constructor(
    private val callLogDao: CallLogDao,
    private val writeTransactionRunner: WriteTransactionRunner,
    private val sender: OutboxNoteSender,
    private val sessionCoordinator: DeviceSessionCoordinator,
    private val configuredOrigin: HttpUrl,
    private val clock: Clock,
    @param:IoDispatcher private val ioDispatcher: CoroutineDispatcher,
) : OutboxRetryRunner {

    private val drainMutex = Mutex()

    override suspend fun drainOutbox(): OutboxDrainOutcome = drainMutex.withLock {
        withContext(ioDispatcher) {
            if (configuredOrigin.host.equals(DefaultAuthRepository.UNCONFIGURED_HOST, ignoreCase = true)) {
                return@withContext OutboxDrainOutcome.NotConfigured
            }
            val initialSnapshot = sessionCoordinator.activeSessionSnapshot()
                ?: return@withContext OutboxDrainOutcome.SignedOut

            val deliverable = try {
                callLogDao.getDeliverable()
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                safeLogWarning("Outbox storage failure: ${e::class.java.simpleName}")
                return@withContext OutboxDrainOutcome.TransientFailure
            }
            if (deliverable.isEmpty()) {
                return@withContext OutboxDrainOutcome.Empty
            }

            for (note in deliverable) {
                if (!sessionCoordinator.isSessionStillActive(initialSnapshot)) {
                    return@withContext OutboxDrainOutcome.SignedOut
                }

                val sendResult = try {
                    sender.send(note)
                } catch (e: CancellationException) {
                    throw e
                } catch (e: Exception) {
                    // Never log note contents or CallLogEntity.toString(); log only class name (C-12).
                    safeLogWarning("Outbox note send failed: ${e::class.java.simpleName}")
                    OutboxSendResult.TransientFailure
                }

                when (sendResult) {
                    OutboxSendResult.Accepted -> {
                        try {
                            callLogDao.deleteById(note.id)
                        } catch (e: CancellationException) {
                            throw e
                        } catch (e: Exception) {
                            safeLogWarning("Outbox storage failure: ${e::class.java.simpleName}")
                            return@withContext OutboxDrainOutcome.TransientFailure
                        }
                    }
                    is OutboxSendResult.PermanentRefusal -> {
                        val attemptedAt = clock.instant()
                        try {
                            writeTransactionRunner.inWriteTransaction {
                                callLogDao.recordAttempt(note.id, attemptedAt)
                                callLogDao.markRefused(note.id)
                            }
                        } catch (e: CancellationException) {
                            throw e
                        } catch (e: Exception) {
                            safeLogWarning("Outbox storage failure: ${e::class.java.simpleName}")
                            return@withContext OutboxDrainOutcome.TransientFailure
                        }
                    }
                    OutboxSendResult.TransientFailure -> {
                        if (!sessionCoordinator.isSessionStillActive(initialSnapshot)) {
                            return@withContext OutboxDrainOutcome.SignedOut
                        }
                        try {
                            callLogDao.recordAttempt(note.id, clock.instant())
                        } catch (e: CancellationException) {
                            throw e
                        } catch (e: Exception) {
                            safeLogWarning("Outbox storage failure: ${e::class.java.simpleName}")
                        }
                        return@withContext OutboxDrainOutcome.TransientFailure
                    }
                    is OutboxSendResult.RateLimited -> {
                        if (!sessionCoordinator.isSessionStillActive(initialSnapshot)) {
                            return@withContext OutboxDrainOutcome.SignedOut
                        }
                        try {
                            callLogDao.recordAttempt(note.id, clock.instant())
                        } catch (e: CancellationException) {
                            throw e
                        } catch (e: Exception) {
                            safeLogWarning("Outbox storage failure: ${e::class.java.simpleName}")
                        }
                        val delaySeconds = (
                            sendResult.retryAfterSeconds?.takeIf { it > 0L }
                                ?: ApiErrorParser.DEFAULT_SYNC_RETRY_AFTER_SECONDS
                            ).coerceAtMost(DefaultSyncRepository.MAX_RETRY_AFTER_SECONDS)
                        return@withContext OutboxDrainOutcome.RateLimited(delaySeconds)
                    }
                    OutboxSendResult.Unauthorized -> {
                        return@withContext OutboxDrainOutcome.Unauthorized
                    }
                    OutboxSendResult.RouteNotConfigured -> {
                        return@withContext OutboxDrainOutcome.RouteNotConfigured
                    }
                }
            }

            OutboxDrainOutcome.AllProcessed
        }
    }

    private fun safeLogWarning(message: String) {
        try {
            Log.w(TAG, message)
        } catch (_: Throwable) {
            // Plain-JVM unit tests without Robolectric stub out android.util.Log.
        }
    }

    companion object {
        private const val TAG = "OutboxRetryRunner"
    }
}
