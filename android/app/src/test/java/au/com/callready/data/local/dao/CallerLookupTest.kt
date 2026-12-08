package au.com.callready.data.local.dao

import androidx.room3.executeSQL
import androidx.room3.useWriterConnection
import androidx.test.ext.junit.runners.AndroidJUnit4
import au.com.callready.data.local.entity.ApplicationSource
import au.com.callready.data.local.entity.ApplicationStatus
import au.com.callready.data.local.entity.ContactEntity
import au.com.callready.testing.InMemoryDatabaseRule
import au.com.callready.testing.TestData
import java.time.Instant
import java.time.LocalDate
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith

/** [ContactDao.findByE164], the query the incoming-call path relies on. */
@RunWith(AndroidJUnit4::class)
class CallerLookupTest {

    @get:Rule
    val db = InMemoryDatabaseRule()

    private val applicationDao get() = db.database.applicationDao()
    private val contactDao get() = db.database.contactDao()
    private val phoneNumberDao get() = db.database.phoneNumberDao()

    /** Inserts an application with one contact holding [e164]; returns (applicationId, contactId). */
    private suspend fun savedCaller(
        e164: String,
        status: ApplicationStatus = ApplicationStatus.APPLIED,
        appliedOn: LocalDate? = LocalDate.of(2026, 11, 4),
        contactName: String = "Demo Recruiter",
        applicationId: String = TestData.newId("application"),
        createdAt: Instant = TestData.nextCreatedAt(),
    ): Pair<String, String> {
        applicationDao.insert(
            TestData.application(
                roleTitle = "Demo role for $contactName",
                status = status,
                appliedOn = appliedOn,
                id = applicationId,
                createdAt = createdAt,
            ),
        )
        val contact = TestData.contact(applicationId, name = contactName).also { contactDao.insert(it) }
        phoneNumberDao.insertAll(listOf(TestData.phoneNumber(contact.id, e164)))
        return applicationId to contact.id
    }

    @Test
    fun `a saved number returns its contact together with the application and its status`() = runTest {
        val application = TestData.applicationWithEveryField().also { applicationDao.insert(it) }
        val contact = ContactEntity(
            id = "contact-careers",
            applicationId = application.id,
            name = "Demo Recruiter",
            organisation = "Example Careers Pty Ltd",
            role = "Campus Recruiter",
            email = "careers@example.com",
        )
        contactDao.insert(contact)
        phoneNumberDao.insertAll(listOf(TestData.phoneNumber(contact.id, TestData.MOBILE_1)))

        val matches = contactDao.findByE164(TestData.MOBILE_1)

        assertEquals(1, matches.size)
        assertEquals(contact, matches[0].contact)
        assertEquals(application, matches[0].application)
        assertEquals(ApplicationStatus.INTERVIEW, matches[0].application.status)
    }

    @Test
    fun `an unknown number returns no matches`() = runTest {
        savedCaller(TestData.MOBILE_1)

        assertEquals(emptyList<Any>(), contactDao.findByE164(TestData.UNSAVED_NUMBER))
    }

    @Test
    fun `an empty database returns no matches`() = runTest {
        assertEquals(emptyList<Any>(), contactDao.findByE164(TestData.MOBILE_1))
    }

    @Test
    fun `the lookup compares exact text, so numbers must be normalised before saving and looking up`() = runTest {
        savedCaller(TestData.MOBILE_2)

        assertEquals(emptyList<Any>(), contactDao.findByE164("0491570156"))
        assertEquals(emptyList<Any>(), contactDao.findByE164("+61 491 570 156"))
        assertEquals(1, contactDao.findByE164(TestData.MOBILE_2).size)
    }

    @Test
    fun `a contact's second number also matches, and other contacts' numbers do not`() = runTest {
        val (applicationId, contactId) = savedCaller(TestData.MOBILE_1)
        phoneNumberDao.insertAll(listOf(TestData.phoneNumber(contactId, TestData.LANDLINE_1, label = "office")))
        val colleague = TestData.contact(applicationId, name = "Demo Colleague").also { contactDao.insert(it) }
        phoneNumberDao.insertAll(listOf(TestData.phoneNumber(colleague.id, TestData.LANDLINE_2)))

        val matches = contactDao.findByE164(TestData.LANDLINE_1)

        assertEquals(listOf(contactId), matches.map { it.contact.id })
    }

    @Test
    fun `one number on two applications returns both, the live one first even if it is older`() = runTest {
        val (rejectedApp, _) = savedCaller(
            TestData.MOBILE_3, ApplicationStatus.REJECTED, LocalDate.of(2026, 11, 20), "Demo Agency Recruiter",
        )
        val (interviewApp, _) = savedCaller(
            TestData.MOBILE_3, ApplicationStatus.INTERVIEW, LocalDate.of(2026, 8, 1), "Demo Agency Recruiter",
        )

        val matches = contactDao.findByE164(TestData.MOBILE_3)

        assertEquals(listOf(interviewApp, rejectedApp), matches.map { it.application.id })
        assertEquals(listOf(ApplicationStatus.INTERVIEW, ApplicationStatus.REJECTED), matches.map { it.application.status })
    }

    @Test
    fun `matches are ordered live first, then newest appliedOn, undated last, then newest creation time`() = runTest {
        val number = TestData.LANDLINE_1
        // Inserted in an order that differs from the expected output order. The ids run against the
        // creation times, so a tie-break on the id instead of the creation time misplaces the ties.
        fun at(time: String) = Instant.parse(time)
        val closedOld = savedCaller(number, ApplicationStatus.CLOSED, LocalDate.of(2026, 1, 10), "c1", "id-8", at("2026-01-10T00:00:00Z")).first
        val liveUndated = savedCaller(number, ApplicationStatus.CONTACTED, null, "c2", "id-7", at("2026-11-01T00:00:00Z")).first
        val liveOld = savedCaller(number, ApplicationStatus.APPLIED, LocalDate.of(2026, 9, 30), "c3", "id-6", at("2026-09-30T00:00:00Z")).first
        val draft = savedCaller(number, ApplicationStatus.DRAFT, null, "c4", "id-5", at("2026-11-02T00:00:00Z")).first
        val liveNew = savedCaller(number, ApplicationStatus.INTERVIEW, LocalDate.of(2026, 10, 1), "c5", "id-4", at("2026-10-01T01:00:00Z")).first
        val offerNew = savedCaller(number, ApplicationStatus.OFFER, LocalDate.of(2027, 1, 5), "c6", "id-3", at("2027-01-05T00:00:00Z")).first
        // Same applied date as liveNew and created later, but with the smaller id.
        val liveNewTie = savedCaller(number, ApplicationStatus.APPLIED, LocalDate.of(2026, 10, 1), "c7", "id-2", at("2026-10-01T09:00:00Z")).first
        val withdrawnMid = savedCaller(number, ApplicationStatus.WITHDRAWN, LocalDate.of(2026, 6, 15), "c8", "id-1", at("2026-06-15T00:00:00Z")).first

        val matches = contactDao.findByE164(number)

        assertEquals(
            listOf(liveNewTie, liveNew, liveOld, liveUndated, offerNew, withdrawnMid, closedOld, draft),
            matches.map { it.application.id },
        )
    }

    @Test
    fun `two contacts on one application with the same number are both returned, in contact id order`() = runTest {
        val (applicationId, first) = savedCaller(TestData.MOBILE_4, contactName = "Demo Recruiter")
        val second = TestData.contact(applicationId, name = "Demo Recruiter (desk)").also { contactDao.insert(it) }
        phoneNumberDao.insertAll(listOf(TestData.phoneNumber(second.id, TestData.MOBILE_4)))

        val matches = contactDao.findByE164(TestData.MOBILE_4)

        assertEquals(listOf(first, second.id).sorted(), matches.map { it.contact.id })
    }

    @Test
    fun `a contact holding the same number twice appears once`() = runTest {
        val (_, contactId) = savedCaller(TestData.MOBILE_5)
        phoneNumberDao.insertAll(listOf(TestData.phoneNumber(contactId, TestData.MOBILE_5, label = "duplicate")))

        val matches = contactDao.findByE164(TestData.MOBILE_5)

        assertEquals(listOf(contactId), matches.map { it.contact.id })
    }

    // --- Values a newer server could send (C-12, "Still open") --------------------------------

    @Test
    fun `an unknown status does not make the contact unreadable, and its application ranks as not live`() = runTest {
        val (unknownApp, contactId) = savedCaller(TestData.MOBILE_1, ApplicationStatus.INTERVIEW, LocalDate.of(2026, 11, 20))
        val (closedApp, _) = savedCaller(TestData.MOBILE_1, ApplicationStatus.REJECTED, LocalDate.of(2026, 11, 1))
        val (liveApp, _) = savedCaller(TestData.MOBILE_1, ApplicationStatus.APPLIED, LocalDate.of(2026, 1, 1))
        writeAround("UPDATE application SET status = 'Shortlisted' WHERE id = '$unknownApp'")

        val matches = contactDao.findByE164(TestData.MOBILE_1)

        // Live first; the unknown one sorts among the non-live by date, as UNKNOWN_READS_AS says.
        assertEquals(listOf(liveApp, unknownApp, closedApp), matches.map { it.application.id })
        val unknown = matches.single { it.application.id == unknownApp }
        assertEquals(contactId, unknown.contact.id)
        assertEquals(ApplicationStatus.UNKNOWN_READS_AS, unknown.application.status)
        assertFalse(unknown.application.status?.isLive == true)
    }

    @Test
    fun `a blank status, as a write around the server's routes could leave, is read the same way`() = runTest {
        val (applicationId, _) = savedCaller(TestData.MOBILE_2)
        writeAround("UPDATE application SET status = '' WHERE id = '$applicationId'")

        assertEquals(ApplicationStatus.UNKNOWN_READS_AS, contactDao.findByE164(TestData.MOBILE_2).single().application.status)
        assertEquals(0, applicationDao.countLive())
    }

    @Test
    fun `an unknown source does not make the contact unreadable`() = runTest {
        val (applicationId, contactId) = savedCaller(TestData.MOBILE_3)
        writeAround("UPDATE application SET source = 'Jobs board' WHERE id = '$applicationId'")

        val match = contactDao.findByE164(TestData.MOBILE_3).single()

        assertEquals(contactId, match.contact.id)
        assertEquals(ApplicationSource.UNKNOWN_READS_AS, match.application.source)
        assertEquals(ApplicationStatus.APPLIED, match.application.status)
    }

    /** A write around the DAOs, as data from another app version would sit in the table. */
    private suspend fun writeAround(sql: String) {
        db.database.useWriterConnection { it.executeSQL(sql) }
    }
}
