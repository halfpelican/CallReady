package au.com.callready.data.caller

import androidx.test.ext.junit.runners.AndroidJUnit4
import au.com.callready.data.local.RoomReadTransactionRunner
import au.com.callready.data.local.entity.ApplicationStatus
import au.com.callready.testing.InMemoryDatabaseRule
import au.com.callready.testing.SyncRace
import au.com.callready.testing.TestData
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith

/**
 * C-12, "The cache": the caller lookup's two queries run in one read transaction, so a sync that
 * commits while a call is being matched is seen wholly or not at all. The race is [SyncRace].
 *
 * This class covers the ONE-CONNECTION case only. It uses an in-memory database, which the Android
 * framework serves with a single connection (read in the Android 17 framework classes Robolectric
 * runs). There, the sync's write transaction cannot get a connection while the lookup's read
 * transaction holds the only one, so the sync waits for the lookup to end. The same holds on a
 * phone in TRUNCATE mode (a low-RAM phone) or if the driver falls back to an exclusive begin.
 * On a phone's usual write-ahead-logging database the sync does not wait:
 * LocalCallerMatcherWalTransactionTest covers that case. Neither has been measured on a phone.
 */
@RunWith(AndroidJUnit4::class)
class LocalCallerMatcherTransactionTest {

    @get:Rule
    val db = InMemoryDatabaseRule()

    @Test
    fun `with one connection a sync committed while a call is matched waits for the lookup, which sees the whole state before it`() {
        val outcome = SyncRace(db.database).run(RoomReadTransactionRunner(db.database), SYNC_WINDOW_MS)

        assertEquals(CallerMatch.PossibleRecruiter(liveApplicationCount = 3, e164 = TestData.MOBILE_1), outcome.answer)
        assertFalse("with one connection the sync cannot commit while the lookup holds it", outcome.syncCommittedDuringLookup)
    }

    @Test
    fun `the sync is not lost, and the next lookup sees the whole state after it`() {
        val race = SyncRace(db.database)
        race.run(RoomReadTransactionRunner(db.database), SYNC_WINDOW_MS)

        val next = race.nextLookup()

        assertTrue("got $next", next is CallerMatch.SavedContact)
        assertEquals(ApplicationStatus.REJECTED, (next as CallerMatch.SavedContact).application.status)
        assertEquals(0, runBlocking { db.database.applicationDao().countLive() })
    }

    @Test
    fun `without the read transaction the same race is silent, which is why the lookup has one`() {
        // Proves the race above is real, so the first test can fail: a runner that opens no transaction.
        val outcome = SyncRace(db.database).run(SyncRace.NO_TRANSACTION, SYNC_WINDOW_MS)

        assertEquals(CallerMatch.Silent, outcome.answer)
        assertTrue(outcome.syncCommittedDuringLookup)
    }

    private companion object {
        /**
         * How long the lookup waits between its queries for the sync to commit. Without the
         * transaction the sync commits in milliseconds and ends the wait early. With it, on this
         * one-connection database, the wait runs out, because the sync cannot get the connection
         * until the lookup's transaction ends.
         */
        const val SYNC_WINDOW_MS = 1_000L
    }
}
