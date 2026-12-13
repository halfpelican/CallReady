package au.com.callready.data.sync

import au.com.callready.data.local.entity.CallLogEntity
import javax.inject.Inject
import javax.inject.Singleton

/** Outcome of attempting to deliver one outbox after-call note to the server (C-12, S4-3, S6-4). */
sealed interface OutboxSendResult {
    data object Accepted : OutboxSendResult
    data class PermanentRefusal(val statusCode: Int) : OutboxSendResult
    data object TransientFailure : OutboxSendResult
    data class RateLimited(val retryAfterSeconds: Long?) : OutboxSendResult
    data object Unauthorized : OutboxSendResult
    data object RouteNotConfigured : OutboxSendResult
}

/** Sends one queued [CallLogEntity] to the server. Implementations must never log note contents. */
interface OutboxNoteSender {
    suspend fun send(note: CallLogEntity): OutboxSendResult
}

/**
 * Default S4-3 binding until S6-4 defines and builds the server after-call note route.
 * Makes zero network calls, zero database writes, and logs nothing.
 */
@Singleton
class UnconfiguredOutboxNoteSender @Inject constructor() : OutboxNoteSender {
    override suspend fun send(note: CallLogEntity): OutboxSendResult =
        OutboxSendResult.RouteNotConfigured
}
