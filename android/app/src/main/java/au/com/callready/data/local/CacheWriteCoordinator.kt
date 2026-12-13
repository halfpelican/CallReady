package au.com.callready.data.local

import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock

/**
 * Serializes whole-cache mutations (sync replacement and sign-out cleanup) strictly OUTSIDE Room's
 * [WriteTransactionRunner.inWriteTransaction] so neither suspends or waits on another coroutine
 * inside a SQLite write transaction (C-12 S4-1 security review).
 */
@Singleton
class CacheWriteCoordinator @Inject constructor() {
    private val mutex = Mutex()

    suspend fun <R> withCacheWriteLock(block: suspend () -> R): R = mutex.withLock { block() }
}
