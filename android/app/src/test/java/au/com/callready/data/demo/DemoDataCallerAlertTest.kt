package au.com.callready.data.demo

import androidx.test.ext.junit.runners.AndroidJUnit4
import au.com.callready.data.caller.CallerMatch
import au.com.callready.data.caller.LocalCallerMatcher
import au.com.callready.data.local.RoomReadTransactionRunner
import au.com.callready.data.local.entity.ApplicationStatus
import au.com.callready.testing.DemoDataTesting.EXPECTED_LIVE_COUNT
import au.com.callready.testing.DemoDataTesting.UNSAVED_DEMO_NUMBER
import au.com.callready.testing.DemoDataTesting.repository
import au.com.callready.testing.InMemoryDatabaseRule
import au.com.callready.testing.libPhoneNumberNormaliser
import kotlinx.coroutines.test.StandardTestDispatcher
import kotlinx.coroutines.test.TestScope
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith

/**
 * The demo set makes a working caller-alert demo (SPEC section 6, and the non-live decision in
 * docs/decisions/2026-11-29-match-on-non-live-application.md): the existing matcher, after a load,
 * with numbers written differently from how demo-set.json writes them.
 */
@RunWith(AndroidJUnit4::class)
class DemoDataCallerAlertTest {

    @get:Rule
    val db = InMemoryDatabaseRule()

    private suspend fun TestScope.loadedMatcher(): LocalCallerMatcher {
        repository(db.database).load()
        return matcher()
    }

    private fun TestScope.matcher() = LocalCallerMatcher(
        libPhoneNumberNormaliser(),
        db.database.contactDao(),
        db.database.applicationDao(),
        RoomReadTransactionRunner(db.database),
        StandardTestDispatcher(testScheduler),
    )

    @Test
    fun `a saved demo contact written in international format gives that contact's brief`() = runTest {
        val match = loadedMatcher().match("+61 491 570 156") // demo-set.json writes "0491 570 156"

        match as CallerMatch.SavedContact
        assertEquals("Sam Sample", match.contact.name)
        assertEquals("Example University Careers", match.contact.organisation)
        assertEquals("Digital Health Intern", match.application.roleTitle)
        assertEquals(ApplicationStatus.INTERVIEW, match.application.status)
        assertEquals("+61491570156", match.e164)
    }

    @Test
    fun `a switchboard number written without spaces gives its application`() = runTest {
        val match = loadedMatcher().match("0255503170") // "(02) 5550 3170" in the file

        match as CallerMatch.SavedContact
        assertEquals("Graduate Technology Program", match.application.roleTitle)
        assertEquals(ApplicationStatus.APPLIED, match.application.status)
    }

    @Test
    fun `the recruiter on two applications gives the live one, not the rejected one`() = runTest {
        val matcher = loadedMatcher()
        val bothApplications = db.database.contactDao().findByE164("+61491570157").map { it.application.roleTitle }
        assertEquals(listOf("Data Analyst Intern", "Graduate Data Analyst"), bothApplications)

        val match = matcher.match("0491-570-157")

        match as CallerMatch.SavedContact
        assertEquals("Alex Example", match.contact.name)
        assertEquals("Data Analyst Intern", match.application.roleTitle)
        assertEquals(ApplicationStatus.CONTACTED, match.application.status)
    }

    @Test
    fun `a matched demo contact carries its demo ids`() = runTest {
        val match = loadedMatcher().match("0491 570 156")

        match as CallerMatch.SavedContact
        assertEquals("demo:health-intern", match.application.id)
        assertEquals("demo:health-intern:0", match.contact.id)
        assertEquals(match.application.id, match.contact.applicationId)
    }

    @Test
    fun `the recruiter's office landline matches too`() = runTest {
        val match = loadedMatcher().match("+61 3 7010 2481")

        match as CallerMatch.SavedContact
        assertEquals("Data Analyst Intern", match.application.roleTitle)
    }

    @Test
    fun `a contact on a non-live application still gives the saved-contact brief`() = runTest {
        val match = loadedMatcher().match("0491 570 158")

        match as CallerMatch.SavedContact
        assertEquals("Morgan Mockup", match.contact.name)
        assertEquals("Graduate Software Developer", match.application.roleTitle)
        assertEquals(ApplicationStatus.OFFER, match.application.status)
    }

    @Test
    fun `an unknown ACMA number gives possible recruiter with the live count`() = runTest {
        val match = loadedMatcher().match(UNSAVED_DEMO_NUMBER)

        assertEquals(CallerMatch.PossibleRecruiter(liveApplicationCount = EXPECTED_LIVE_COUNT, e164 = "+61491570006"), match)
    }

    @Test
    fun `a withheld number gives possible recruiter with the live count`() = runTest {
        val match = loadedMatcher().match(null)

        assertEquals(CallerMatch.PossibleRecruiter(liveApplicationCount = EXPECTED_LIVE_COUNT, e164 = null), match)
    }

    @Test
    fun `after clear the same calls are silent`() = runTest {
        val repository = repository(db.database)
        repository.load()
        repository.clear()
        val matcher = matcher()

        assertEquals(CallerMatch.Silent, matcher.match("0491 570 156"))
        assertEquals(CallerMatch.Silent, matcher.match(UNSAVED_DEMO_NUMBER))
        assertEquals(CallerMatch.Silent, matcher.match(null))
    }
}
