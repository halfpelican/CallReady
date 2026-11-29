package au.com.callready.data.caller

import android.database.sqlite.SQLiteException
import android.net.Uri
import android.util.Log
import androidx.room3.executeSQL
import androidx.room3.useWriterConnection
import androidx.test.ext.junit.runners.AndroidJUnit4
import au.com.callready.data.local.dao.ApplicationDao
import au.com.callready.data.local.dao.ContactDao
import au.com.callready.data.local.entity.ApplicationStatus
import au.com.callready.data.local.entity.ContactEntity
import au.com.callready.data.local.model.ContactWithApplication
import au.com.callready.data.phone.PhoneNumberNormaliser
import au.com.callready.testing.InMemoryDatabaseRule
import au.com.callready.testing.TestData
import au.com.callready.testing.libPhoneNumberNormaliser
import java.time.LocalDate
import java.util.concurrent.CopyOnWriteArrayList
import java.util.concurrent.Executors
import kotlin.coroutines.cancellation.CancellationException
import kotlinx.coroutines.CoroutineDispatcher
import kotlinx.coroutines.asCoroutineDispatcher
import kotlinx.coroutines.test.StandardTestDispatcher
import kotlinx.coroutines.test.TestScope
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotEquals
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.shadows.ShadowLog

/**
 * [LocalCallerMatcher] over the real in-memory database and the real normaliser. The DAOs are
 * wrapped only to record which queries run, in which order and on which thread.
 *
 * Numbers are ACMA fiction numbers (see [TestData]).
 */
@RunWith(AndroidJUnit4::class)
class LocalCallerMatcherTest {

    @get:Rule
    val db = InMemoryDatabaseRule()

    private val applicationDao get() = db.database.applicationDao()
    private val contactDao get() = db.database.contactDao()
    private val phoneNumberDao get() = db.database.phoneNumberDao()
    private val normaliser = libPhoneNumberNormaliser()

    /** Every query the matcher made, in order, and the thread each was called from. */
    private val queries = CopyOnWriteArrayList<String>()
    private val queryThreads = CopyOnWriteArrayList<String>()

    private inner class RecordingContactDao(private val real: ContactDao) : ContactDao by real {
        override suspend fun findByE164(e164: String): List<ContactWithApplication> {
            queries += "findByE164($e164)"
            queryThreads += Thread.currentThread().name
            return real.findByE164(e164)
        }
    }

    private inner class RecordingApplicationDao(private val real: ApplicationDao) : ApplicationDao by real {
        override suspend fun countLive(): Int {
            queries += "countLive"
            queryThreads += Thread.currentThread().name
            return real.countLive()
        }
    }

    private fun TestScope.matcher(
        dispatcher: CoroutineDispatcher = StandardTestDispatcher(testScheduler),
        normaliser: PhoneNumberNormaliser = this@LocalCallerMatcherTest.normaliser,
        contactDao: ContactDao = RecordingContactDao(this@LocalCallerMatcherTest.contactDao),
        applicationDao: ApplicationDao = RecordingApplicationDao(this@LocalCallerMatcherTest.applicationDao),
    ) = LocalCallerMatcher(normaliser, contactDao, applicationDao, dispatcher)

    /**
     * Saves an application with one contact holding [writtenNumber], normalised exactly as the
     * save flow will do it. Returns the stored contact.
     */
    private suspend fun savedContact(
        writtenNumber: String,
        status: ApplicationStatus = ApplicationStatus.APPLIED,
        appliedOn: LocalDate? = LocalDate.of(2026, 11, 4),
        roleTitle: String = "Demo Graduate Analyst",
    ): ContactEntity {
        val applicationId = applicationDao.insert(
            TestData.application(roleTitle = roleTitle, status = status, appliedOn = appliedOn),
        )
        val contact = ContactEntity(
            applicationId = applicationId,
            name = "Demo Recruiter",
            organisation = "Example Careers Pty Ltd",
        )
        val contactId = contactDao.insert(contact)
        val e164 = requireNotNull(normaliser.normalise(writtenNumber)) { "test number did not normalise" }
        phoneNumberDao.insert(TestData.phoneNumber(contactId, e164))
        return contact.copy(id = contactId)
    }

    /** What the matcher logged. Robolectric clears the log between tests. */
    private fun matcherLogs() = ShadowLog.getLogsForTag("CallerMatcher")

    /**
     * Asserts the matcher logged exactly one error per entry of [causes], in order, each naming
     * that exception class, and that [number] appears nowhere in any entry: not in the message
     * and not in a logged throwable (whose stack trace would include every message in its cause
     * chain).
     */
    private fun assertErrorsLoggedWithout(number: String, vararg causes: Class<out Throwable>) {
        val logs = matcherLogs()
        assertEquals("log entries: ${logs.map { it.msg }}", causes.size, logs.size)
        val forms = listOf(number, number.removePrefix("+"), "0" + number.removePrefix("+61"))
        for ((entry, cause) in logs.zip(causes)) {
            assertEquals(Log.ERROR, entry.type)
            assertTrue("expected ${cause.name} in <${entry.msg}>", entry.msg.contains(cause.name))
            val everything = entry.msg + "\n" + (entry.throwable?.stackTraceToString() ?: "")
            for (form in forms) {
                assertFalse("the log entry contains the number as <$form>", everything.contains(form))
            }
            assertFalse(
                "the log message contains the number's digits",
                entry.msg.filter(Char::isDigit).contains(number.takeLast(9)),
            )
        }
    }

    /** A database failure whose message and cause both contain [number], as a careless driver might produce. */
    private fun failureMentioning(number: String) =
        SQLiteException("synthetic failure while looking up $number", IllegalStateException("cause mentions $number"))

    /** Applications with no contacts, so they only affect the live count. */
    private suspend fun applicationsWithoutContacts(vararg statuses: ApplicationStatus) {
        statuses.forEach { applicationDao.insert(TestData.application(status = it)) }
    }

    // --- Saved contact ---

    @Test
    fun `a saved number returns the contact, its application and the normalised number`() = runTest {
        val contact = savedContact(TestData.MOBILE_1)

        val result = matcher().match(TestData.MOBILE_1)

        val expectedApplication = applicationDao.getById(contact.applicationId)!!
        assertEquals(CallerMatch.SavedContact(contact, expectedApplication, TestData.MOBILE_1), result)
        result as CallerMatch.SavedContact
        // The headline fields S4-3 needs, without another query.
        assertEquals("Demo Recruiter", result.contact.name)
        assertEquals("Example Careers Pty Ltd", result.contact.organisation)
        assertEquals("Demo Graduate Analyst", result.application.roleTitle)
        assertEquals("Example Health Pty Ltd", result.application.employer)
        assertEquals(LocalDate.of(2026, 11, 4), result.application.appliedOn)
        assertEquals(contact.applicationId, result.application.id)
    }

    @Test
    fun `a saved contact is answered with one query and the live count is not read`() = runTest {
        savedContact(TestData.MOBILE_1)
        applicationsWithoutContacts(ApplicationStatus.INTERVIEW)

        matcher().match(TestData.MOBILE_1)

        assertEquals(listOf("findByE164(${TestData.MOBILE_1})"), queries)
    }

    @Test
    fun `one number on two applications returns the live one, even when the other is newer`() = runTest {
        savedContact(TestData.MOBILE_3, ApplicationStatus.REJECTED, LocalDate.of(2026, 11, 20), "Demo Rejected Role")
        val live = savedContact(TestData.MOBILE_3, ApplicationStatus.INTERVIEW, LocalDate.of(2026, 8, 1), "Demo Live Role")

        val result = matcher().match(TestData.MOBILE_3)

        result as CallerMatch.SavedContact
        assertEquals(live.applicationId, result.application.id)
        assertEquals("Demo Live Role", result.application.roleTitle)
        assertEquals(ApplicationStatus.INTERVIEW, result.application.status)
    }

    @Test
    fun `with several live matches the first row of the lookup is returned as it comes`() = runTest {
        savedContact(TestData.MOBILE_4, ApplicationStatus.APPLIED, LocalDate.of(2026, 9, 1), "Demo Older Role")
        val newest = savedContact(TestData.MOBILE_4, ApplicationStatus.CONTACTED, LocalDate.of(2026, 10, 1), "Demo Newer Role")
        savedContact(TestData.MOBILE_4, ApplicationStatus.APPLIED, null, "Demo Undated Role")

        val result = matcher().match(TestData.MOBILE_4)

        val firstRow = contactDao.findByE164(TestData.MOBILE_4).first()
        result as CallerMatch.SavedContact
        assertEquals(firstRow.application, result.application)
        assertEquals(newest.applicationId, result.application.id)
    }

    // --- Unknown number ---

    @Test
    fun `an unknown number with live applications is a possible recruiter with the live count`() = runTest {
        savedContact(TestData.MOBILE_1)
        applicationsWithoutContacts(
            ApplicationStatus.CONTACTED, ApplicationStatus.INTERVIEW,
            ApplicationStatus.REJECTED, ApplicationStatus.DRAFT, ApplicationStatus.OFFER,
        )

        val result = matcher().match(TestData.UNSAVED_NUMBER)

        // MOBILE_1's application (Applied) plus Contacted and Interview.
        assertEquals(CallerMatch.PossibleRecruiter(liveApplicationCount = 3, e164 = TestData.UNSAVED_NUMBER), result)
        assertEquals(listOf("findByE164(${TestData.UNSAVED_NUMBER})", "countLive"), queries)
    }

    @Test
    fun `an unknown number with no live applications is silent`() = runTest {
        savedContact(TestData.MOBILE_1, ApplicationStatus.REJECTED)
        applicationsWithoutContacts(ApplicationStatus.CLOSED, ApplicationStatus.WITHDRAWN, ApplicationStatus.DRAFT)

        assertEquals(CallerMatch.Silent, matcher().match(TestData.UNSAVED_NUMBER))
        // Silent because nothing is live, not because something failed.
        assertEquals(emptyList<Any>(), matcherLogs())
    }

    @Test
    fun `an empty database is silent for every kind of number`() = runTest {
        val matcher = matcher()

        for (number in listOf(TestData.MOBILE_1, "0491 570 156", null, "", "Private")) {
            assertEquals("number <$number>", CallerMatch.Silent, matcher.match(number))
        }
    }

    // --- Withheld or unreadable number ---

    @Test
    fun `a withheld number with live applications is a possible recruiter and skips the contact lookup`() = runTest {
        savedContact(TestData.MOBILE_1)
        applicationsWithoutContacts(ApplicationStatus.INTERVIEW, ApplicationStatus.CLOSED)

        val result = matcher().match(null)

        assertEquals(CallerMatch.PossibleRecruiter(liveApplicationCount = 2, e164 = null), result)
        assertEquals(listOf("countLive"), queries)
    }

    @Test
    fun `every withheld or unreadable form skips the lookup and reaches the live count`() = runTest {
        applicationsWithoutContacts(ApplicationStatus.APPLIED)
        val matcher = matcher()

        for (raw in listOf("", "   ", "Private", "Unknown", "anonymous", "-1", "-2", "tel:", "5550 0100", "0061 491 570 156")) {
            queries.clear()

            val result = matcher.match(raw)

            assertEquals("number <$raw>", CallerMatch.PossibleRecruiter(liveApplicationCount = 1, e164 = null), result)
            assertEquals("number <$raw>", listOf("countLive"), queries)
        }
    }

    @Test
    fun `a withheld number with no live applications is silent`() = runTest {
        savedContact(TestData.MOBILE_1, ApplicationStatus.OFFER)
        applicationsWithoutContacts(ApplicationStatus.REJECTED, ApplicationStatus.DRAFT)

        assertEquals(CallerMatch.Silent, matcher().match(null))
        assertEquals(listOf("countLive"), queries)
        assertEquals(emptyList<Any>(), matcherLogs())
    }

    // --- End to end: saved in one form, the call arrives in another ---

    @Test
    fun `a number saved in one written form matches a call that arrives in another`() = runTest {
        val landline = savedContact("(02) 5550 0100", roleTitle = "Demo Landline Role")
        val mobile = savedContact("+61 491 570 156", roleTitle = "Demo Mobile Role")
        // How Android renders a telecom handle: Uri.fromParts percent-encodes the plus.
        val handle = Uri.fromParts("tel", "+61255500100", null)
        assertEquals("tel:%2B61255500100", handle.toString())
        val matcher = matcher()

        val incoming = mapOf(
            "0011 61 2 5550 0100" to landline,
            "+61255500100" to landline,
            "tel:+61-2-5550-0100" to landline,
            handle.toString() to landline,
            handle.schemeSpecificPart to landline,
            "0491570156" to mobile,
            "61491570156" to mobile,
        )
        for ((raw, expected) in incoming) {
            val result = matcher.match(raw)

            assertTrue("number <$raw> gave $result", result is CallerMatch.SavedContact)
            assertEquals("number <$raw>", expected, (result as CallerMatch.SavedContact).contact)
        }
    }

    // --- Threading ---

    @Test
    fun `normalising and both queries run on the injected dispatcher, not the caller's thread`() = runTest {
        val executor = Executors.newSingleThreadExecutor { Thread(it, "injected-background") }
        try {
            applicationsWithoutContacts(ApplicationStatus.APPLIED)
            var normaliserThread: String? = null
            val recordingNormaliser = object : PhoneNumberNormaliser {
                override fun normalise(raw: String?): String? {
                    normaliserThread = Thread.currentThread().name
                    return normaliser.normalise(raw)
                }
            }

            val result = matcher(dispatcher = executor.asCoroutineDispatcher(), normaliser = recordingNormaliser)
                .match(TestData.UNSAVED_NUMBER)

            assertEquals(CallerMatch.PossibleRecruiter(1, TestData.UNSAVED_NUMBER), result)
            assertNotEquals("injected-background", Thread.currentThread().name)
            assertEquals("injected-background", normaliserThread)
            assertEquals(listOf("findByE164(${TestData.UNSAVED_NUMBER})", "countLive"), queries)
            assertEquals(listOf("injected-background", "injected-background"), queryThreads)
        } finally {
            executor.shutdownNow()
        }
    }

    // --- Failures ---

    /** A contact DAO whose lookup always fails with a message that mentions the number. */
    private fun failingLookup() = object : ContactDao by contactDao {
        override suspend fun findByE164(e164: String): List<ContactWithApplication> = throw failureMentioning(e164)
    }

    /** An application DAO whose live count always fails, with a message that mentions [number]. */
    private fun failingLiveCount(number: String) = RecordingApplicationDao(
        object : ApplicationDao by applicationDao {
            override suspend fun countLive(): Int = throw failureMentioning(number)
        },
    )

    @Test
    fun `a failing contact lookup still gives a possible recruiter when applications are live`() = runTest {
        applicationsWithoutContacts(ApplicationStatus.APPLIED, ApplicationStatus.INTERVIEW)

        val result = matcher(contactDao = failingLookup()).match(TestData.MOBILE_1)

        assertEquals(CallerMatch.PossibleRecruiter(liveApplicationCount = 2, e164 = TestData.MOBILE_1), result)
        assertEquals(listOf("countLive"), queries)
        assertErrorsLoggedWithout(TestData.MOBILE_1, SQLiteException::class.java)
    }

    @Test
    fun `a failing contact lookup is silent when nothing is live`() = runTest {
        applicationsWithoutContacts(ApplicationStatus.REJECTED, ApplicationStatus.DRAFT)

        val result = matcher(contactDao = failingLookup()).match(TestData.MOBILE_1)

        assertEquals(CallerMatch.Silent, result)
        assertEquals(listOf("countLive"), queries)
        assertErrorsLoggedWithout(TestData.MOBILE_1, SQLiteException::class.java)
    }

    @Test
    fun `a saved contact whose application holds an unrecognised status does not silence the call`() = runTest {
        val contact = savedContact(TestData.MOBILE_1)
        applicationsWithoutContacts(ApplicationStatus.INTERVIEW)
        // A status this app version does not know, as a newer version or a bad import could leave behind.
        db.database.useWriterConnection {
            it.executeSQL("UPDATE application SET status = 'Shortlisted' WHERE id = ${contact.applicationId}")
        }
        val direct = runCatching { contactDao.findByE164(TestData.MOBILE_1) }.exceptionOrNull()
        assertTrue("precondition: mapping the row must fail, got $direct", direct is IllegalArgumentException)
        val matcher = matcher()

        // The bad row is no longer live; the Interview application still is.
        assertEquals(CallerMatch.PossibleRecruiter(1, TestData.MOBILE_1), matcher.match(TestData.MOBILE_1))
        assertErrorsLoggedWithout(TestData.MOBILE_1, IllegalArgumentException::class.java)
        // Calls whose lookup does not reach the bad row are unaffected.
        assertEquals(CallerMatch.PossibleRecruiter(1, TestData.UNSAVED_NUMBER), matcher.match(TestData.UNSAVED_NUMBER))
        assertEquals(CallerMatch.PossibleRecruiter(1, null), matcher.match(null))
    }

    @Test
    fun `a failing live count gives Silent instead of throwing`() = runTest {
        val result = matcher(applicationDao = failingLiveCount(TestData.UNSAVED_NUMBER)).match(TestData.UNSAVED_NUMBER)

        assertEquals(CallerMatch.Silent, result)
        assertEquals(listOf("findByE164(${TestData.UNSAVED_NUMBER})", "countLive"), queries)
        assertErrorsLoggedWithout(TestData.UNSAVED_NUMBER, SQLiteException::class.java)
    }

    @Test
    fun `a failing contact lookup and a failing live count give Silent and log both`() = runTest {
        val result = matcher(contactDao = failingLookup(), applicationDao = failingLiveCount(TestData.MOBILE_1))
            .match(TestData.MOBILE_1)

        assertEquals(CallerMatch.Silent, result)
        assertEquals(listOf("countLive"), queries)
        assertErrorsLoggedWithout(TestData.MOBILE_1, SQLiteException::class.java, SQLiteException::class.java)
    }

    @Test
    fun `a normaliser that throws is treated as an unreadable number and the live count still decides`() = runTest {
        applicationsWithoutContacts(ApplicationStatus.APPLIED)
        val broken = object : PhoneNumberNormaliser {
            override fun normalise(raw: String?): String? = throw IllegalStateException("cannot read $raw")
        }

        val result = matcher(normaliser = broken).match(TestData.MOBILE_1)

        assertEquals(CallerMatch.PossibleRecruiter(liveApplicationCount = 1, e164 = null), result)
        assertEquals(listOf("countLive"), queries)
        assertErrorsLoggedWithout(TestData.MOBILE_1, IllegalStateException::class.java)
    }

    @Test
    fun `cancellation in the contact lookup is passed through, not turned into an outcome`() = runTest {
        applicationsWithoutContacts(ApplicationStatus.APPLIED)
        val cancelled = object : ContactDao by contactDao {
            override suspend fun findByE164(e164: String): List<ContactWithApplication> =
                throw CancellationException("synthetic cancellation")
        }

        val error = runCatching { matcher(contactDao = cancelled).match(TestData.MOBILE_1) }.exceptionOrNull()

        assertTrue("expected the cancellation to propagate but got $error", error is CancellationException)
        assertEquals(emptyList<String>(), queries)
    }

    @Test
    fun `cancellation in the live count is passed through, not turned into an outcome`() = runTest {
        val cancelled = object : ApplicationDao by applicationDao {
            override suspend fun countLive(): Int = throw CancellationException("synthetic cancellation")
        }

        val error = runCatching { matcher(applicationDao = cancelled).match(null) }.exceptionOrNull()

        assertTrue("expected the cancellation to propagate but got $error", error is CancellationException)
    }
}
