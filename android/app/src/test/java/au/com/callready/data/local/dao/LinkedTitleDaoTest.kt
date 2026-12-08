package au.com.callready.data.local.dao

import android.database.sqlite.SQLiteConstraintException
import androidx.room3.executeSQL
import androidx.room3.useWriterConnection
import androidx.test.ext.junit.runners.AndroidJUnit4
import app.cash.turbine.test
import au.com.callready.data.local.entity.DocumentKind
import au.com.callready.data.local.entity.LinkedDocumentEntity
import au.com.callready.data.local.entity.LinkedMeetingEntity
import au.com.callready.testing.InMemoryDatabaseRule
import au.com.callready.testing.TestData
import java.time.LocalDate
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith

/** [LinkedDocumentDao] and [LinkedMeetingDao]: the titles of what is linked to an application (C-12, "Addition, S2-5"). */
@RunWith(AndroidJUnit4::class)
class LinkedTitleDaoTest {

    @get:Rule
    val db = InMemoryDatabaseRule()

    private val documents get() = db.database.linkedDocumentDao()
    private val meetings get() = db.database.linkedMeetingDao()

    private suspend fun newApplication(): String =
        TestData.application().also { db.database.applicationDao().insert(it) }.id

    // --- Documents ---------------------------------------------------------------------------

    @Test
    fun `a linked document reads back identically, and every kind round trips`() = runTest {
        val applicationId = newApplication()
        val links = DocumentKind.entries.mapIndexed { position, kind ->
            TestData.linkedDocument(applicationId, position = position, kind = kind, title = "Synthetic ${kind.storedValue}")
        }

        documents.insertAll(links)

        assertEquals(links, documents.getForApplication(applicationId))
    }

    @Test
    fun `documents are listed in the order the sync sent them, not by id or title`() = runTest {
        val applicationId = newApplication()
        documents.insertAll(
            listOf(
                TestData.linkedDocument(applicationId, position = 2, title = "A", documentId = "document-a"),
                TestData.linkedDocument(applicationId, position = 0, title = "C", documentId = "document-c"),
                TestData.linkedDocument(applicationId, position = 1, title = "B", documentId = "document-b"),
            ),
        )

        assertEquals(listOf("document-c", "document-b", "document-a"), documents.getForApplication(applicationId).map { it.documentId })
    }

    @Test
    fun `an unknown or empty kind reads as other, as Benjamin ruled`() = runTest {
        val applicationId = newApplication()
        documents.insertAll(
            listOf(
                TestData.linkedDocument(applicationId, position = 0, documentId = "document-unknown"),
                TestData.linkedDocument(applicationId, position = 1, documentId = "document-empty"),
            ),
        )
        db.database.useWriterConnection {
            it.executeSQL("UPDATE linked_document SET kind = 'portfolio' WHERE documentId = 'document-unknown'")
            it.executeSQL("UPDATE linked_document SET kind = '' WHERE documentId = 'document-empty'")
        }

        assertEquals(listOf(DocumentKind.OTHER, DocumentKind.OTHER), documents.getForApplication(applicationId).map { it.kind })
    }

    @Test
    fun `the same document may be linked to two applications, but only once to one`() = runTest {
        val first = newApplication()
        val second = newApplication()
        documents.insertAll(listOf(TestData.linkedDocument(first, documentId = "document-shared")))
        documents.insertAll(listOf(TestData.linkedDocument(second, documentId = "document-shared")))

        val error = runCatching { documents.insertAll(listOf(TestData.linkedDocument(first, documentId = "document-shared"))) }
            .exceptionOrNull()

        assertTrue("expected a constraint failure but got $error", error is SQLiteConstraintException)
        assertEquals(1, documents.getForApplication(first).size)
        assertEquals(1, documents.getForApplication(second).size)
    }

    @Test
    fun `deleteForApplication then insertAll replaces one application's documents and no other's`() = runTest {
        val applicationId = newApplication()
        val otherId = newApplication()
        documents.insertAll(listOf(TestData.linkedDocument(applicationId, documentId = "document-old")))
        val other = TestData.linkedDocument(otherId).also { documents.insertAll(listOf(it)) }
        val replacement = listOf(TestData.linkedDocument(applicationId, title = "Synthetic resume", kind = DocumentKind.RESUME))

        documents.observeForApplication(applicationId).test {
            assertEquals(listOf("document-old"), awaitItem().map { it.documentId })

            assertEquals(1, documents.deleteForApplication(applicationId))
            documents.insertAll(replacement)

            // The two writes are separate here, so a Flow may see the empty list between them.
            // The sync makes them in one transaction (SyncReplacementTest).
            var latest = awaitItem()
            if (latest.isEmpty()) latest = awaitItem()
            assertEquals(replacement, latest)
            cancelAndIgnoreRemainingEvents()
        }
        assertEquals(listOf(other), documents.getForApplication(otherId))
    }

    @Test
    fun `a document link for an application that is not cached is rejected`() = runTest {
        val error = runCatching { documents.insertAll(listOf(TestData.linkedDocument("application-not-cached"))) }.exceptionOrNull()

        assertTrue("expected a foreign key failure but got $error", error is SQLiteConstraintException)
    }

    // --- Meetings ----------------------------------------------------------------------------

    @Test
    fun `linked meetings read back identically, in the order the sync sent them`() = runTest {
        val applicationId = newApplication()
        val second = TestData.linkedMeeting(applicationId, position = 1, title = "Synthetic panel", meetingDate = LocalDate.of(2026, 12, 2), meetingId = "meeting-a")
        val first = TestData.linkedMeeting(applicationId, position = 0, meetingId = "meeting-z")

        meetings.insertAll(listOf(second, first))

        assertEquals(listOf(first, second), meetings.getForApplication(applicationId))
    }

    @Test
    fun `deleteForApplication removes one application's meetings only`() = runTest {
        val applicationId = newApplication()
        val otherId = newApplication()
        meetings.insertAll(listOf(TestData.linkedMeeting(applicationId)))
        val other = TestData.linkedMeeting(otherId).also { meetings.insertAll(listOf(it)) }

        assertEquals(1, meetings.deleteForApplication(applicationId))

        assertEquals(emptyList<LinkedMeetingEntity>(), meetings.getForApplication(applicationId))
        assertEquals(listOf(other), meetings.getForApplication(otherId))
    }

    @Test
    fun `a meeting link for an application that is not cached is rejected`() = runTest {
        val error = runCatching { meetings.insertAll(listOf(TestData.linkedMeeting("application-not-cached"))) }.exceptionOrNull()

        assertTrue("expected a foreign key failure but got $error", error is SQLiteConstraintException)
        assertEquals(emptyList<LinkedDocumentEntity>(), documents.getForApplication("application-not-cached"))
    }
}
