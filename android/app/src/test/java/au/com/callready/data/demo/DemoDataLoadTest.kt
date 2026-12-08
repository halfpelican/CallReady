package au.com.callready.data.demo

import android.database.sqlite.SQLiteException
import androidx.room3.executeSQL
import androidx.room3.useWriterConnection
import androidx.test.ext.junit.runners.AndroidJUnit4
import au.com.callready.data.local.entity.ApplicationEntity
import au.com.callready.data.local.entity.ApplicationStatus
import au.com.callready.testing.AcmaFictionNumbers
import au.com.callready.testing.DemoDataTesting.EXPECTED_ROWS
import au.com.callready.testing.DemoDataTesting.EXPECTED_SUMMARY
import au.com.callready.testing.DemoDataTesting.FIXED_CLOCK
import au.com.callready.testing.DemoDataTesting.MELBOURNE
import au.com.callready.testing.DemoDataTesting.assetDemoDataSource
import au.com.callready.testing.DemoDataTesting.rawBundledFiles
import au.com.callready.testing.DemoDataTesting.reader
import au.com.callready.testing.DemoDataTesting.repository
import au.com.callready.testing.InMemoryDatabaseRule
import au.com.callready.testing.OverridingDemoDataSource
import au.com.callready.testing.RecordingDemoDataSource
import au.com.callready.testing.RecordingNormaliser
import au.com.callready.testing.dump
import au.com.callready.testing.insertSyncedGraph
import au.com.callready.testing.libPhoneNumberNormaliser
import au.com.callready.testing.longValue
import au.com.callready.testing.rowCounts
import au.com.callready.testing.textColumn
import java.time.Clock
import java.time.Instant
import java.time.LocalDate
import java.time.LocalDateTime
import java.time.temporal.ChronoUnit
import java.util.concurrent.Executors
import kotlinx.coroutines.asCoroutineDispatcher
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotEquals
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith

/**
 * [RoomDemoDataRepository] through the real bundled assets (Robolectric serves the merged debug
 * assets, which the build copies from demo-data/) and the real in-memory database.
 */
@RunWith(AndroidJUnit4::class)
class DemoDataLoadTest {

    @get:Rule
    val db = InMemoryDatabaseRule()

    private val database get() = db.database

    @Test
    fun `load into an empty database inserts the whole set, every status, all marked demo with demo ids`() = runTest {
        val summary = repository(database).load()

        assertEquals(EXPECTED_SUMMARY, summary)
        assertEquals(EXPECTED_ROWS, database.rowCounts())
        val applications = database.applicationDao().observeAll().first()
        assertEquals(ApplicationStatus.entries.toSet(), applications.map { it.status }.toSet())
        assertTrue("every application must be isDemo", applications.all { it.isDemo })
        val ids = database.textColumn("SELECT id FROM application") +
            database.textColumn("SELECT id FROM contact") +
            database.textColumn("SELECT id FROM phone_number") +
            database.textColumn("SELECT applicationId FROM prep_card")
        assertTrue("every demo id starts with ${DemoIds.PREFIX}: $ids", ids.all { it!!.startsWith(DemoIds.PREFIX) })
        assertEquals(emptyList<String>(), database.applicationDao().syncedIds())
    }

    @Test
    fun `nothing from demo mode enters the outbox, and a load never touches the sync state`() = runTest {
        repository(database).load()

        assertEquals(0, database.longValue("SELECT COUNT(*) FROM call_log"))
        assertEquals(emptyList<Any>(), database.callLogDao().getDeliverable())
        assertEquals(null, database.syncStateDao().get())
    }

    @Test
    fun `stored numbers are ACMA E164 and emails are at example dot com`() = runTest {
        repository(database).load()

        val storedNumbers = database.textColumn("SELECT e164 FROM phone_number")
        assertTrue(storedNumbers.isNotEmpty())
        for (number in storedNumbers) {
            assertTrue("$number is not E.164", number!!.matches(Regex("\\+[1-9]\\d{6,14}")))
            assertTrue("$number is not in the ACMA allow-list", number in AcmaFictionNumbers.allowedE164)
        }

        val emails = database.textColumn("SELECT email FROM contact WHERE email IS NOT NULL")
        assertTrue(emails.isNotEmpty())
        emails.forEach { assertTrue("$it is not at example.com", it!!.endsWith("@example.com")) }
    }

    @Test
    fun `loading twice replaces the set instead of duplicating it, with the same ids`() = runTest {
        val repository = repository(database)
        repository.load()
        val first = database.dump()

        assertEquals(EXPECTED_SUMMARY, repository.load())

        assertEquals(EXPECTED_ROWS, database.rowCounts())
        // The same fixed clock gives the same creation times, so the second load is identical.
        assertEquals(first, database.dump())
    }

    @Test
    fun `clear removes every demo row and leaves synced rows, the outbox and the sync state exactly as they were`() = runTest {
        database.insertSyncedGraph()
        val syncedOnly = database.dump()
        val repository = repository(database)
        repository.load()
        assertNotEquals(syncedOnly, database.dump())

        repository.clear()

        // Identical, ids included: the synced application, contact, number, prep card, linked
        // titles, both outbox notes and the sync state are untouched, and no demo row is left.
        assertEquals(syncedOnly, database.dump())
    }

    @Test
    fun `clear with nothing loaded changes nothing`() = runTest {
        database.insertSyncedGraph()
        val before = database.dump()

        repository(database).clear()

        assertEquals(before, database.dump())
    }

    @Test
    fun `load and reload leave synced rows, the outbox and the sync state untouched`() = runTest {
        val synced = database.insertSyncedGraph()
        val repository = repository(database)

        repository.load()
        repository.load()

        assertEquals(listOf(synced.applicationId), database.applicationDao().syncedIds())
        assertTrue(database.callLogDao().getById(synced.callLogId) != null)
        assertTrue(database.callLogDao().getById(synced.unlinkedCallLogId) != null)
        // The synced graph adds one row to each cache table, two outbox notes and the sync state.
        val expected = EXPECTED_ROWS.mapValues { (table, count) -> count + if (table == "call_log") 2 else 1 }
        assertEquals(expected, database.rowCounts())
    }

    @Test
    fun `a failure part-way through inserting applications leaves the database exactly as it was`() = runTest {
        database.insertSyncedGraph()
        val repository = repository(database)
        repository.load()
        val before = database.dump()
        // Fails the sixth demo application insert. Inside the load's transaction the old demo set has
        // already been deleted and five new applications with all their children inserted by then.
        failInsertWhen(
            table = "application",
            condition = "(SELECT COUNT(*) FROM application WHERE isDemo = 1) >= 5",
        )

        val error = runCatching { repository.load() }.exceptionOrNull()

        assertTrue("expected the simulated failure, got $error", error is SQLiteException)
        assertTrue(error!!.message!!.contains(SIMULATED_FAILURE))
        // The delete and the five inserted applications were rolled back together.
        assertEquals(before, database.dump())
    }

    @Test
    fun `a failure inserting a child row rolls back its parents too`() = runTest {
        database.insertSyncedGraph()
        val before = database.dump()
        // Fails the fourth demo phone number, after several applications, contacts and numbers went in.
        failInsertWhen(
            table = "phone_number",
            condition = "(SELECT COUNT(*) FROM phone_number WHERE id LIKE '${DemoIds.PREFIX}%') >= 3",
        )

        val error = runCatching { repository(database).load() }.exceptionOrNull()

        assertTrue("expected the simulated failure, got $error", error is SQLiteException)
        assertEquals(before, database.dump())
    }

    @Test
    fun `demo applications get creation times from the load's clock, newest first in file order`() = runTest {
        repository(database).load()

        val keysInFileOrder = reader().read().applications.map { it.key }
        val stored = keysInFileOrder.map { database.applicationDao().getById(DemoIds.application(it))!! }
        val loadedAt = FIXED_CLOCK.instant()
        assertEquals(stored.indices.map { loadedAt.minusSeconds(it.toLong()) }, stored.map { it.createdAt })
        assertTrue(stored.all { it.updatedAt == it.createdAt })
    }

    @Test
    fun `dates resolve against the injected clock, and a later clock shifts every date by the same days`() = runTest {
        val clockA = FIXED_CLOCK // 10 March 2030, Melbourne
        val clockB = Clock.fixed(Instant.parse("2031-08-01T02:00:00Z"), MELBOURNE) // 1 August 2031, after DST ended
        val shift = ChronoUnit.DAYS.between(LocalDate.of(2030, 3, 10), LocalDate.of(2031, 8, 1))

        repository(database, clock = clockA).load()
        val datesA = resolvedDates()
        repository(database, clock = clockB).load()
        val datesB = resolvedDates()

        // Concrete values for clock A, from demo-set.json's health-intern record.
        val healthA = datesA.getValue("Digital Health Intern")
        assertEquals(LocalDate.of(2030, 2, 14), healthA.dates[0]) // appliedOn: day -24
        assertEquals(LocalDate.of(2030, 3, 12), healthA.dates[2]) // nextStepDue: day 2
        assertEquals(LocalDateTime.of(2030, 3, 1, 19, 5), healthA.times.single()) // prep card: day -9, 19:05

        assertEquals(datesA.keys, datesB.keys)
        for ((role, a) in datesA) {
            val b = datesB.getValue(role)
            assertEquals(role, a.dates.map { it?.plusDays(shift) }, b.dates)
            // Wall-clock times stay the same across the daylight-saving change; only the day moves.
            assertEquals(role, a.times.map { it.plusDays(shift) }, b.times)
        }
    }

    @Test
    fun `today is the clock's local date, not the UTC date`() = runTest {
        // 01:30 on 10 March in Melbourne, still 9 March in UTC.
        val earlyMorning = Clock.fixed(Instant.parse("2030-03-09T14:30:00Z"), MELBOURNE)

        repository(database, clock = earlyMorning).load()

        val health = database.applicationDao().observeAll().first().single { it.roleTitle == "Digital Health Intern" }
        assertEquals(LocalDate.of(2030, 2, 14), health.appliedOn)
    }

    @Test
    fun `files are read and numbers normalised on the injected dispatcher`() = runTest {
        val executor = Executors.newSingleThreadExecutor { Thread(it, DISPATCHER_THREAD) }
        try {
            val source = RecordingDemoDataSource(assetDemoDataSource())
            val normaliser = RecordingNormaliser(libPhoneNumberNormaliser())
            val repository = RoomDemoDataRepository(
                database,
                reader(source = source, normaliser = normaliser),
                executor.asCoroutineDispatcher(),
            )

            repository.load()

            assertTrue(source.threads.isNotEmpty() && normaliser.threads.isNotEmpty())
            assertEquals(setOf(DISPATCHER_THREAD), (source.threads + normaliser.threads).toSet())
        } finally {
            executor.shutdown()
        }
    }

    @Test
    fun `a byte-order mark and Windows line endings, as a Windows editor may save them, are not kept`() = runTest {
        val path = "job-ads/health-intern.txt"
        val original = assetDemoDataSource().read(path).toString(Charsets.UTF_8)
        val windowsSaved = Char(0xFEFF) + original.replace("\n", "\r\n")
        val manifest = assetDemoDataSource().read(DemoDataReader.MANIFEST).toString(Charsets.UTF_8)
        val windowsManifest = Char(0xFEFF) + manifest.replace("\n", "\r\n")
        val source = OverridingDemoDataSource(
            assetDemoDataSource(),
            mapOf(path to windowsSaved.toByteArray(), DemoDataReader.MANIFEST to windowsManifest.toByteArray()),
        )

        assertEquals(EXPECTED_SUMMARY, repository(database, source = source).load())

        val health = reader(source = source).read().applications.single { it.key == "health-intern" }
        assertEquals(original.trimEnd(), health.snapshot!!.adText)
    }

    @Test
    fun `prep cards are stored as the card's JSON with a demo model name`() = runTest {
        repository(database).load()

        val stored = database.textColumn("SELECT json FROM prep_card").map {
            DemoDataReader.strictJson.decodeFromString(DemoPrepCard.serializer(), it!!)
        }.toSet()
        val bundled = rawBundledFiles().filterKeys { it.startsWith("prep-cards/") }.values.map {
            DemoDataReader.strictJson.decodeFromString(DemoPrepCard.serializer(), it.readText())
        }.toSet()
        assertEquals(bundled, stored)
        assertEquals(listOf("demo-handwritten", "demo-handwritten"), database.textColumn("SELECT model FROM prep_card"))
    }

    // --- Helpers ---

    private data class ResolvedDates(val dates: List<LocalDate?>, val times: List<LocalDateTime>)

    /** Per application (by role title): appliedOn, closesOn, nextStepDue, then its prep card's time in Melbourne. */
    private suspend fun resolvedDates(): Map<String, ResolvedDates> =
        database.applicationDao().observeAll().first().associate { app: ApplicationEntity ->
            val instants = listOfNotNull(database.prepCardDao().getForApplication(app.id)?.generatedAt)
            app.roleTitle to ResolvedDates(
                dates = listOf(app.appliedOn, app.closesOn, app.nextStepDue),
                times = instants.map { LocalDateTime.ofInstant(it, MELBOURNE) },
            )
        }

    private suspend fun failInsertWhen(table: String, condition: String) {
        database.useWriterConnection {
            it.executeSQL(
                """
                CREATE TRIGGER fail_demo_load_part_way BEFORE INSERT ON $table
                WHEN $condition
                BEGIN SELECT RAISE(ABORT, '$SIMULATED_FAILURE'); END
                """,
            )
        }
    }

    private companion object {
        const val SIMULATED_FAILURE = "simulated failure part-way through the demo load"
        const val DISPATCHER_THREAD = "demo-io-test"
    }
}
