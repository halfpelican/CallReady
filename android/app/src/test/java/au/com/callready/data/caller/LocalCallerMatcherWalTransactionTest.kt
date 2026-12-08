package au.com.callready.data.caller

import android.content.Context
import androidx.room3.Room
import androidx.room3.useReaderConnection
import androidx.sqlite.driver.AndroidSQLiteDriver
import androidx.test.core.app.ApplicationProvider
import androidx.test.ext.junit.runners.AndroidJUnit4
import au.com.callready.data.local.CallReadyDatabase
import au.com.callready.data.local.RoomReadTransactionRunner
import au.com.callready.data.local.entity.ApplicationStatus
import au.com.callready.testing.SyncRace
import au.com.callready.testing.TestData
import kotlinx.coroutines.runBlocking
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith

/**
 * The race of [SyncRace] on the configuration a phone usually has: a FILE database built as
 * DatabaseModule builds it (`AndroidSQLiteDriver`, Room's default journal mode), which Room puts in
 * write-ahead-logging mode on a phone that does not report low RAM.
 *
 * Why it differs from LocalCallerMatcherTransactionTest (read in the sources of Room 3.0.3,
 * androidx.sqlite's framework driver 2.7.1, and the Android 17 framework classes that Robolectric
 * runs): the driver turns Room's `PRAGMA journal_mode = WAL` into the framework's
 * `enableWriteAheadLogging()`, which lets its connection pool open several connections, and it
 * begins Room's read transaction with `beginTransactionReadOnly()`, which can take one of them. So
 * the sync gets its own connection and commits without waiting, and the lookup's read transaction
 * keeps the snapshot of its first read, so its second query still sees the state from before.
 *
 * Under Robolectric the framework's Java classes are the real ones over a real SQLite library, so
 * this exercises the real connection pool. It is not a measurement on a phone.
 */
@RunWith(AndroidJUnit4::class)
class LocalCallerMatcherWalTransactionTest {

    private val context: Context = ApplicationProvider.getApplicationContext()
    private val name = "wal-race-${System.nanoTime()}.db"
    private lateinit var database: CallReadyDatabase

    @Before
    fun openFileDatabase() {
        // As DatabaseModule builds the app's database, under another file name.
        database = Room.databaseBuilder<CallReadyDatabase>(context, name)
            .setDriver(AndroidSQLiteDriver())
            .fallbackToDestructiveMigration(dropAllTables = true)
            .build()
    }

    @After
    fun deleteFileDatabase() {
        database.close()
        context.deleteDatabase(name)
    }

    private fun journalMode(): String = runBlocking {
        database.useReaderConnection { connection -> connection.usePrepared("PRAGMA journal_mode") { it.step(); it.getText(0) } }
    }

    @Test
    fun `the database is in write-ahead-logging mode, as on a phone that is not low on memory`() {
        assertEquals("wal", journalMode().lowercase())
    }

    @Test
    fun `a sync does not wait for the lookup, and the lookup still sees only the whole state before it`() {
        val outcome = SyncRace(database).run(RoomReadTransactionRunner(database), SYNC_WINDOW_MS)

        assertEquals("precondition", "wal", journalMode().lowercase())
        assertTrue("the sync should commit while the lookup's read transaction is open", outcome.syncCommittedDuringLookup)
        // Committed between the lookup's two queries, yet the second still saw three live applications.
        assertEquals(CallerMatch.PossibleRecruiter(liveApplicationCount = 3, e164 = TestData.MOBILE_1), outcome.answer)
    }

    @Test
    fun `the next lookup sees the whole state after the sync`() {
        val race = SyncRace(database)
        race.run(RoomReadTransactionRunner(database), SYNC_WINDOW_MS)

        val next = race.nextLookup()

        assertTrue("got $next", next is CallerMatch.SavedContact)
        assertEquals(ApplicationStatus.REJECTED, (next as CallerMatch.SavedContact).application.status)
    }

    @Test
    fun `without the read transaction the same race is silent here too`() {
        val outcome = SyncRace(database).run(SyncRace.NO_TRANSACTION, SYNC_WINDOW_MS)

        assertTrue(outcome.syncCommittedDuringLookup)
        assertEquals(CallerMatch.Silent, outcome.answer)
    }

    private companion object {
        /**
         * The longest the lookup waits between its queries for the sync to commit. Here the sync
         * commits in milliseconds and ends the wait early, with or without the transaction; a
         * full wait would mean the sync was blocked, and the test above fails.
         */
        const val SYNC_WINDOW_MS = 5_000L
    }
}
