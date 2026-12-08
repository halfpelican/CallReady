package au.com.callready.data.local

import androidx.test.ext.junit.runners.AndroidJUnit4
import au.com.callready.data.local.entity.ApplicationStatus
import au.com.callready.testing.InMemoryDatabaseRule
import au.com.callready.testing.TestData
import au.com.callready.testing.insertSyncedGraph
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith

/**
 * Demo rows and synced rows are kept apart (C-12, "What does not change"): removing demo data
 * never touches synced rows, the outbox or the sync state, and sign-out's delete of synced rows
 * never touches demo rows.
 */
@RunWith(AndroidJUnit4::class)
class DemoDataDeletionTest {

    @get:Rule
    val db = InMemoryDatabaseRule()

    private val database get() = db.database

    private data class DemoGraph(val applicationId: String, val contactId: String, val phoneNumberId: String)

    private suspend fun insertDemoGraph(e164: String): DemoGraph {
        val application = TestData.application(status = ApplicationStatus.INTERVIEW, isDemo = true)
        database.applicationDao().insert(application)
        val contact = TestData.contact(application.id, id = application.id + ":0").also { database.contactDao().insert(it) }
        val number = TestData.phoneNumber(contact.id, e164, id = contact.id + ":0").also { database.phoneNumberDao().insertAll(listOf(it)) }
        database.prepCardDao().upsert(TestData.prepCard(application.id))
        return DemoGraph(application.id, contact.id, number.id)
    }

    @Test
    fun `deleteDemoApplications removes demo applications and their children only`() = runTest {
        val demo = insertDemoGraph(TestData.MOBILE_1)
        val synced = database.insertSyncedGraph()

        assertEquals(1, database.applicationDao().deleteDemoApplications())

        assertNull(database.applicationDao().getById(demo.applicationId))
        assertNull(database.contactDao().getById(demo.contactId))
        assertNull(database.phoneNumberDao().getById(demo.phoneNumberId))
        assertNull(database.prepCardDao().getForApplication(demo.applicationId))

        assertNotNull(database.applicationDao().getById(synced.applicationId))
        assertNotNull(database.contactDao().getById(synced.contactId))
        assertNotNull(database.phoneNumberDao().getById(synced.phoneNumberId))
        assertNotNull(database.prepCardDao().getForApplication(synced.applicationId))
        assertEquals(1, database.linkedDocumentDao().getForApplication(synced.applicationId).size)
        assertNotNull(database.callLogDao().getById(synced.callLogId))
        assertNotNull(database.callLogDao().getById(synced.unlinkedCallLogId))
        assertNotNull(database.syncStateDao().get())

        assertEquals(1, database.applicationDao().countLive())
        assertEquals(listOf(synced.applicationId), database.applicationDao().observeAll().first().map { it.id })
    }

    @Test
    fun `sign-out's delete of synced rows leaves demo rows and the outbox`() = runTest {
        val demo = insertDemoGraph(TestData.MOBILE_1)
        val synced = database.insertSyncedGraph()

        database.applicationDao().deleteAllSynced()
        database.syncStateDao().clear()

        assertNull(database.applicationDao().getById(synced.applicationId))
        assertNull(database.contactDao().getById(synced.contactId))
        assertEquals(emptyList<Any>(), database.linkedMeetingDao().getForApplication(synced.applicationId))
        assertNull(database.syncStateDao().get())
        assertNotNull(database.callLogDao().getById(synced.callLogId))
        assertNotNull(database.callLogDao().getById(synced.unlinkedCallLogId))

        assertNotNull(database.applicationDao().getById(demo.applicationId))
        assertNotNull(database.phoneNumberDao().getById(demo.phoneNumberId))
        assertEquals(1, database.contactDao().findByE164(TestData.MOBILE_1).size)
    }

    @Test
    fun `deleteDemoApplications with no demo data changes nothing`() = runTest {
        val synced = database.insertSyncedGraph()

        assertEquals(0, database.applicationDao().deleteDemoApplications())

        assertNotNull(database.applicationDao().getById(synced.applicationId))
        assertNotNull(database.callLogDao().getById(synced.callLogId))
    }
}
