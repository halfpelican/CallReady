package au.com.callready.data.local

import androidx.test.ext.junit.runners.AndroidJUnit4
import au.com.callready.data.local.entity.CallLogEntity
import au.com.callready.testing.InMemoryDatabaseRule
import au.com.callready.testing.TestData
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith

/** What deleting a cached application does to the rows that hang off it, and to the outbox. */
@RunWith(AndroidJUnit4::class)
class CascadeDeleteTest {

    @get:Rule
    val db = InMemoryDatabaseRule()

    private val database get() = db.database

    /** Ids of an application, one of every cached child row, and an outbox note naming it. */
    private data class Graph(
        val applicationId: String,
        val contactId: String,
        val phoneNumberId: String,
        val note: CallLogEntity,
    )

    private suspend fun insertGraph(e164: String): Graph {
        val application = TestData.application().also { database.applicationDao().insert(it) }
        val contact = TestData.contact(application.id).also { database.contactDao().insert(it) }
        val number = TestData.phoneNumber(contact.id, e164).also { database.phoneNumberDao().insertAll(listOf(it)) }
        database.prepCardDao().upsert(TestData.prepCard(application.id))
        database.linkedDocumentDao().insertAll(listOf(TestData.linkedDocument(application.id)))
        database.linkedMeetingDao().insertAll(listOf(TestData.linkedMeeting(application.id)))
        val note = TestData.callLog(application.id, e164 = e164).also { database.callLogDao().insert(it) }
        return Graph(application.id, contact.id, number.id, note)
    }

    @Test
    fun `deleting an application deletes its contacts, numbers, prep card and linked titles`() = runTest {
        val doomed = insertGraph(TestData.MOBILE_1)

        database.applicationDao().deleteById(doomed.applicationId)

        assertNull(database.applicationDao().getById(doomed.applicationId))
        assertNull(database.contactDao().getById(doomed.contactId))
        assertNull(database.phoneNumberDao().getById(doomed.phoneNumberId))
        assertNull(database.prepCardDao().getForApplication(doomed.applicationId))
        assertEquals(emptyList<Any>(), database.linkedDocumentDao().getForApplication(doomed.applicationId))
        assertEquals(emptyList<Any>(), database.linkedMeetingDao().getForApplication(doomed.applicationId))
        assertEquals(emptyList<Any>(), database.contactDao().findByE164(TestData.MOBILE_1))
    }

    @Test
    fun `an outbox note survives its application's deletion from the cache, unchanged`() = runTest {
        // C-12: no foreign key, so a sync that drops the application cannot detach or delete an unsent note.
        val doomed = insertGraph(TestData.MOBILE_1)

        database.applicationDao().deleteById(doomed.applicationId)

        assertEquals(doomed.note, database.callLogDao().getById(doomed.note.id))
        assertEquals(doomed.applicationId, database.callLogDao().getById(doomed.note.id)!!.applicationId)
    }

    @Test
    fun `an outbox note survives sign-out's delete of every synced application`() = runTest {
        val graph = insertGraph(TestData.MOBILE_1)

        database.applicationDao().deleteAllSynced()

        assertNull(database.applicationDao().getById(graph.applicationId))
        assertEquals(graph.note, database.callLogDao().getById(graph.note.id))
    }

    @Test
    fun `deleting one application leaves another application's rows intact`() = runTest {
        val doomed = insertGraph(TestData.MOBILE_1)
        val kept = insertGraph(TestData.MOBILE_2)

        database.applicationDao().deleteById(doomed.applicationId)

        assertNotNull(database.applicationDao().getById(kept.applicationId))
        assertNotNull(database.contactDao().getById(kept.contactId))
        assertNotNull(database.phoneNumberDao().getById(kept.phoneNumberId))
        assertNotNull(database.prepCardDao().getForApplication(kept.applicationId))
        assertEquals(1, database.linkedDocumentDao().getForApplication(kept.applicationId).size)
        assertEquals(1, database.linkedMeetingDao().getForApplication(kept.applicationId).size)
        assertEquals(kept.note, database.callLogDao().getById(kept.note.id))
    }

    @Test
    fun `deleting a contact deletes its numbers and nothing else`() = runTest {
        val graph = insertGraph(TestData.MOBILE_1)

        database.contactDao().deleteById(graph.contactId)

        assertNull(database.phoneNumberDao().getById(graph.phoneNumberId))
        assertNotNull(database.applicationDao().getById(graph.applicationId))
        assertNotNull(database.prepCardDao().getForApplication(graph.applicationId))
    }
}
