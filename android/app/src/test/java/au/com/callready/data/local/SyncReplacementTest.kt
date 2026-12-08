package au.com.callready.data.local

import android.database.sqlite.SQLiteException
import androidx.room3.withWriteTransaction
import androidx.test.ext.junit.runners.AndroidJUnit4
import au.com.callready.data.local.entity.ApplicationEntity
import au.com.callready.data.local.entity.ApplicationStatus
import au.com.callready.data.local.entity.ContactEntity
import au.com.callready.data.local.entity.DocumentKind
import au.com.callready.data.local.entity.LinkedDocumentEntity
import au.com.callready.data.local.entity.LinkedMeetingEntity
import au.com.callready.data.local.entity.PhoneNumberEntity
import au.com.callready.data.local.entity.PrepCardEntity
import au.com.callready.testing.InMemoryDatabaseRule
import au.com.callready.testing.TestData
import au.com.callready.testing.dump
import au.com.callready.testing.insertSyncedGraph
import java.time.Instant
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith

/**
 * The DAO methods S4-3's sync will call, used together as C-12 describes a sync: in one write
 * transaction, rows the server no longer returns are deleted, the rest are upserted, and the
 * sync-state row is updated. S4-3 builds the sync itself; this shows the building blocks hold
 * together, and that a replacement which fails part-way changes nothing (C-12: "A failed sync
 * changes nothing"). LocalCallerMatcherTransactionTest and LocalCallerMatcherWalTransactionTest
 * show the caller lookup never sees one half done.
 */
@RunWith(AndroidJUnit4::class)
class SyncReplacementTest {

    @get:Rule
    val db = InMemoryDatabaseRule()

    private val database get() = db.database

    /** What one sync reply carries, already turned into rows. */
    private data class Reply(
        val applications: List<ApplicationEntity>,
        val contacts: List<ContactEntity>,
        val numbers: List<PhoneNumberEntity>,
        val prepCards: Map<String, PrepCardEntity?>,
        val documents: List<LinkedDocumentEntity>,
        val meetings: List<LinkedMeetingEntity>,
    )

    /** A sync shaped as C-12 describes it, from the DAO methods alone. [beforeCommit] runs last, inside. */
    private suspend fun replaceCache(reply: Reply, at: Instant, beforeCommit: suspend () -> Unit = {}) {
        database.withWriteTransaction {
            val applications = database.applicationDao()
            val contacts = database.contactDao()
            val numbers = database.phoneNumberDao()
            (applications.syncedIds() - reply.applications.map { it.id }.toSet()).forEach { applications.deleteById(it) }
            applications.upsertAll(reply.applications)
            (contacts.syncedIds() - reply.contacts.map { it.id }.toSet()).forEach { contacts.deleteById(it) }
            contacts.upsertAll(reply.contacts)
            (numbers.syncedIds() - reply.numbers.map { it.id }.toSet()).forEach { numbers.deleteById(it) }
            numbers.upsertAll(reply.numbers)
            for (application in reply.applications) {
                val card = reply.prepCards[application.id]
                if (card != null) database.prepCardDao().upsert(card) else database.prepCardDao().deleteForApplication(application.id)
                database.linkedDocumentDao().deleteForApplication(application.id)
                database.linkedDocumentDao().insertAll(reply.documents.filter { it.applicationId == application.id })
                database.linkedMeetingDao().deleteForApplication(application.id)
                database.linkedMeetingDao().insertAll(reply.meetings.filter { it.applicationId == application.id })
            }
            database.syncStateDao().upsert(TestData.syncState(at))
            beforeCommit()
        }
    }

    @Test
    fun `a replacement upserts what the server returns, deletes what it dropped, and leaves demo rows and the outbox`() = runTest {
        val synced = database.insertSyncedGraph()
        val demo = TestData.application(isDemo = true).also { database.applicationDao().insert(it) }
        val kept = database.applicationDao().getById(synced.applicationId)!!.copy(status = ApplicationStatus.OFFER, roleTitle = "Synced Role, renamed")
        val newApplication = TestData.application(roleTitle = "New on the server")
        val newContact = TestData.contact(newApplication.id)
        val newNumber = TestData.phoneNumber(newContact.id, TestData.MOBILE_3)
        val keptContact = database.contactDao().getById(synced.contactId)!!
        val document = TestData.linkedDocument(kept.id, kind = DocumentKind.COVER_LETTER, title = "Synthetic cover letter")
        val reply = Reply(
            applications = listOf(kept, newApplication),
            // The kept contact stays; its number was removed on the server.
            contacts = listOf(keptContact, newContact),
            numbers = listOf(newNumber),
            // The kept application is no longer live, so its card is gone.
            prepCards = mapOf(kept.id to null, newApplication.id to null),
            documents = listOf(document),
            meetings = emptyList(),
        )

        replaceCache(reply, Instant.parse("2026-12-02T10:00:00Z"))

        assertEquals(kept, database.applicationDao().getById(kept.id))
        assertEquals(newApplication, database.applicationDao().getById(newApplication.id))
        assertEquals(keptContact, database.contactDao().getById(keptContact.id))
        assertNull("the number the server dropped is gone", database.phoneNumberDao().getById(synced.phoneNumberId))
        assertEquals(emptyList<Any>(), database.contactDao().findByE164(TestData.MOBILE_5))
        assertEquals(newApplication.id, database.contactDao().findByE164(TestData.MOBILE_3).single().application.id)
        assertNull(database.prepCardDao().getForApplication(kept.id))
        assertEquals(listOf(document), database.linkedDocumentDao().getForApplication(kept.id))
        assertEquals(emptyList<Any>(), database.linkedMeetingDao().getForApplication(kept.id))
        assertEquals(Instant.parse("2026-12-02T10:00:00Z"), database.syncStateDao().get()!!.lastSucceededAt)
        // Untouched: the demo row and both outbox notes.
        assertEquals(demo, database.applicationDao().getById(demo.id))
        assertNotNull(database.callLogDao().getById(synced.callLogId))
        assertNotNull(database.callLogDao().getById(synced.unlinkedCallLogId))
    }

    @Test
    fun `an empty reply empties the synced cache but records the sync, so it differs from never synced`() = runTest {
        val synced = database.insertSyncedGraph()

        replaceCache(Reply(emptyList(), emptyList(), emptyList(), emptyMap(), emptyList(), emptyList()), Instant.parse("2026-12-02T10:00:00Z"))

        assertEquals(emptyList<String>(), database.applicationDao().syncedIds())
        assertNotNull(database.syncStateDao().get())
        // The outbox keeps the note whose application the server no longer has.
        assertEquals(synced.applicationId, database.callLogDao().getById(synced.callLogId)!!.applicationId)
    }

    @Test
    fun `a replacement that fails part-way changes nothing, sync state included`() = runTest {
        database.insertSyncedGraph()
        database.applicationDao().insert(TestData.application(isDemo = true))
        val before = database.dump()
        val replacement = TestData.application(roleTitle = "Would replace everything")

        val error = runCatching {
            replaceCache(
                Reply(listOf(replacement), emptyList(), emptyList(), emptyMap(), emptyList(), emptyList()),
                Instant.parse("2026-12-02T10:00:00Z"),
            ) {
                // Everything is written by now, the old rows deleted included; the commit never comes.
                throw SQLiteException(SIMULATED_FAILURE)
            }
        }.exceptionOrNull()

        assertTrue("expected the simulated failure, got $error", error is SQLiteException && error.message == SIMULATED_FAILURE)
        assertEquals(before, database.dump())
    }

    private companion object {
        const val SIMULATED_FAILURE = "synthetic failure before the sync's commit"
    }
}
