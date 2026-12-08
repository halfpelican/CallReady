package au.com.callready.testing

import androidx.room3.withWriteTransaction
import au.com.callready.data.caller.CallerMatch
import au.com.callready.data.caller.LocalCallerMatcher
import au.com.callready.data.local.CallReadyDatabase
import au.com.callready.data.local.ReadTransactionRunner
import au.com.callready.data.local.RoomReadTransactionRunner
import au.com.callready.data.local.dao.ContactDao
import au.com.callready.data.local.entity.ApplicationStatus
import au.com.callready.data.local.model.ContactWithApplication
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.async
import kotlinx.coroutines.launch
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.withTimeoutOrNull

/**
 * C-12's example race between a caller lookup and a sync, on [database].
 *
 * Before the sync: the caller's number (MOBILE_1) is not saved and three applications are live.
 * After it: the number is saved on a Rejected application and nothing is live. Either state alone
 * gives an alert (PossibleRecruiter, or SavedContact). A lookup whose first query saw the state
 * before and whose second saw the state after would find no contact, count nothing live, and stay
 * silent.
 *
 * The sync is shaped as S4-3's will be: the DAO methods it will call, inside one write
 * transaction. The lookup is held between its two queries until the sync commits, or for the
 * window at most. Real threads and real time, because Room runs transactions on threads from its
 * query dispatcher. One interleaving, forced.
 */
class SyncRace(private val database: CallReadyDatabase) {

    /** What the lookup answered, and whether the sync committed while the lookup was held between its queries. */
    data class Outcome(val answer: CallerMatch, val syncCommittedDuringLookup: Boolean)

    /** Runs the race once with [readTransaction] around the lookup's two queries. */
    fun run(readTransaction: ReadTransactionRunner, windowMs: Long): Outcome = runBlocking {
        stateBefore()
        val firstQueryDone = CompletableDeferred<Unit>()
        val syncCommitted = CompletableDeferred<Unit>()
        var committedDuringLookup = false
        val pausingContactDao = object : ContactDao by database.contactDao() {
            override suspend fun findByE164(e164: String): List<ContactWithApplication> {
                val rows = database.contactDao().findByE164(e164)
                firstQueryDone.complete(Unit)
                // Give the sync every chance to commit between the two queries.
                committedDuringLookup = withTimeoutOrNull(windowMs) { syncCommitted.await() } != null
                return rows
            }
        }
        val matcher = LocalCallerMatcher(
            libPhoneNumberNormaliser(),
            pausingContactDao,
            database.applicationDao(),
            readTransaction,
            Dispatchers.IO,
        )

        val lookup = async(Dispatchers.IO) { matcher.match(TestData.MOBILE_1) }
        firstQueryDone.await()
        val sync = launch(Dispatchers.IO) {
            syncToStateAfter()
            syncCommitted.complete(Unit)
        }
        val answer = lookup.await()
        sync.join()
        Outcome(answer, committedDuringLookup)
    }

    /** A plain lookup of MOBILE_1 after the race, in its own read transaction. */
    fun nextLookup(): CallerMatch = runBlocking {
        LocalCallerMatcher(
            libPhoneNumberNormaliser(),
            database.contactDao(),
            database.applicationDao(),
            RoomReadTransactionRunner(database),
            Dispatchers.IO,
        ).match(TestData.MOBILE_1)
    }

    private suspend fun stateBefore() {
        repeat(3) {
            database.applicationDao().upsertAll(
                listOf(TestData.application(roleTitle = "Demo live role $it", status = ApplicationStatus.APPLIED)),
            )
        }
    }

    private suspend fun syncToStateAfter() {
        val rejected = TestData.application(roleTitle = "Demo rejected role", status = ApplicationStatus.REJECTED)
        val contact = TestData.contact(rejected.id)
        val number = TestData.phoneNumber(contact.id, TestData.MOBILE_1)
        database.withWriteTransaction {
            database.applicationDao().syncedIds().forEach { database.applicationDao().deleteById(it) }
            database.applicationDao().upsertAll(listOf(rejected))
            database.contactDao().upsertAll(listOf(contact))
            database.phoneNumberDao().upsertAll(listOf(number))
            database.syncStateDao().upsert(TestData.syncState())
        }
    }

    companion object {
        /** A read-transaction runner that opens no transaction, to show the race is real. */
        val NO_TRANSACTION: ReadTransactionRunner = object : ReadTransactionRunner {
            override suspend fun <R> inReadTransaction(block: suspend () -> R): R = block()
        }
    }
}
