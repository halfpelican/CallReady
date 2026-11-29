package au.com.callready.data.local

import androidx.test.ext.junit.runners.AndroidJUnit4
import au.com.callready.testing.InMemoryDatabaseRule
import au.com.callready.testing.TestData
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith

/** What deleting an application does to the rows that point at it. */
@RunWith(AndroidJUnit4::class)
class CascadeDeleteTest {

    @get:Rule
    val db = InMemoryDatabaseRule()

    private val database get() = db.database

    /** Ids of an application and one of every child row. */
    private data class Graph(
        val applicationId: Long,
        val contactId: Long,
        val phoneNumberId: Long,
        val callLogId: Long,
    )

    private suspend fun insertGraph(e164: String): Graph {
        val applicationId = database.applicationDao().insert(TestData.application())
        val contactId = database.contactDao().insert(TestData.contact(applicationId))
        val phoneNumberId = database.phoneNumberDao().insert(TestData.phoneNumber(contactId, e164))
        database.snapshotDao().upsert(TestData.snapshot(applicationId))
        database.prepCardDao().upsert(TestData.prepCard(applicationId))
        database.matchScoreDao().upsert(TestData.matchScore(applicationId))
        val callLogId = database.callLogDao().insert(TestData.callLog(applicationId, e164 = e164))
        return Graph(applicationId, contactId, phoneNumberId, callLogId)
    }

    @Test
    fun `deleting an application deletes its contacts, numbers, snapshot, prep card and match score`() = runTest {
        val doomed = insertGraph(TestData.MOBILE_1)

        database.applicationDao().delete(database.applicationDao().getById(doomed.applicationId)!!)

        assertNull(database.applicationDao().getById(doomed.applicationId))
        assertNull(database.contactDao().getById(doomed.contactId))
        assertNull(database.phoneNumberDao().getById(doomed.phoneNumberId))
        assertNull(database.snapshotDao().getForApplication(doomed.applicationId))
        assertNull(database.prepCardDao().getForApplication(doomed.applicationId))
        assertNull(database.matchScoreDao().getForApplication(doomed.applicationId))
        assertEquals(emptyList<Any>(), database.contactDao().findByE164(TestData.MOBILE_1))
    }

    @Test
    fun `a call log survives its application's deletion with applicationId set to null`() = runTest {
        val doomed = insertGraph(TestData.MOBILE_1)
        val before = database.callLogDao().getById(doomed.callLogId)!!

        database.applicationDao().delete(database.applicationDao().getById(doomed.applicationId)!!)

        val after = database.callLogDao().getById(doomed.callLogId)
        assertNotNull(after)
        assertNull(after!!.applicationId)
        // Everything else about the call is kept.
        assertEquals(before.copy(applicationId = null), after)
    }

    @Test
    fun `deleting one application leaves another application's rows intact`() = runTest {
        val doomed = insertGraph(TestData.MOBILE_1)
        val kept = insertGraph(TestData.MOBILE_2)

        database.applicationDao().delete(database.applicationDao().getById(doomed.applicationId)!!)

        assertNotNull(database.applicationDao().getById(kept.applicationId))
        assertNotNull(database.contactDao().getById(kept.contactId))
        assertNotNull(database.phoneNumberDao().getById(kept.phoneNumberId))
        assertNotNull(database.snapshotDao().getForApplication(kept.applicationId))
        assertNotNull(database.prepCardDao().getForApplication(kept.applicationId))
        assertNotNull(database.matchScoreDao().getForApplication(kept.applicationId))
        assertEquals(kept.applicationId, database.callLogDao().getById(kept.callLogId)!!.applicationId)
    }
}
