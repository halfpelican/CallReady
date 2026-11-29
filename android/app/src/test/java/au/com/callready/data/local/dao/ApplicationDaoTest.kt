package au.com.callready.data.local.dao

import android.database.sqlite.SQLiteConstraintException
import androidx.test.ext.junit.runners.AndroidJUnit4
import app.cash.turbine.test
import au.com.callready.data.local.entity.ApplicationEntity
import au.com.callready.data.local.entity.ApplicationSource
import au.com.callready.data.local.entity.ApplicationStatus
import au.com.callready.testing.InMemoryDatabaseRule
import au.com.callready.testing.TestData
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

    // --- Basic CRUD ------------------------------------------------------------------------

    @Test
    fun `an application with every field set reads back identically`() = runTest {
        val original = TestData.applicationWithEveryField()

        val id = dao.insert(original)

        assertEquals(original.copy(id = id), dao.getById(id))
    }

    @Test
    fun `a draft with every optional field null reads back with those nulls`() = runTest {
        val draft = ApplicationEntity(
            roleTitle = "Demo Data Intern",
            employer = "Example Analytics Pty Ltd",
            status = ApplicationStatus.DRAFT,
        )

        val id = dao.insert(draft)
        val readBack = dao.getById(id)

        assertEquals(draft.copy(id = id), readBack)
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
    fun `every source value and a null source round trip through the database`() = runTest {
        val sources: List<ApplicationSource?> = ApplicationSource.entries + null

        val ids = sources.map { source -> dao.insert(TestData.application().copy(source = source)) }

        assertEquals(sources, ids.map { dao.getById(it)!!.source })
    }

    @Test
    fun `update changes only the targeted row`() = runTest {
        val id = dao.insert(TestData.application(roleTitle = "Demo Role A"))
        val otherId = dao.insert(TestData.application(roleTitle = "Demo Role B"))
        val updated = dao.getById(id)!!.copy(status = ApplicationStatus.INTERVIEW, nextStep = "Second interview")

        val changed = dao.update(updated)

        assertEquals(1, changed)
        assertEquals(updated, dao.getById(id))
        assertEquals(ApplicationStatus.APPLIED, dao.getById(otherId)!!.status)
    }

    @Test
    fun `delete removes the row`() = runTest {
        val id = dao.insert(TestData.application())

        val deleted = dao.delete(dao.getById(id)!!)

        assertEquals(1, deleted)
        assertNull(dao.getById(id))
    }

    @Test
    fun `insert with an existing id fails instead of replacing the row and its children`() = runTest {
        // REPLACE would delete the row first and cascade-delete its contacts. Insert must not.
        val id = dao.insert(TestData.application(roleTitle = "Demo Original"))
        val contactId = db.database.contactDao().insert(TestData.contact(id))

        val error = runCatching { dao.insert(TestData.application(roleTitle = "Demo Duplicate").copy(id = id)) }
            .exceptionOrNull()

        assertTrue("expected a constraint failure but got $error", error is SQLiteConstraintException)
        assertEquals("Demo Original", dao.getById(id)!!.roleTitle)
        assertNotNull(db.database.contactDao().getById(contactId))
    }

    // --- Live applications -----------------------------------------------------------------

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
    fun `countLive is zero with no applications and with only non-live ones`() = runTest {
        assertEquals(0, dao.countLive())

        ApplicationStatus.entries.filterNot { it.isLive }.forEach { dao.insert(TestData.application(status = it)) }

        assertEquals(0, dao.countLive())
    }

    @Test
    fun `live list is newest appliedOn first, undated last, ties broken by newest id`() = runTest {
        // Inserted in an order that differs from the expected output order.
        val a = dao.insert(TestData.application("A", status = ApplicationStatus.APPLIED, appliedOn = LocalDate.of(2026, 10, 1)))
        val b = dao.insert(TestData.application("B", status = ApplicationStatus.INTERVIEW, appliedOn = LocalDate.of(2026, 11, 4)))
        val c = dao.insert(TestData.application("C", status = ApplicationStatus.CONTACTED, appliedOn = null))
        val d = dao.insert(TestData.application("D", status = ApplicationStatus.APPLIED, appliedOn = LocalDate.of(2026, 11, 4)))
        val e = dao.insert(TestData.application("E", status = ApplicationStatus.APPLIED, appliedOn = LocalDate.of(2026, 9, 30)))
        val f = dao.insert(TestData.application("F", status = ApplicationStatus.APPLIED, appliedOn = LocalDate.of(2027, 1, 5)))
        // Newest date of all, but not live, so it must not appear.
        dao.insert(TestData.application("G", status = ApplicationStatus.OFFER, appliedOn = LocalDate.of(2027, 2, 1)))

        val expected = listOf(f, d, b, a, e, c)

        assertEquals(expected, dao.observeLive().first().map { it.id })
        assertEquals(expected, dao.getLive().map { it.id })
    }

    // --- Other list queries ----------------------------------------------------------------

    @Test
    fun `observeAll returns every application most recent first with drafts last`() = runTest {
        val draft = dao.insert(TestData.application("Draft", status = ApplicationStatus.DRAFT, appliedOn = null))
        val old = dao.insert(TestData.application("Old", status = ApplicationStatus.REJECTED, appliedOn = LocalDate.of(2026, 3, 2)))
        val recent = dao.insert(TestData.application("Recent", status = ApplicationStatus.APPLIED, appliedOn = LocalDate.of(2026, 11, 20)))

        assertEquals(listOf(recent, old, draft), dao.observeAll().first().map { it.id })
    }

    @Test
    fun `observeByStatus returns only applications with that status`() = runTest {
        val draft1 = dao.insert(TestData.application("Draft 1", status = ApplicationStatus.DRAFT, appliedOn = null))
        val draft2 = dao.insert(TestData.application("Draft 2", status = ApplicationStatus.DRAFT, appliedOn = null))
        dao.insert(TestData.application("Applied", status = ApplicationStatus.APPLIED))

        assertEquals(listOf(draft2, draft1), dao.observeByStatus(ApplicationStatus.DRAFT).first().map { it.id })
        assertEquals(emptyList<ApplicationEntity>(), dao.observeByStatus(ApplicationStatus.OFFER).first())
    }

    // --- Flows re-emit after writes --------------------------------------------------------

    @Test
    fun `observeLive emits again after an insert and after a status change`() = runTest {
        dao.observeLive().test {
            assertEquals(emptyList<ApplicationEntity>(), awaitItem())

            val id = dao.insert(TestData.application(status = ApplicationStatus.APPLIED))
            assertEquals(listOf(id), awaitItem().map { it.id })

            dao.update(dao.getById(id)!!.copy(status = ApplicationStatus.REJECTED))
            assertEquals(emptyList<ApplicationEntity>(), awaitItem())

            cancelAndIgnoreRemainingEvents()
        }
    }

    @Test
    fun `observeById emits the row, then the change, then null after delete`() = runTest {
        val id = dao.insert(TestData.application(roleTitle = "Demo Before"))

        dao.observeById(id).test {
            assertEquals("Demo Before", awaitItem()?.roleTitle)

            dao.update(dao.getById(id)!!.copy(roleTitle = "Demo After"))
            assertEquals("Demo After", awaitItem()?.roleTitle)

            dao.delete(dao.getById(id)!!)
            assertNull(awaitItem())

            cancelAndIgnoreRemainingEvents()
        }
    }
}
