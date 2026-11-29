package au.com.callready.data.caller

import au.com.callready.data.local.entity.ApplicationStatus
import au.com.callready.testing.InMemoryDatabaseRule
import au.com.callready.testing.TestData
import au.com.callready.testing.libPhoneNumberNormaliser
import kotlinx.coroutines.test.StandardTestDispatcher
import kotlinx.coroutines.test.TestScope
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.ParameterizedRobolectricTestRunner

/**
 * docs/decisions/2026-11-29-match-on-non-live-application.md: a saved contact always produces the
 * contact alert, whatever the status of its application and whether or not anything else is live.
 * One named result per non-live status.
 */
@RunWith(ParameterizedRobolectricTestRunner::class)
class LocalCallerMatcherNonLiveStatusTest(private val status: ApplicationStatus) {

    @get:Rule
    val db = InMemoryDatabaseRule()

    private val applicationDao get() = db.database.applicationDao()
    private val contactDao get() = db.database.contactDao()
    private val phoneNumberDao get() = db.database.phoneNumberDao()

    private fun TestScope.matcher() = LocalCallerMatcher(
        libPhoneNumberNormaliser(), contactDao, applicationDao, StandardTestDispatcher(testScheduler),
    )

    /** Saves an application in [status] with a contact holding MOBILE_2; returns the application id. */
    private suspend fun savedContactOnStatus(): Long {
        val applicationId = applicationDao.insert(TestData.application(roleTitle = "Demo ${status.storedValue} Role", status = status))
        val contactId = contactDao.insert(TestData.contact(applicationId))
        phoneNumberDao.insert(TestData.phoneNumber(contactId, TestData.MOBILE_2))
        return applicationId
    }

    @Test
    fun `a saved contact is returned when nothing is live`() = runTest {
        assertFalse("precondition: $status is not live", status.isLive)
        val applicationId = savedContactOnStatus()
        assertEquals(0, applicationDao.countLive())

        val result = matcher().match("0491 570 156")

        result as CallerMatch.SavedContact
        assertEquals(applicationId, result.application.id)
        assertEquals(status, result.application.status)
        assertEquals(TestData.MOBILE_2, result.e164)
    }

    @Test
    fun `a saved contact wins over other live applications`() = runTest {
        val applicationId = savedContactOnStatus()
        applicationDao.insert(TestData.application(roleTitle = "Demo Other Live Role", status = ApplicationStatus.INTERVIEW))

        val result = matcher().match(TestData.MOBILE_2)

        result as CallerMatch.SavedContact
        assertEquals(applicationId, result.application.id)
        assertEquals(status, result.application.status)
    }

    companion object {
        @JvmStatic
        @ParameterizedRobolectricTestRunner.Parameters(name = "{0}")
        fun statuses(): List<Array<Any>> = listOf(
            ApplicationStatus.DRAFT,
            ApplicationStatus.OFFER,
            ApplicationStatus.REJECTED,
            ApplicationStatus.WITHDRAWN,
            ApplicationStatus.CLOSED,
        ).map { arrayOf(it) }
    }
}
