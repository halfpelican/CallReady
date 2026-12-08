package au.com.callready.data.local

import androidx.room3.withWriteTransaction
import javax.inject.Inject

/**
 * Runs a group of local writes in one write transaction, so every change commits or rolls back
 * together (C-12).
 *
 * Sign-out uses this so deleting synced applications and clearing `sync_state` commit atomically
 * (C-12, "Addition, S4-1").
 */
interface WriteTransactionRunner {

    /**
     * Runs [block] inside one Room write transaction and returns its result.
     */
    suspend fun <R> inWriteTransaction(block: suspend () -> R): R
}

/** [WriteTransactionRunner] backed by Room's `withWriteTransaction`. */
class RoomWriteTransactionRunner @Inject constructor(
    private val database: CallReadyDatabase,
) : WriteTransactionRunner {

    override suspend fun <R> inWriteTransaction(block: suspend () -> R): R =
        database.withWriteTransaction { block() }
}
