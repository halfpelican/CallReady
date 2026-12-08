package au.com.callready.data.caller

import au.com.callready.data.local.entity.ApplicationStatus
import au.com.callready.data.local.entity.ContactEntity
import au.com.callready.testing.TestData
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * The outcomes' `toString()` is redacted, so logging one can never leak personal data. Plain JUnit.
 * The values are synthetic, but they stand in for a real contact, application and caller number.
 */
class CallerMatchTest {

    private val contact = ContactEntity(
        id = "contact-41",
        applicationId = "application-7",
        name = "Demo Recruiter",
        organisation = "Example Careers Pty Ltd",
        role = "Campus Recruiter",
        email = "careers@example.com",
    )
    private val application = TestData.applicationWithEveryField().copy(id = "application-7")
    private val number = TestData.MOBILE_1

    /** Every personal or application-content value an outcome could carry. */
    private val personalValues: List<String> = listOfNotNull(
        contact.name, contact.organisation, contact.role, contact.email,
        application.roleTitle, application.employer, application.roleType, application.sourceUrl,
        application.nextStep, application.resumeVersionLabel, application.notes,
        number, number.removePrefix("+"), "0" + number.removePrefix("+61"),
    )

    private fun assertRedacted(text: String) {
        for (value in personalValues) {
            assertFalse("<$text> contains <$value>", text.contains(value, ignoreCase = true))
        }
        assertFalse("<$text> contains the number's digits", text.filter(Char::isDigit).contains(number.takeLast(9)))
    }

    @Test
    fun `a saved contact shows only its ids and the application status`() {
        val text = CallerMatch.SavedContact(contact, application, number).toString()

        assertRedacted(text)
        assertEquals("SavedContact(contactId=contact-41, applicationId=application-7, status=Interview)", text)
        assertEquals(ApplicationStatus.INTERVIEW, application.status)
    }

    @Test
    fun `a saved contact on an application whose status this phone does not know shows it as unknown`() {
        val unknown = application.copy(status = ApplicationStatus.UNKNOWN_READS_AS)

        val text = CallerMatch.SavedContact(contact, unknown, number).toString()

        assertRedacted(text)
        assertEquals("SavedContact(contactId=contact-41, applicationId=application-7, status=unknown)", text)
    }

    @Test
    fun `a possible recruiter shows only the live count and whether the number is known`() {
        val withNumber = CallerMatch.PossibleRecruiter(liveApplicationCount = 3, e164 = number).toString()
        val withheld = CallerMatch.PossibleRecruiter(liveApplicationCount = 2, e164 = null).toString()

        assertRedacted(withNumber)
        assertRedacted(withheld)
        assertEquals("PossibleRecruiter(liveApplicationCount=3, numberKnown=true)", withNumber)
        assertEquals("PossibleRecruiter(liveApplicationCount=2, numberKnown=false)", withheld)
    }

    @Test
    fun `silent holds no data`() {
        assertEquals("Silent", CallerMatch.Silent.toString())
    }

    @Test
    fun `redaction changes only toString, not equality`() {
        val a = CallerMatch.SavedContact(contact, application, number)
        val b = CallerMatch.SavedContact(contact.copy(email = "other@example.com"), application, number)

        assertTrue(a == CallerMatch.SavedContact(contact, application, number))
        assertFalse("outcomes that differ only in a redacted field must not be equal", a == b)
        assertEquals(a.toString(), b.toString())
    }
}
