package au.com.callready.data.local.dao

import androidx.test.ext.junit.runners.AndroidJUnit4
import au.com.callready.data.local.entity.ApplicationStatus
import au.com.callready.data.local.entity.ContactEntity
import au.com.callready.testing.InMemoryDatabaseRule
import au.com.callready.testing.TestData
import java.time.LocalDate
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith

/** [ContactDao.findByE164], the single local query the incoming-call path relies on. */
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
    ): Pair<Long, Long> {
        val applicationId = applicationDao.insert(
            TestData.application(roleTitle = "Demo role for $contactName", status = status, appliedOn = appliedOn),
        )
        val contactId = contactDao.insert(TestData.contact(applicationId, name = contactName))
        phoneNumberDao.insert(TestData.phoneNumber(contactId, e164))
        return applicationId to contactId
    }

    @Test
    fun `a saved number returns its contact together with the application and its status`() = runTest {
        val applicationId = applicationDao.insert(TestData.applicationWithEveryField())
        val contact = ContactEntity(
            applicationId = applicationId,
            name = "Demo Recruiter",
            organisation = "Example Careers Pty Ltd",
            role = "Campus Recruiter",
            email = "careers@example.com",
        )
        val contactId = contactDao.insert(contact)
        phoneNumberDao.insert(TestData.phoneNumber(contactId, TestData.MOBILE_1))

        val matches = contactDao.findByE164(TestData.MOBILE_1)

        assertEquals(1, matches.size)
        assertEquals(contact.copy(id = contactId), matches[0].contact)
        assertEquals(applicationDao.getById(applicationId), matches[0].application)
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
        phoneNumberDao.insert(TestData.phoneNumber(contactId, TestData.LANDLINE_1, label = "office"))
        val colleague = contactDao.insert(TestData.contact(applicationId, name = "Demo Colleague"))
        phoneNumberDao.insert(TestData.phoneNumber(colleague, TestData.LANDLINE_2))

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
    fun `matches are ordered live first, then newest appliedOn, undated last, then newest application`() = runTest {
        val number = TestData.LANDLINE_1
        // Inserted in an order that differs from the expected output order.
        val closedOld = savedCaller(number, ApplicationStatus.CLOSED, LocalDate.of(2026, 1, 10), "c1").first
        val liveUndated = savedCaller(number, ApplicationStatus.CONTACTED, null, "c2").first
        val liveOld = savedCaller(number, ApplicationStatus.APPLIED, LocalDate.of(2026, 9, 30), "c3").first
        val draft = savedCaller(number, ApplicationStatus.DRAFT, null, "c4").first
        val liveNew = savedCaller(number, ApplicationStatus.INTERVIEW, LocalDate.of(2026, 10, 1), "c5").first
        val offerNew = savedCaller(number, ApplicationStatus.OFFER, LocalDate.of(2027, 1, 5), "c6").first
        val liveNewTie = savedCaller(number, ApplicationStatus.APPLIED, LocalDate.of(2026, 10, 1), "c7").first
        // Newest id of all, so ordering non-live matches by id instead of date would misplace it.
        val withdrawnMid = savedCaller(number, ApplicationStatus.WITHDRAWN, LocalDate.of(2026, 6, 15), "c8").first

        val matches = contactDao.findByE164(number)

        assertEquals(
            listOf(liveNewTie, liveNew, liveOld, liveUndated, offerNew, withdrawnMid, closedOld, draft),
            matches.map { it.application.id },
        )
    }

    @Test
    fun `two contacts on one application with the same number are both returned, in contact order`() = runTest {
        val (applicationId, first) = savedCaller(TestData.MOBILE_4, contactName = "Demo Recruiter")
        val second = contactDao.insert(TestData.contact(applicationId, name = "Demo Recruiter (desk)"))
        phoneNumberDao.insert(TestData.phoneNumber(second, TestData.MOBILE_4))

        val matches = contactDao.findByE164(TestData.MOBILE_4)

        assertEquals(listOf(first, second), matches.map { it.contact.id })
    }

    @Test
    fun `a contact holding the same number twice appears once`() = runTest {
        val (_, contactId) = savedCaller(TestData.MOBILE_5)
        phoneNumberDao.insert(TestData.phoneNumber(contactId, TestData.MOBILE_5, label = "duplicate"))

        val matches = contactDao.findByE164(TestData.MOBILE_5)

        assertEquals(listOf(contactId), matches.map { it.contact.id })
    }
}
