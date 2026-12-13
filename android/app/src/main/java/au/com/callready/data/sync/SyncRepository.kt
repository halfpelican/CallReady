package au.com.callready.data.sync

import android.util.Log
import au.com.callready.data.auth.ActiveSessionSnapshot
import au.com.callready.data.auth.DefaultAuthRepository
import au.com.callready.data.auth.DeviceSessionCoordinator
import au.com.callready.data.local.CacheWriteCoordinator
import au.com.callready.data.local.WriteTransactionRunner
import au.com.callready.data.local.dao.ApplicationDao
import au.com.callready.data.local.dao.ContactDao
import au.com.callready.data.local.dao.LinkedDocumentDao
import au.com.callready.data.local.dao.LinkedMeetingDao
import au.com.callready.data.local.dao.PhoneNumberDao
import au.com.callready.data.local.dao.PrepCardDao
import au.com.callready.data.local.dao.SyncStateDao
import au.com.callready.data.local.entity.SyncStateEntity
import au.com.callready.data.remote.ApiErrorParser
import au.com.callready.data.remote.CallReadyApi
import au.com.callready.data.remote.hasTlsCause
import au.com.callready.data.remote.readBoundedUtf8
import au.com.callready.di.IoDispatcher
import java.io.IOException
import java.time.Clock
import javax.inject.Inject
import javax.inject.Singleton
import javax.net.ssl.SSLException
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineDispatcher
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.CoroutineStart
import kotlinx.coroutines.Deferred
import kotlinx.coroutines.NonCancellable
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.async
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import kotlinx.serialization.SerializationException
import okhttp3.HttpUrl

/** Machine-classified reason for a `429` sync refusal per `backend/docs/api-contract.md`. */
enum class SyncThrottleReason {
    SyncInFlight,
    SyncBusy,
    RateLimit,
}

/** Result of pulling `GET /api/sync` and replacing the local Room cache (CR-06, C-12). */
sealed interface SyncOutcome {
    data object Success : SyncOutcome
    data object NotConfigured : SyncOutcome
    data object SignedOut : SyncOutcome
    data object Unauthorized : SyncOutcome
    data class RateLimited(
        val reason: SyncThrottleReason,
        val retryAfterSeconds: Long,
    ) : SyncOutcome
    data object RedirectNotAllowed : SyncOutcome
    data object TlsError : SyncOutcome
    data object NetworkError : SyncOutcome
    data object InvalidPayload : SyncOutcome
    data object LocalStorageError : SyncOutcome
    data class ServerError(val statusCode: Int) : SyncOutcome
}

/** Pulls the server snapshot and atomically replaces the synced cache tables. */
interface SyncRepository {
    suspend fun syncCache(): SyncOutcome
}

@Singleton
class DefaultSyncRepository @Inject constructor(
    private val api: CallReadyApi,
    private val sessionCoordinator: DeviceSessionCoordinator,
    private val apiErrorParser: ApiErrorParser,
    private val configuredOrigin: HttpUrl,
    private val validator: SyncPayloadValidator,
    private val cacheWriteCoordinator: CacheWriteCoordinator,
    private val writeTransactionRunner: WriteTransactionRunner,
    private val applicationDao: ApplicationDao,
    private val contactDao: ContactDao,
    private val phoneNumberDao: PhoneNumberDao,
    private val linkedDocumentDao: LinkedDocumentDao,
    private val linkedMeetingDao: LinkedMeetingDao,
    private val prepCardDao: PrepCardDao,
    private val syncStateDao: SyncStateDao,
    private val clock: Clock,
    @param:IoDispatcher private val ioDispatcher: CoroutineDispatcher,
) : SyncRepository {

    private val syncScope = CoroutineScope(SupervisorJob() + ioDispatcher)
    private val inFlightMutex = Mutex()
    private var activeSync: Deferred<SyncOutcome>? = null

    override suspend fun syncCache(): SyncOutcome {
        val deferred = inFlightMutex.withLock {
            val existing = activeSync
            if (existing != null && existing.isActive) {
                existing
            } else {
                lateinit var holder: Deferred<SyncOutcome>
                holder = syncScope.async(start = CoroutineStart.LAZY) {
                    try {
                        executeSyncOnce()
                    } finally {
                        withContext(NonCancellable) {
                            inFlightMutex.withLock {
                                if (activeSync === holder) {
                                    activeSync = null
                                }
                            }
                        }
                    }
                }
                activeSync = holder
                holder.start()
                holder
            }
        }
        return deferred.await()
    }

    private suspend fun executeSyncOnce(): SyncOutcome {
        if (configuredOrigin.host.equals(DefaultAuthRepository.UNCONFIGURED_HOST, ignoreCase = true)) {
            return SyncOutcome.NotConfigured
        }
        val snapshot = sessionCoordinator.activeSessionSnapshot() ?: return SyncOutcome.SignedOut

        val response = try {
            api.sync()
        } catch (e: CancellationException) {
            throw e
        } catch (e: SSLException) {
            safeLogWarning("Sync TLS failure: ${e::class.java.simpleName}")
            return if (!sessionCoordinator.isSessionStillActive(snapshot)) {
                SyncOutcome.SignedOut
            } else {
                SyncOutcome.TlsError
            }
        } catch (e: IOException) {
            safeLogWarning("Sync I/O failure: ${e::class.java.simpleName}")
            return if (!sessionCoordinator.isSessionStillActive(snapshot)) {
                SyncOutcome.SignedOut
            } else if (e.hasTlsCause()) {
                SyncOutcome.TlsError
            } else {
                SyncOutcome.NetworkError
            }
        } catch (e: SerializationException) {
            safeLogWarning("Sync parse failure: ${e::class.java.simpleName}")
            return if (!sessionCoordinator.isSessionStillActive(snapshot)) {
                SyncOutcome.SignedOut
            } else {
                SyncOutcome.InvalidPayload
            }
        } catch (e: IllegalArgumentException) {
            safeLogWarning("Sync parse failure: ${e::class.java.simpleName}")
            return if (!sessionCoordinator.isSessionStillActive(snapshot)) {
                SyncOutcome.SignedOut
            } else {
                SyncOutcome.InvalidPayload
            }
        }

        val code = response.code()
        if (code == HTTP_UNAUTHORIZED) {
            return SyncOutcome.Unauthorized
        }
        if (code == HTTP_OK) {
            val dtos = response.body() ?: return if (!sessionCoordinator.isSessionStillActive(snapshot)) {
                SyncOutcome.SignedOut
            } else {
                SyncOutcome.InvalidPayload
            }
            val batch = when (val validation = validator.validate(dtos)) {
                is SyncPayloadValidationResult.Valid -> validation.batch
                is SyncPayloadValidationResult.Invalid -> {
                    safeLogWarning("Sync payload rejected: ${validation.reason}")
                    return if (!sessionCoordinator.isSessionStillActive(snapshot)) {
                        SyncOutcome.SignedOut
                    } else {
                        SyncOutcome.InvalidPayload
                    }
                }
            }
            return replaceCacheAtomically(snapshot, batch)
        }

        val rawError = if (code == HTTP_TOO_MANY_REQUESTS) {
            runCatching { response.errorBody()?.readBoundedUtf8() }.getOrNull()
        } else {
            null
        }
        if (!sessionCoordinator.isSessionStillActive(snapshot)) {
            return SyncOutcome.SignedOut
        }

        return when (code) {
            HTTP_TOO_MANY_REQUESTS -> {
                val rate = apiErrorParser.parseRateLimit(response.headers(), rawError)
                val reason = when (rate.code) {
                    ApiErrorParser.CODE_SYNC_IN_FLIGHT -> SyncThrottleReason.SyncInFlight
                    ApiErrorParser.CODE_SYNC_BUSY -> SyncThrottleReason.SyncBusy
                    else -> SyncThrottleReason.RateLimit
                }
                val effectiveDelaySeconds = (
                    rate.retryAfterSeconds?.takeIf { it > 0L }
                        ?: ApiErrorParser.DEFAULT_SYNC_RETRY_AFTER_SECONDS
                    ).coerceAtMost(MAX_RETRY_AFTER_SECONDS)
                SyncOutcome.RateLimited(
                    reason = reason,
                    retryAfterSeconds = effectiveDelaySeconds,
                )
            }
            in 300..399 -> SyncOutcome.RedirectNotAllowed
            else -> SyncOutcome.ServerError(code)
        }
    }

    private suspend fun replaceCacheAtomically(
        snapshot: ActiveSessionSnapshot,
        batch: ValidatedSyncBatch,
    ): SyncOutcome = cacheWriteCoordinator.withCacheWriteLock {
        if (!sessionCoordinator.isSessionStillActive(snapshot)) {
            return@withCacheWriteLock SyncOutcome.SignedOut
        }

        val syncedAt = clock.instant()
        val incomingAppIds = batch.applications.mapTo(HashSet(batch.applications.size)) { it.id }
        val incomingContactIds = batch.contacts.mapTo(HashSet(batch.contacts.size)) { it.id }
        val incomingPhoneIds = batch.numbers.mapTo(HashSet(batch.numbers.size)) { it.id }

        try {
            writeTransactionRunner.inWriteTransaction {
                for (droppedId in applicationDao.syncedIds()) {
                    if (droppedId !in incomingAppIds) {
                        applicationDao.deleteById(droppedId)
                    }
                }
                if (batch.applications.isNotEmpty()) {
                    applicationDao.upsertAll(batch.applications)
                }

                for (droppedId in contactDao.syncedIds()) {
                    if (droppedId !in incomingContactIds) {
                        contactDao.deleteById(droppedId)
                    }
                }
                if (batch.contacts.isNotEmpty()) {
                    contactDao.upsertAll(batch.contacts)
                }

                for (droppedId in phoneNumberDao.syncedIds()) {
                    if (droppedId !in incomingPhoneIds) {
                        phoneNumberDao.deleteById(droppedId)
                    }
                }
                if (batch.numbers.isNotEmpty()) {
                    phoneNumberDao.upsertAll(batch.numbers)
                }

                for (app in batch.applications) {
                    val appId = app.id
                    linkedDocumentDao.deleteForApplication(appId)
                    val docs = batch.documentsByApplication[appId].orEmpty()
                    if (docs.isNotEmpty()) {
                        linkedDocumentDao.insertAll(docs)
                    }

                    linkedMeetingDao.deleteForApplication(appId)
                    val meetings = batch.meetingsByApplication[appId].orEmpty()
                    if (meetings.isNotEmpty()) {
                        linkedMeetingDao.insertAll(meetings)
                    }

                    if (appId in batch.applicationIdsWithoutPrepCard) {
                        prepCardDao.deleteForApplication(appId)
                    }
                }

                syncStateDao.upsert(SyncStateEntity(lastSucceededAt = syncedAt))
            }
            SyncOutcome.Success
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            safeLogWarning("Sync cache write failed: ${e::class.java.simpleName}")
            SyncOutcome.LocalStorageError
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
        const val MAX_RETRY_AFTER_SECONDS: Long = 3_600L
        private const val TAG = "SyncRepository"
        private const val HTTP_OK = 200
        private const val HTTP_UNAUTHORIZED = 401
        private const val HTTP_TOO_MANY_REQUESTS = 429
    }
}
