package au.com.callready.data.local.dao

import android.database.sqlite.SQLiteConstraintException
import androidx.test.ext.junit.runners.AndroidJUnit4
import au.com.callready.data.local.entity.CallLogEntity
import au.com.callready.data.local.entity.CallType
import au.com.callready.testing.InMemoryDatabaseRule
import au.com.callready.testing.TestData
import java.time.Instant
import java.time.LocalDate
import java.util.UUID
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith

/** The outbox of after-call notes (C-12, "The outbox"). */
@RunWith(AndroidJUnit4::class)
class CallLogDaoTest {

    @get:Rule
    val db = InMemoryDatabaseRule()

    private val dao get() = db.database.callLogDao()

    // --- The key ------------------------------------------------------------------------------

    @Test
    fun `a new note gets a random version 4 UUID, and copy keeps it`() {
        val first = TestData.callLog()
        val second = TestData.callLog()

        assertNotEquals(first.id, second.id)
        for (id in listOf(first.id, second.id)) {
            assertEquals(id, UUID.fromString(id).toString())
            assertEquals(4, UUID.fromString(id).version())
        }
        assertEquals(first.id, first.copy(outcome = "Booked a screen").id)
    }

    @Test
    fun `saving a note with an id already in the outbox fails instead of replacing it`() = runTest {
        val original = TestData.callLog().copy(outcome = "Original")
        dao.insert(original)

        val error = runCatching { dao.insert(original.copy(outcome = "Duplicate")) }.exceptionOrNull()

        assertTrue("expected a constraint failure but got $error", error is SQLiteConstraintException)
        assertEquals("Original", dao.getById(original.id)!!.outcome)
    }

    // --- The form's fields, as built ---------------------------------------------------------

    @Test
    fun `a note with every field set reads back identically`() = runTest {
        val original = CallLogEntity(
            applicationId = "application-any-server-id",
            e164 = TestData.MOBILE_1,
            startedAt = Instant.parse("2026-11-10T23:15:30.250Z"),
            callType = CallType.INTERVIEW,
            whoCalled = "Demo Hiring Manager",
            questionsAsked = listOf("Why this role?", "Describe a project you are proud of, and why"),
            outcome = "Moved to final round",
            nextStep = "Send references by Friday",
            nextStepDue = LocalDate.of(2026, 11, 13),
            attemptCount = 2,
            lastAttemptAt = Instant.parse("2026-11-11T00:00:05Z"),
            refused = true,
        )

        dao.insert(original)

        assertEquals(original, dao.getById(original.id))
    }

    @Test
    fun `a note from a withheld number with nothing else known reads back with nulls, no questions and fresh delivery state`() = runTest {
        val withheld = CallLogEntity(startedAt = Instant.parse("2026-11-11T00:05:00Z"), callType = CallType.OTHER)

        dao.insert(withheld)
        val readBack = dao.getById(withheld.id)!!

        assertEquals(withheld, readBack)
        assertEquals(CallLogEntity.NO_APPLICATION, readBack.applicationId)
        assertEquals("", readBack.applicationId)
        assertNull(readBack.e164)
        assertNull(readBack.whoCalled)
        assertNull(readBack.outcome)
        assertNull(readBack.nextStep)
        assertNull(readBack.nextStepDue)
        assertEquals(emptyList<String>(), readBack.questionsAsked)
        assertEquals(0, readBack.attemptCount)
        assertNull(readBack.lastAttemptAt)
        assertEquals(false, readBack.refused)
    }

    @Test
    fun `nextStepDue round trips as a calendar date and can be cleared back to null`() = runTest {
        val note = TestData.callLog().copy(nextStepDue = LocalDate.of(2027, 1, 5))
        dao.insert(note)

        assertEquals(LocalDate.of(2027, 1, 5), dao.getById(note.id)!!.nextStepDue)

        dao.update(dao.getById(note.id)!!.copy(nextStepDue = null))

        assertNull(dao.getById(note.id)!!.nextStepDue)
    }

    @Test
    fun `every call type round trips through the database`() = runTest {
        val notes = CallType.entries.map { TestData.callLog(callType = it) }
        notes.forEach { dao.insert(it) }

        assertEquals(CallType.entries, notes.map { dao.getById(it.id)!!.callType })
    }

    // --- No foreign key ----------------------------------------------------------------------

    @Test
    fun `a note may name an application the cache does not hold, or none`() = runTest {
        val unknownApplication = TestData.callLog(applicationId = "application-not-cached")
        val noApplication = TestData.callLog()

        dao.insert(unknownApplication)
        dao.insert(noApplication)

        assertEquals("application-not-cached", dao.getById(unknownApplication.id)!!.applicationId)
        assertEquals(CallLogEntity.NO_APPLICATION, dao.getById(noApplication.id)!!.applicationId)
    }

    // --- Lists -------------------------------------------------------------------------------

    @Test
    fun `notes for an application are newest call first and exclude other applications`() = runTest {
        val early = TestData.callLog("application-1", startedAt = Instant.parse("2026-11-03T22:00:00Z"))
        val late = TestData.callLog("application-1", startedAt = Instant.parse("2026-11-10T23:15:00Z"))
        val middle = TestData.callLog("application-1", startedAt = Instant.parse("2026-11-05T01:00:00Z"))
        listOf(early, late, middle, TestData.callLog("application-2")).forEach { dao.insert(it) }

        assertEquals(listOf(late, middle, early).map { it.id }, dao.observeForApplication("application-1").first().map { it.id })
    }

    @Test
    fun `observeAll includes notes linked to no application and refused notes, newest call first`() = runTest {
        val linked = TestData.callLog("application-1", startedAt = Instant.parse("2026-11-03T22:00:00Z"))
        val unlinked = TestData.callLog(e164 = null, startedAt = Instant.parse("2026-11-04T22:00:00Z"))
        val refused = TestData.callLog(startedAt = Instant.parse("2026-11-05T22:00:00Z")).copy(refused = true)
        listOf(linked, unlinked, refused).forEach { dao.insert(it) }

        assertEquals(listOf(refused, unlinked, linked).map { it.id }, dao.observeAll().first().map { it.id })
    }

    // --- Delivery state ----------------------------------------------------------------------

    @Test
    fun `getDeliverable lists every note not refused, oldest call first`() = runTest {
        val newer = TestData.callLog(startedAt = Instant.parse("2026-11-05T22:00:00Z"))
        val older = TestData.callLog(startedAt = Instant.parse("2026-11-03T22:00:00Z"))
        val refused = TestData.callLog(startedAt = Instant.parse("2026-11-01T22:00:00Z")).copy(refused = true)
        listOf(newer, older, refused).forEach { dao.insert(it) }

        assertEquals(listOf(older.id, newer.id), dao.getDeliverable().map { it.id })
    }

    @Test
    fun `recordAttempt counts attempts and keeps the last time, changing nothing else`() = runTest {
        val note = TestData.callLog().copy(outcome = "Booked a screen").also { dao.insert(it) }

        assertEquals(1, dao.recordAttempt(note.id, Instant.parse("2026-11-11T00:00:00Z")))
        assertEquals(1, dao.recordAttempt(note.id, Instant.parse("2026-11-11T00:05:00Z")))

        assertEquals(
            note.copy(attemptCount = 2, lastAttemptAt = Instant.parse("2026-11-11T00:05:00Z")),
            dao.getById(note.id),
        )
    }

    @Test
    fun `a delivery update does not overwrite an edit made to the note's fields meanwhile`() = runTest {
        val note = TestData.callLog().also { dao.insert(it) }
        // The sender read the note before the user edited it; it then records its attempt.
        dao.update(note.copy(outcome = "Edited after the send started"))

        dao.recordAttempt(note.id, Instant.parse("2026-11-11T00:00:00Z"))
        dao.markRefused(note.id)

        val after = dao.getById(note.id)!!
        assertEquals("Edited after the send started", after.outcome)
        assertEquals(1, after.attemptCount)
        assertEquals(true, after.refused)
    }

    @Test
    fun `a refused note is kept and leaves the deliverable list`() = runTest {
        val note = TestData.callLog().also { dao.insert(it) }

        assertEquals(1, dao.markRefused(note.id))

        assertEquals(true, dao.getById(note.id)!!.refused)
        assertEquals(emptyList<CallLogEntity>(), dao.getDeliverable())
        assertEquals(listOf(note.id), dao.observeAll().first().map { it.id })
    }

    @Test
    fun `an accepted note is deleted from the phone`() = runTest {
        val accepted = TestData.callLog().also { dao.insert(it) }
        val waiting = TestData.callLog().also { dao.insert(it) }

        assertEquals(1, dao.deleteById(accepted.id))

        assertNull(dao.getById(accepted.id))
        assertEquals(listOf(waiting.id), dao.getDeliverable().map { it.id })
    }
}
