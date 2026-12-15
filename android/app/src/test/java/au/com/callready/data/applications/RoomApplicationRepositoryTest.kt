package au.com.callready.data.applications

import androidx.room3.executeSQL
import androidx.room3.useWriterConnection
import androidx.test.ext.junit.runners.AndroidJUnit4
import app.cash.turbine.test
import au.com.callready.data.local.entity.ApplicationStatus
import au.com.callready.data.local.entity.ContactEntity
import au.com.callready.data.local.entity.DocumentKind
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
class RoomApplicationRepositoryTest {

    @get:Rule
    val db = InMemoryDatabaseRule()

    private fun repository(): RoomApplicationRepository = RoomApplicationRepository(
        applicationDao = db.database.applicationDao(),
        contactDao = db.database.contactDao(),
        linkedDocumentDao = db.database.linkedDocumentDao(),
        linkedMeetingDao = db.database.linkedMeetingDao(),
        syncStateDao = db.database.syncStateDao(),
    )

    @Test
    fun `observeAllApplications preserves SQL MOST_RECENT_FIRST order and unknown null status`() = runTest {
        val newest = TestData.application(
            id = "a-newest",
            appliedOn = LocalDate.of(2026, 12, 1),
            createdAt = Instant.parse("2026-12-01T00:00:00Z"),
            status = ApplicationStatus.APPLIED,
        )
        val tieOlderCreated = TestData.application(
            id = "z-tie-older",
            appliedOn = LocalDate.of(2026, 11, 20),
            createdAt = Instant.parse("2026-11-20T01:00:00Z"),
            status = ApplicationStatus.INTERVIEW,
        )
        val tieNewerCreated = TestData.application(
            id = "a-tie-newer",
            appliedOn = LocalDate.of(2026, 11, 20),
            createdAt = Instant.parse("2026-11-20T09:00:00Z"),
            status = ApplicationStatus.CONTACTED,
        )
        val sameInstantB = TestData.application(
            id = "id-b",
            appliedOn = LocalDate.of(2026, 11, 10),
            createdAt = Instant.parse("2026-11-10T01:00:00Z"),
            status = ApplicationStatus.OFFER,
        )
        val sameInstantA = TestData.application(
            id = "id-a",
            appliedOn = LocalDate.of(2026, 11, 10),
            createdAt = Instant.parse("2026-11-10T01:00:00Z"),
            status = ApplicationStatus.REJECTED,
        )
        val undatedUnknown = TestData.application(
            id = "undated-unknown",
            appliedOn = null,
            createdAt = Instant.parse("2026-12-05T00:00:00Z"),
            status = ApplicationStatus.DRAFT,
        )

        val dao = db.database.applicationDao()
        listOf(
            undatedUnknown,
            sameInstantA,
            tieOlderCreated,
            sameInstantB,
            newest,
            tieNewerCreated,
        ).forEach { dao.insert(it) }
        db.database.useWriterConnection {
            it.executeSQL("UPDATE application SET status = 'FutureStatus' WHERE id = 'undated-unknown'")
        }

        val observed = repository().observeAllApplications().first()

        assertEquals(
            listOf(
                "a-newest",
                "a-tie-newer",
                "z-tie-older",
                "id-b",
                "id-a",
                "undated-unknown",
            ),
            observed.map { it.id },
        )
        assertNull(observed.last().status)
    }

    @Test
    fun `observeLastSyncedAt reflects sync state presence and clearing`() = runTest {
        val repo = repository()
        val syncTime = Instant.parse("2026-12-08T08:30:00Z")

        repo.observeLastSyncedAt().test {
            assertNull(awaitItem())

            db.database.syncStateDao().upsert(TestData.syncState(syncTime))
            assertEquals(syncTime, awaitItem())

            db.database.syncStateDao().clear()
            assertNull(awaitItem())

            cancelAndIgnoreRemainingEvents()
        }
    }

    @Test
    fun `observeApplicationDetail assembles contacts, numbers, docs and meetings in order`() = runTest {
        val app = TestData.applicationWithEveryField().copy(id = "app-full", isDemo = false)
        db.database.applicationDao().insert(app)

        val zed = ContactEntity(
            id = "contact-z",
            applicationId = app.id,
            name = "zed Recruiter",
            organisation = "Example Talent Partners",
            role = "Lead Recruiter",
            email = "zed@example.com",
        )
        val amy = ContactEntity(
            id = "contact-a",
            applicationId = app.id,
            name = "Amy Recruiter",
        )
        db.database.contactDao().insert(zed)
        db.database.contactDao().insert(amy)
        db.database.phoneNumberDao().insertAll(
            listOf(
                TestData.phoneNumber(zed.id, TestData.MOBILE_1, label = "mobile", id = "num-1"),
                TestData.phoneNumber(zed.id, TestData.LANDLINE_1, label = "office", id = "num-2"),
                TestData.phoneNumber(amy.id, TestData.MOBILE_2, label = null, id = "num-3"),
            ),
        )

        val doc2 = TestData.linkedDocument(app.id, position = 1, kind = DocumentKind.RESUME, title = "Resume", documentId = "doc-a")
        val doc1 = TestData.linkedDocument(app.id, position = 0, kind = DocumentKind.JOB_AD, title = "Job ad", documentId = "doc-z")
        db.database.linkedDocumentDao().insertAll(listOf(doc2, doc1))

        val meeting2 = TestData.linkedMeeting(app.id, position = 1, title = "Panel interview", meetingDate = LocalDate.of(2026, 12, 2), meetingId = "meet-a")
        val meeting1 = TestData.linkedMeeting(app.id, position = 0, title = "Phone screen", meetingDate = LocalDate.of(2026, 11, 25), meetingId = "meet-z")
        db.database.linkedMeetingDao().insertAll(listOf(meeting2, meeting1))

        val detail = repository().observeApplicationDetail(app.id).first()

        assertNotNull(detail)
        assertEquals(app, detail!!.application)
        assertEquals(listOf("contact-a", "contact-z"), detail.contacts.map { it.contact.id })
        assertEquals(listOf(TestData.MOBILE_2), detail.contacts[0].phoneNumbers.map { it.e164 })
        assertEquals(setOf(TestData.MOBILE_1, TestData.LANDLINE_1), detail.contacts[1].phoneNumbers.map { it.e164 }.toSet())
        assertEquals(listOf(doc1, doc2), detail.linkedDocuments)
        assertEquals(listOf(meeting1, meeting2), detail.linkedMeetings)
    }

    @Test
    fun `observeApplicationDetail emits null for missing id and reactively emits null when deleted`() = runTest {
        val repo = repository()
        assertNull(repo.observeApplicationDetail("does-not-exist").first())

        val app = TestData.application(id = "app-live", status = ApplicationStatus.APPLIED)
        db.database.applicationDao().insert(app)
        db.database.useWriterConnection {
            it.executeSQL("UPDATE application SET status = 'UnknownServerStatus' WHERE id = 'app-live'")
        }

        repo.observeApplicationDetail(app.id).test {
            val loaded = awaitItem()
            assertNotNull(loaded)
            assertNull(loaded!!.application.status)

            db.database.applicationDao().insert(
                TestData.application(id = "app-other", status = ApplicationStatus.DRAFT),
            )
            db.database.applicationDao().deleteById(app.id)

            assertNull(awaitItem())
            cancelAndIgnoreRemainingEvents()
        }
    }

    @Test
    fun `ApplicationRepository exposes strictly read-only methods`() {
        val methodNames = ApplicationRepository::class.java.declaredMethods.map { it.name }.toSet()
        assertEquals(
            setOf("observeAllApplications", "observeLastSyncedAt", "observeApplicationDetail"),
            methodNames,
        )
        val implMethodNames = RoomApplicationRepository::class.java.declaredMethods.map { it.name }.toSet()
        assertTrue(
            implMethodNames.none {
                it.startsWith("insert") || it.startsWith("upsert") || it.startsWith("update") || it.startsWith("delete")
            },
        )
    }
}
