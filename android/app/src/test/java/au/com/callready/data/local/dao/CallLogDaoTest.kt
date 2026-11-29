package au.com.callready.data.local.dao

import android.database.sqlite.SQLiteConstraintException
import androidx.test.ext.junit.runners.AndroidJUnit4
import au.com.callready.data.local.entity.CallLogEntity
import au.com.callready.data.local.entity.CallType
import au.com.callready.testing.InMemoryDatabaseRule
import au.com.callready.testing.TestData
import java.time.Instant
import java.time.LocalDate
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class CallLogDaoTest {

    @get:Rule
    val db = InMemoryDatabaseRule()

    private val dao get() = db.database.callLogDao()

    private suspend fun newApplication(): Long = db.database.applicationDao().insert(TestData.application())

    @Test
    fun `a call log with every field set reads back identically`() = runTest {
        val original = CallLogEntity(
            applicationId = newApplication(),
            e164 = TestData.MOBILE_1,
            startedAt = Instant.parse("2026-11-10T23:15:30.250Z"),
            callType = CallType.INTERVIEW,
            whoCalled = "Demo Hiring Manager",
            questionsAsked = listOf("Why this role?", "Describe a project you are proud of, and why"),
            outcome = "Moved to final round",
            nextStep = "Send references by Friday",
            nextStepDue = LocalDate.of(2026, 11, 13),
        )

        val id = dao.insert(original)

        assertEquals(original.copy(id = id), dao.getById(id))
    }

    @Test
    fun `nextStepDue round trips as a calendar date and can be cleared back to null`() = runTest {
        val due = LocalDate.of(2027, 1, 5)
        val id = dao.insert(TestData.callLog(applicationId = null).copy(nextStepDue = due))

        assertEquals(due, dao.getById(id)!!.nextStepDue)

        dao.update(dao.getById(id)!!.copy(nextStepDue = null))

        assertNull(dao.getById(id)!!.nextStepDue)
    }

    @Test
    fun `a call from a withheld number with nothing else known reads back with nulls and no questions`() = runTest {
        val withheld = CallLogEntity(
            startedAt = Instant.parse("2026-11-11T00:05:00Z"),
            callType = CallType.OTHER,
        )

        val id = dao.insert(withheld)
        val readBack = dao.getById(id)!!

        assertEquals(withheld.copy(id = id), readBack)
        assertNull(readBack.applicationId)
        assertNull(readBack.e164)
        assertNull(readBack.whoCalled)
        assertNull(readBack.outcome)
        assertNull(readBack.nextStep)
        assertNull(readBack.nextStepDue)
        assertEquals(emptyList<String>(), readBack.questionsAsked)
    }

    @Test
    fun `every call type round trips through the database`() = runTest {
        val ids = CallType.entries.map { dao.insert(TestData.callLog(applicationId = null, callType = it)) }

        assertEquals(CallType.entries, ids.map { dao.getById(it)!!.callType })
    }

    @Test
    fun `a call log for an application that does not exist is rejected`() = runTest {
        val error = runCatching { dao.insert(TestData.callLog(applicationId = 999)) }.exceptionOrNull()

        assertTrue("expected a foreign key failure but got $error", error is SQLiteConstraintException)
    }

    @Test
    fun `logs for an application are newest first and exclude other applications`() = runTest {
        val applicationId = newApplication()
        val otherApplicationId = newApplication()
        val early = dao.insert(TestData.callLog(applicationId, startedAt = Instant.parse("2026-11-03T22:00:00Z")))
        val late = dao.insert(TestData.callLog(applicationId, startedAt = Instant.parse("2026-11-10T23:15:00Z")))
        val middle = dao.insert(TestData.callLog(applicationId, startedAt = Instant.parse("2026-11-05T01:00:00Z")))
        dao.insert(TestData.callLog(otherApplicationId))

        assertEquals(listOf(late, middle, early), dao.observeForApplication(applicationId).first().map { it.id })
    }

    @Test
    fun `observeAll includes logs not linked to an application, newest first`() = runTest {
        val applicationId = newApplication()
        val linked = dao.insert(TestData.callLog(applicationId, startedAt = Instant.parse("2026-11-03T22:00:00Z")))
        val unlinked = dao.insert(
            TestData.callLog(applicationId = null, e164 = null, startedAt = Instant.parse("2026-11-04T22:00:00Z")),
        )

        assertEquals(listOf(unlinked, linked), dao.observeAll().first().map { it.id })
    }

    @Test
    fun `update links a log to an application after the fact`() = runTest {
        val id = dao.insert(TestData.callLog(applicationId = null))
        val applicationId = newApplication()
        val linked = dao.getById(id)!!.copy(applicationId = applicationId, outcome = "Booked a screen")

        assertEquals(1, dao.update(linked))
        assertEquals(linked, dao.getById(id))
    }

    @Test
    fun `delete removes the log`() = runTest {
        val id = dao.insert(TestData.callLog(applicationId = null))

        assertEquals(1, dao.delete(dao.getById(id)!!))
        assertNull(dao.getById(id))
    }
}
