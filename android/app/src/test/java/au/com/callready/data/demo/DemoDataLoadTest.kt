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
import au.com.callready.testing.insertRealGraph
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
    fun `load into an empty database inserts the whole set, every status, all marked demo`() = runTest {
        val summary = repository(database).load()

        assertEquals(EXPECTED_SUMMARY, summary)
        assertEquals(EXPECTED_ROWS, database.rowCounts())
        val applications = database.applicationDao().observeAll().first()
        assertEquals(ApplicationStatus.entries.toSet(), applications.map { it.status }.toSet())
        assertTrue("every application must be isDemo", applications.all { it.isDemo })
    }

    @Test
    fun `stored numbers are ACMA E164, emails are at example dot com, call logs belong to demo applications`() = runTest {
        repository(database).load()

        val storedNumbers = database.textColumn("SELECT e164 FROM phone_number") +
            database.textColumn("SELECT e164 FROM call_log WHERE e164 IS NOT NULL")
        assertTrue(storedNumbers.isNotEmpty())
        for (number in storedNumbers) {
            assertTrue("$number is not E.164", number!!.matches(Regex("\\+[1-9]\\d{6,14}")))
            assertTrue("$number is not in the ACMA allow-list", number in AcmaFictionNumbers.allowedE164)
        }
        // A withheld caller is stored as NULL, not as text.
        assertEquals(1, database.longValue("SELECT COUNT(*) FROM call_log WHERE e164 IS NULL"))

        val emails = database.textColumn("SELECT email FROM contact WHERE email IS NOT NULL")
        assertTrue(emails.isNotEmpty())
        emails.forEach { assertTrue("$it is not at example.com", it!!.endsWith("@example.com")) }

        val orphanedOrReal = database.longValue(
            """
            SELECT COUNT(*) FROM call_log AS c LEFT JOIN application AS a ON a.id = c.applicationId
            WHERE a.id IS NULL OR a.isDemo = 0
            """,
        )
        assertEquals("every demo call log must be linked to a demo application", 0, orphanedOrReal)
    }

    @Test
    fun `loading twice replaces the set instead of duplicating it`() = runTest {
        val repository = repository(database)
        repository.load()
        val first = applicationsWithoutIds()

        assertEquals(EXPECTED_SUMMARY, repository.load())

        assertEquals(EXPECTED_ROWS, database.rowCounts())
        assertEquals(first, applicationsWithoutIds())
    }

    @Test
    fun `clear removes every demo row and leaves real data exactly as it was`() = runTest {
        database.insertRealGraph()
        val realOnly = database.dump()
        val repository = repository(database)
        repository.load()
        assertNotEquals(realOnly, database.dump())

        repository.clear()

        // Identical, ids included: the real application, contact, number, snapshot, prep card,
        // match score, linked call log and unlinked call log are untouched, and no demo row is left.
        assertEquals(realOnly, database.dump())
    }

    @Test
    fun `clear with nothing loaded changes nothing`() = runTest {
        database.insertRealGraph()
        val before = database.dump()

        repository(database).clear()

        assertEquals(before, database.dump())
    }

    @Test
    fun `load and reload leave real data untouched`() = runTest {
        val real = database.insertRealGraph()
        val realApplication = database.applicationDao().getById(real.applicationId)
        val realContact = database.contactDao().getById(real.contactId)
        val realNumber = database.phoneNumberDao().getById(real.phoneNumberId)
        val realSnapshot = database.snapshotDao().getForApplication(real.applicationId)
        val realCard = database.prepCardDao().getForApplication(real.applicationId)
        val realScore = database.matchScoreDao().getForApplication(real.applicationId)
        val realLog = database.callLogDao().getById(real.callLogId)
        val unlinkedLog = database.callLogDao().getById(real.unlinkedCallLogId)
        val repository = repository(database)

        repository.load()
        repository.load()

        assertEquals(realApplication, database.applicationDao().getById(real.applicationId))
        assertEquals(realContact, database.contactDao().getById(real.contactId))
        assertEquals(realNumber, database.phoneNumberDao().getById(real.phoneNumberId))
        assertEquals(realSnapshot, database.snapshotDao().getForApplication(real.applicationId))
        assertEquals(realCard, database.prepCardDao().getForApplication(real.applicationId))
        assertEquals(realScore, database.matchScoreDao().getForApplication(real.applicationId))
        assertEquals(realLog, database.callLogDao().getById(real.callLogId))
        assertEquals(unlinkedLog, database.callLogDao().getById(real.unlinkedCallLogId))
        // The real graph adds one row to each table, and two call logs.
        val expected = EXPECTED_ROWS.mapValues { (table, count) -> count + if (table == "call_log") 2 else 1 }
        assertEquals(expected, database.rowCounts())
    }

    @Test
    fun `a failure part-way through inserting applications leaves the database exactly as it was`() = runTest {
        database.insertRealGraph()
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
        database.insertRealGraph()
        val before = database.dump()
        // Fails the fourth demo call log, after several applications, contacts and numbers went in.
        failInsertWhen(
            table = "call_log",
            condition = "(SELECT COUNT(*) FROM call_log WHERE applicationId IN (SELECT id FROM application WHERE isDemo = 1)) >= 3",
        )

        val error = runCatching { repository(database).load() }.exceptionOrNull()

        assertTrue("expected the simulated failure, got $error", error is SQLiteException)
        assertEquals(before, database.dump())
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
        assertEquals(LocalDateTime.of(2030, 2, 28, 11, 20), healthA.times.last()) // call log: day -10, 11:20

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
    fun `snapshots hold the bundled ad text and no file paths yet`() = runTest {
        repository(database).load()

        val adTexts = database.textColumn("SELECT adText FROM snapshot").toSet()
        val bundledAds = rawBundledFiles().filterKeys { it.startsWith("job-ads/") }.values
            .map { it.readText().replace("\r\n", "\n").trimEnd() }.toSet()
        assertEquals(bundledAds, adTexts)
        // Copying the resume and cover letter into app storage is S3-3.
        assertEquals(0, database.longValue("SELECT COUNT(*) FROM snapshot WHERE resumePath IS NOT NULL OR coverLetterPath IS NOT NULL"))
    }

    @Test
    fun `a byte-order mark and Windows line endings, as a Windows editor may save them, are not stored`() = runTest {
        val path = "job-ads/health-intern.txt"
        val original = assetDemoDataSource().read(path).toString(Charsets.UTF_8)
        val windowsSaved = Char(0xFEFF) + original.replace("\n", "\r\n")
        val manifest = assetDemoDataSource().read(DemoDataReader.MANIFEST).toString(Charsets.UTF_8)
        val windowsManifest = Char(0xFEFF) + manifest.replace("\n", "\r\n")
        val source = OverridingDemoDataSource(
            assetDemoDataSource(),
            mapOf(path to windowsSaved.toByteArray(), DemoDataReader.MANIFEST to windowsManifest.toByteArray()),
        )

        repository(database, source = source).load()

        val health = database.applicationDao().observeAll().first().single { it.roleTitle == "Digital Health Intern" }
        assertEquals(original.trimEnd(), database.snapshotDao().getForApplication(health.id)!!.adText)
    }

    @Test
    fun `prep cards are stored as section 7 JSON with a demo model name`() = runTest {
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

    private suspend fun applicationsWithoutIds(): List<ApplicationEntity> =
        database.applicationDao().observeAll().first().map { it.copy(id = 0) }

    private data class ResolvedDates(val dates: List<LocalDate?>, val times: List<LocalDateTime>)

    /**
     * Per application (by role title): appliedOn, closesOn, nextStepDue, then the wall-clock time in
     * Melbourne of the snapshot, prep card, match score and each call log (oldest first).
     */
    private suspend fun resolvedDates(): Map<String, ResolvedDates> =
        database.applicationDao().observeAll().first().associate { app ->
            val instants = listOfNotNull(
                database.snapshotDao().getForApplication(app.id)?.capturedAt,
                database.prepCardDao().getForApplication(app.id)?.generatedAt,
                database.matchScoreDao().getForApplication(app.id)?.computedAt,
            ) + database.callLogDao().observeForApplication(app.id).first().map { it.startedAt }.sorted()
            val callLogDues = database.callLogDao().observeForApplication(app.id).first()
                .sortedBy { it.startedAt }.map { it.nextStepDue }
            app.roleTitle to ResolvedDates(
                dates = listOf(app.appliedOn, app.closesOn, app.nextStepDue) + callLogDues,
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
