package au.com.callready.data.local

import androidx.room3.withReadTransaction
import javax.inject.Inject

/**
 * Runs a group of local reads in one read transaction, so every read in it sees one state of the
 * database: the one before a concurrent write transaction commits, or the one after, never a mix.
 *
 * The caller matcher needs this (C-12, "The cache"): its two queries, run one after the other with
 * nothing around them, could straddle a sync's commit and combine an old answer with a new one.
 * An interface so that tests can make beginning or ending the transaction fail.
 */
interface ReadTransactionRunner {

    /**
     * Runs [block] in one read transaction and returns its result. DAO calls made inside it on
     * the same coroutine use the transaction's connection. Throws whatever beginning or ending the
     * transaction throws, and whatever [block] throws.
     */
    suspend fun <R> inReadTransaction(block: suspend () -> R): R
}

/**
 * [ReadTransactionRunner] over Room's `withReadTransaction`: a reader connection and a DEFERRED
 * transaction, which reads without taking the write lock.
 *
 * What follows was read in the sources of Room 3.0.3, of androidx.sqlite's framework driver 2.7.1,
 * and of the Android 17 framework classes that Robolectric runs. None of it was measured on a
 * phone.
 *
 * Threads: with the framework driver this app uses (`AndroidSQLiteDriver`), Room confines the
 * transaction to one thread taken from its query dispatcher, which is `Dispatchers.IO` unless the
 * builder sets another (DatabaseModule does not). So the block runs on that thread, not on the
 * caller's dispatcher. Room does not queue transactions behind one another: each takes its own
 * thread from that dispatcher.
 *
 * Whether the lookup waits for a sync depends on how many connections the Android framework's
 * connection pool has.
 * - Several, on a database in write-ahead-logging mode, the usual case. Room asks for that mode
 *   unless the phone reports low RAM, and the driver turns Room's `PRAGMA journal_mode = WAL` into
 *   the framework's `enableWriteAheadLogging()`. The driver begins this transaction with
 *   `beginTransactionReadOnly()`, which can take a connection of its own, so the lookup does not
 *   wait for a sync's write transaction. It keeps the snapshot of its first read until it ends, so
 *   both its queries see the state from before a sync that commits meanwhile; the consistency C-12
 *   asks for holds. LocalCallerMatcherWalTransactionTest shows this under Robolectric, on a file
 *   database built as DatabaseModule builds it.
 * - One, in TRUNCATE mode (a low-RAM phone) or for an in-memory database (the other unit tests),
 *   or when the driver cannot reach the read-only begin and falls back to an exclusive
 *   transaction. Then the lookup waits for the sync's commit, or the sync for the lookup's end,
 *   whichever began first. LocalCallerMatcherTransactionTest shows this. Room begins a transaction
 *   inside `NonCancellable` and the driver gives the framework no cancellation signal, so neither a
 *   coroutine timeout nor cancellation cuts such a wait short. Whether the framework's own wait has
 *   a time limit was not checked here; the security review of S4-1 read it as having none.
 */
class RoomReadTransactionRunner @Inject constructor(
    private val database: CallReadyDatabase,
) : ReadTransactionRunner {

    override suspend fun <R> inReadTransaction(block: suspend () -> R): R =
        database.withReadTransaction { block() }
}
