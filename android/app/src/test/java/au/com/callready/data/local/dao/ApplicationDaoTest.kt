package au.com.callready.data.local.dao

import android.database.sqlite.SQLiteConstraintException
import androidx.room3.executeSQL
import androidx.room3.useWriterConnection
import androidx.test.ext.junit.runners.AndroidJUnit4
import app.cash.turbine.test
import au.com.callready.data.local.entity.ApplicationEntity
import au.com.callready.data.local.entity.ApplicationSource
import au.com.callready.data.local.entity.ApplicationStatus
import au.com.callready.testing.InMemoryDatabaseRule
import au.com.callready.testing.TestData
import java.time.Instant
import java.time.LocalDate
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class ApplicationDaoTest {

    @get:Rule
    val db = InMemoryDatabaseRule()

    private val dao get() = db.database.applicationDao()

    // --- Reading back ------------------------------------------------------------------------

    @Test
    fun `an application with every field set reads back identically, its times to the millisecond`() = runTest {
        val original = TestData.applicationWithEveryField()

        dao.insert(original)

        assertEquals(original, dao.getById(original.id))
    }

    @Test
    fun `a server time with microseconds reads back truncated to the millisecond`() = runTest {
        val created = Instant.parse("2026-11-20T09:15:00.123456Z")
        val application = TestData.application(createdAt = created)

        dao.insert(application)

        assertEquals(Instant.parse("2026-11-20T09:15:00.123Z"), dao.getById(application.id)!!.createdAt)
    }

    @Test
    fun `an application with every optional field null reads back with those nulls`() = runTest {
        val bare = ApplicationEntity(
            id = "application-bare",
            roleTitle = "Demo Data Intern",
            employer = "Example Analytics Pty Ltd",
            status = ApplicationStatus.DRAFT,
            createdAt = Instant.parse("2026-11-02T00:00:00Z"),
            updatedAt = Instant.parse("2026-11-02T00:00:00Z"),
        )

        dao.insert(bare)
        val readBack = dao.getById(bare.id)

        assertEquals(bare, readBack)
        assertNull(readBack!!.roleType)
        assertNull(readBack.source)
        assertNull(readBack.sourceUrl)
        assertNull(readBack.appliedOn)
        assertNull(readBack.closesOn)
        assertNull(readBack.nextStep)
        assertNull(readBack.nextStepDue)
        assertNull(readBack.resumeVersionLabel)
        assertNull(readBack.notes)
        assertEquals(false, readBack.isDemo)
    }

    @Test
    fun `every source value, other included, and a null source round trip through the database`() = runTest {
        val sources: List<ApplicationSource?> = ApplicationSource.entries + null
        assertTrue(ApplicationSource.OTHER in sources)

        val ids = sources.map { source -> TestData.application().copy(source = source).also { dao.insert(it) }.id }

        assertEquals(sources, ids.map { dao.getById(it)!!.source })
    }

    @Test
    fun `every status and a null status round trip through the database`() = runTest {
        val statuses: List<ApplicationStatus?> = ApplicationStatus.entries + null

        val ids = statuses.map { status -> TestData.application(status = status).also { dao.insert(it) }.id }

        assertEquals(statuses, ids.map { dao.getById(it)!!.status })
    }

    // --- Values a newer server could send ----------------------------------------------------

    @Test
    fun `an unknown status reads as UNKNOWN_READS_AS and is not live`() = runTest {
        val application = TestData.application(status = ApplicationStatus.INTERVIEW)
        dao.insert(application)
        setColumn("status", "'Shortlisted'", application.id)

        assertEquals(ApplicationStatus.UNKNOWN_READS_AS, dao.getById(application.id)!!.status)
        assertNull("the ruling: an unknown status names no status", ApplicationStatus.UNKNOWN_READS_AS)
        assertEquals(0, dao.countLive())
        assertEquals(emptyList<ApplicationEntity>(), dao.getLive())
        assertEquals(listOf(application.id), dao.observeAll().first().map { it.id })
    }

    @Test
    fun `an unknown source reads as UNKNOWN_READS_AS, which is other`() = runTest {
        val application = TestData.application()
        dao.insert(application)
        setColumn("source", "'Jobs board'", application.id)

        assertEquals(ApplicationSource.UNKNOWN_READS_AS, dao.getById(application.id)!!.source)
        assertEquals("the ruling: an unknown source is other", ApplicationSource.OTHER, ApplicationSource.UNKNOWN_READS_AS)
    }

    // --- Writes: insert never replaces, upsert updates in place --------------------------------

    @Test
    fun `insert with an existing id fails instead of replacing the row and its children`() = runTest {
        // REPLACE would delete the row first and cascade-delete its contacts. Insert must not.
        val original = TestData.application(roleTitle = "Demo Original")
        dao.insert(original)
        val contact = TestData.contact(original.id)
        db.database.contactDao().insert(contact)

        val error = runCatching { dao.insert(TestData.application(roleTitle = "Demo Duplicate", id = original.id)) }
            .exceptionOrNull()

        assertTrue("expected a constraint failure but got $error", error is SQLiteConstraintException)
        assertEquals("Demo Original", dao.getById(original.id)!!.roleTitle)
        assertNotNull(db.database.contactDao().getById(contact.id))
    }

    @Test
    fun `upsertAll inserts new rows and updates cached ones in place, keeping their children`() = runTest {
        val cached = TestData.application(roleTitle = "Demo Before", status = ApplicationStatus.APPLIED)
        dao.insert(cached)
        val contact = TestData.contact(cached.id)
        db.database.contactDao().insert(contact)
        db.database.prepCardDao().upsert(TestData.prepCard(cached.id))
        val changed = cached.copy(roleTitle = "Demo After", status = ApplicationStatus.INTERVIEW, updatedAt = Instant.parse("2026-12-01T00:00:00Z"))
        val added = TestData.application(roleTitle = "Demo New")

        dao.upsertAll(listOf(changed, added))

        assertEquals(changed, dao.getById(cached.id))
        assertEquals(added, dao.getById(added.id))
        assertNotNull("an update must not cascade to the contact", db.database.contactDao().getById(contact.id))
        assertNotNull(db.database.prepCardDao().getForApplication(cached.id))
    }

    // --- Deletes -----------------------------------------------------------------------------

    @Test
    fun `deleteById removes only that application`() = runTest {
        val doomed = TestData.application().also { dao.insert(it) }
        val kept = TestData.application().also { dao.insert(it) }

        assertEquals(1, dao.deleteById(doomed.id))
        assertEquals(0, dao.deleteById("application-never-cached"))

        assertNull(dao.getById(doomed.id))
        assertNotNull(dao.getById(kept.id))
    }

    @Test
    fun `syncedIds lists the synced applications and never a demo one`() = runTest {
        val synced = listOf(TestData.application(), TestData.application())
        val demo = TestData.application(isDemo = true)
        (synced + demo).forEach { dao.insert(it) }

        assertEquals(synced.map { it.id }.toSet(), dao.syncedIds().toSet())
    }

    @Test
    fun `deleteAllSynced removes synced applications and leaves demo ones`() = runTest {
        val synced = TestData.application().also { dao.insert(it) }
        val demo = TestData.application(isDemo = true).also { dao.insert(it) }

        assertEquals(1, dao.deleteAllSynced())

        assertNull(dao.getById(synced.id))
        assertEquals(demo, dao.getById(demo.id))
    }

    @Test
    fun `deleteDemoApplications removes demo applications and leaves synced ones`() = runTest {
        val synced = TestData.application().also { dao.insert(it) }
        val demo = TestData.application(isDemo = true).also { dao.insert(it) }

        assertEquals(1, dao.deleteDemoApplications())

        assertNull(dao.getById(demo.id))
        assertEquals(synced, dao.getById(synced.id))
    }

    // --- Live applications -------------------------------------------------------------------

    @Test
    fun `live queries and isLive agree across all eight statuses`() = runTest {
        ApplicationStatus.entries.forEach { status ->
            dao.insert(TestData.application(roleTitle = "Demo ${status.storedValue}", status = status))
        }
        val expectedLive = ApplicationStatus.entries.filter { it.isLive }.toSet()

        assertEquals(expectedLive, dao.observeLive().first().map { it.status }.toSet())
        assertEquals(expectedLive, dao.getLive().map { it.status }.toSet())
        assertEquals(expectedLive.size, dao.countLive())
        assertEquals(3, dao.countLive())
    }

    @Test
    fun `countLive is zero with no applications, with only non-live ones and with a null status`() = runTest {
        assertEquals(0, dao.countLive())

        ApplicationStatus.entries.filterNot { it.isLive }.forEach { dao.insert(TestData.application(status = it)) }
        dao.insert(TestData.application(status = null))

        assertEquals(0, dao.countLive())
    }

    // --- Orders: creation time, never the random id, decides "most recent" ---------------------

    @Test
    fun `live list is newest appliedOn first, undated last, ties broken by newest creation time`() = runTest {
        // Ids run against the expected order, so ordering by id instead of creation time fails.
        fun live(id: String, appliedOn: LocalDate?, createdAt: String, status: ApplicationStatus = ApplicationStatus.APPLIED) =
            TestData.application(id = id, status = status, appliedOn = appliedOn, createdAt = Instant.parse(createdAt))
        val rows = listOf(
            live("z-a", LocalDate.of(2026, 10, 1), "2026-10-01T00:00:00Z"),
            live("z-b", LocalDate.of(2026, 11, 4), "2026-11-04T01:00:00Z", ApplicationStatus.INTERVIEW),
            live("z-c", null, "2026-11-05T00:00:00Z", ApplicationStatus.CONTACTED),
            live("a-d", LocalDate.of(2026, 11, 4), "2026-11-04T09:00:00Z"),
            live("z-e", LocalDate.of(2026, 9, 30), "2026-09-30T00:00:00Z"),
            live("z-f", LocalDate.of(2027, 1, 5), "2027-01-05T00:00:00Z"),
            // Newest date of all, but not live, so it must not appear.
            live("z-g", LocalDate.of(2027, 2, 1), "2027-02-01T00:00:00Z", ApplicationStatus.OFFER),
        )
        rows.forEach { dao.insert(it) }

        val expected = listOf("z-f", "a-d", "z-b", "z-a", "z-e", "z-c")

        assertEquals(expected, dao.observeLive().first().map { it.id })
        assertEquals(expected, dao.getLive().map { it.id })
    }

    @Test
    fun `two applications with the same applied date and creation time fall back to the id`() = runTest {
        val at = Instant.parse("2026-11-04T01:00:00Z")
        listOf("id-b", "id-c", "id-a").forEach { dao.insert(TestData.application(id = it, createdAt = at)) }

        assertEquals(listOf("id-c", "id-b", "id-a"), dao.getLive().map { it.id })
    }

    @Test
    fun `observeAll returns every application most recent first with drafts last`() = runTest {
        val draft = TestData.application("Draft", status = ApplicationStatus.DRAFT, appliedOn = null).also { dao.insert(it) }
        val old = TestData.application("Old", status = ApplicationStatus.REJECTED, appliedOn = LocalDate.of(2026, 3, 2)).also { dao.insert(it) }
        val recent = TestData.application("Recent", status = ApplicationStatus.APPLIED, appliedOn = LocalDate.of(2026, 11, 20)).also { dao.insert(it) }

        assertEquals(listOf(recent.id, old.id, draft.id), dao.observeAll().first().map { it.id })
    }

    @Test
    fun `observeByStatus returns only applications with that status, newest created first`() = runTest {
        val draft1 = TestData.application("Draft 1", status = ApplicationStatus.DRAFT, appliedOn = null, id = "z-draft").also { dao.insert(it) }
        val draft2 = TestData.application("Draft 2", status = ApplicationStatus.DRAFT, appliedOn = null, id = "a-draft").also { dao.insert(it) }
        dao.insert(TestData.application("Applied", status = ApplicationStatus.APPLIED))

        assertEquals(listOf(draft2.id, draft1.id), dao.observeByStatus(ApplicationStatus.DRAFT).first().map { it.id })
        assertEquals(emptyList<ApplicationEntity>(), dao.observeByStatus(ApplicationStatus.OFFER).first())
    }

    // --- Flows re-emit after writes ----------------------------------------------------------

    @Test
    fun `observeLive emits again after an insert and after an upsert changes the status`() = runTest {
        dao.observeLive().test {
            assertEquals(emptyList<ApplicationEntity>(), awaitItem())

            val application = TestData.application(status = ApplicationStatus.APPLIED)
            dao.insert(application)
            assertEquals(listOf(application.id), awaitItem().map { it.id })

            dao.upsertAll(listOf(application.copy(status = ApplicationStatus.REJECTED)))
            assertEquals(emptyList<ApplicationEntity>(), awaitItem())

            cancelAndIgnoreRemainingEvents()
        }
    }

    @Test
    fun `observeById emits the row, then the change, then null after delete`() = runTest {
        val application = TestData.application(roleTitle = "Demo Before").also { dao.insert(it) }

        dao.observeById(application.id).test {
            assertEquals("Demo Before", awaitItem()?.roleTitle)

            dao.upsertAll(listOf(application.copy(roleTitle = "Demo After")))
            assertEquals("Demo After", awaitItem()?.roleTitle)

            dao.deleteById(application.id)
            assertNull(awaitItem())

            cancelAndIgnoreRemainingEvents()
        }
    }

    // --- Helpers ---

    /** Writes [sqlValue] into [column] around the DAOs, as a newer app version's data would sit. */
    private suspend fun setColumn(column: String, sqlValue: String, id: String) {
        db.database.useWriterConnection { it.executeSQL("UPDATE application SET $column = $sqlValue WHERE id = '$id'") }
    }
}
