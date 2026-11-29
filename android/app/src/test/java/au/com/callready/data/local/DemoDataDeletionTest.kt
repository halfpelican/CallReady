package au.com.callready.data.local

import androidx.test.ext.junit.runners.AndroidJUnit4
import au.com.callready.data.local.entity.ApplicationStatus
import au.com.callready.testing.InMemoryDatabaseRule
import au.com.callready.testing.TestData
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith

/** Demo mode (F6) must be removable without touching real data. */
@RunWith(AndroidJUnit4::class)
class DemoDataDeletionTest {

    @get:Rule
    val db = InMemoryDatabaseRule()

    private val database get() = db.database

    private data class Graph(val applicationId: Long, val contactId: Long, val phoneNumberId: Long, val callLogId: Long)

    private suspend fun insertGraph(isDemo: Boolean, e164: String): Graph {
        val applicationId = database.applicationDao().insert(
            TestData.application(status = ApplicationStatus.INTERVIEW, isDemo = isDemo),
        )
        val contactId = database.contactDao().insert(TestData.contact(applicationId))
        val phoneNumberId = database.phoneNumberDao().insert(TestData.phoneNumber(contactId, e164))
        database.snapshotDao().upsert(TestData.snapshot(applicationId))
        database.prepCardDao().upsert(TestData.prepCard(applicationId))
        database.matchScoreDao().upsert(TestData.matchScore(applicationId))
        val callLogId = database.callLogDao().insert(TestData.callLog(applicationId, e164 = e164))
        return Graph(applicationId, contactId, phoneNumberId, callLogId)
    }

    @Test
    fun `deleteAllDemoData removes demo applications, their children and their call logs only`() = runTest {
        val demo = insertGraph(isDemo = true, e164 = TestData.MOBILE_1)
        val real = insertGraph(isDemo = false, e164 = TestData.MOBILE_2)
        val unlinkedLogId = database.callLogDao().insert(TestData.callLog(applicationId = null, e164 = null))

        database.applicationDao().deleteAllDemoData()

        // Demo rows are gone, including the call log that SET NULL would otherwise have kept.
        assertNull(database.applicationDao().getById(demo.applicationId))
        assertNull(database.contactDao().getById(demo.contactId))
        assertNull(database.phoneNumberDao().getById(demo.phoneNumberId))
        assertNull(database.snapshotDao().getForApplication(demo.applicationId))
        assertNull(database.prepCardDao().getForApplication(demo.applicationId))
        assertNull(database.matchScoreDao().getForApplication(demo.applicationId))
        assertNull(database.callLogDao().getById(demo.callLogId))

        // Real rows are untouched.
        assertNotNull(database.applicationDao().getById(real.applicationId))
        assertNotNull(database.contactDao().getById(real.contactId))
        assertNotNull(database.phoneNumberDao().getById(real.phoneNumberId))
        assertNotNull(database.snapshotDao().getForApplication(real.applicationId))
        assertNotNull(database.prepCardDao().getForApplication(real.applicationId))
        assertNotNull(database.matchScoreDao().getForApplication(real.applicationId))
        assertEquals(real.applicationId, database.callLogDao().getById(real.callLogId)!!.applicationId)
        assertNotNull(database.callLogDao().getById(unlinkedLogId))

        assertEquals(1, database.applicationDao().countLive())
        assertEquals(listOf(real.applicationId), database.applicationDao().observeAll().first().map { it.id })
    }

    @Test
    fun `deleting demo applications alone would leave their call logs behind, detached`() = runTest {
        // Why deleteAllDemoData exists: SET NULL keeps the log, and afterwards nothing marks it as demo.
        val demo = insertGraph(isDemo = true, e164 = TestData.MOBILE_1)

        assertEquals(1, database.applicationDao().deleteDemoApplications())

        val orphan = database.callLogDao().getById(demo.callLogId)
        assertNotNull(orphan)
        assertNull(orphan!!.applicationId)
    }

    @Test
    fun `the call log step deletes only logs linked to demo applications`() = runTest {
        val demo = insertGraph(isDemo = true, e164 = TestData.MOBILE_1)
        val real = insertGraph(isDemo = false, e164 = TestData.MOBILE_2)

        assertEquals(1, database.applicationDao().deleteCallLogsOfDemoApplications())

        assertNull(database.callLogDao().getById(demo.callLogId))
        assertNotNull(database.callLogDao().getById(real.callLogId))
        // Applications are not touched by this step.
        assertNotNull(database.applicationDao().getById(demo.applicationId))
    }

    @Test
    fun `deleteAllDemoData with no demo data changes nothing`() = runTest {
        val real = insertGraph(isDemo = false, e164 = TestData.MOBILE_2)

        database.applicationDao().deleteAllDemoData()

        assertNotNull(database.applicationDao().getById(real.applicationId))
        assertNotNull(database.callLogDao().getById(real.callLogId))
    }
}
