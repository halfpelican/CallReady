package au.com.callready.data.demo

import androidx.test.ext.junit.runners.AndroidJUnit4
import au.com.callready.data.local.entity.ApplicationSource
import au.com.callready.data.local.entity.ApplicationStatus
import au.com.callready.data.local.entity.CallType
import au.com.callready.testing.DemoDataTesting.EXPECTED_LIVE_COUNT
import au.com.callready.testing.DemoDataTesting.FIXED_CLOCK
import au.com.callready.testing.DemoDataTesting.UNSAVED_DEMO_NUMBER
import au.com.callready.testing.DemoDataTesting.assetDemoDataSource
import au.com.callready.testing.DemoDataTesting.rawBundledFiles
import au.com.callready.testing.DemoDataTesting.reader
import au.com.callready.testing.libPhoneNumberNormaliser
import java.time.Instant
import java.time.LocalDate
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith

/**
 * The content of the bundled demo set, read with [DemoDataReader] (no database): that it covers
 * what the demo needs, tells a consistent story, and stays obviously invented. The sections the
 * phone no longer stores (snapshots, match scores, call logs) are still read and checked here,
 * because the server-side demo corpus reads the same file.
 */
@RunWith(AndroidJUnit4::class)
class DemoDataSetTest {

    private val set = reader().read()
    private val today: LocalDate = LocalDate.now(FIXED_CLOCK)
    private val startOfToday: Instant = today.atStartOfDay(FIXED_CLOCK.zone).toInstant()
    private val applications = set.applications

    @Test
    fun `covers every status and a believable mix of role types and sources`() {
        assertEquals(ApplicationStatus.entries.toSet(), applications.map { it.application.status }.toSet())
        // The file predates the phone's "other" source (S4-1) and is not changed by it.
        assertEquals(
            ApplicationSource.entries.toSet() - ApplicationSource.OTHER,
            applications.mapNotNull { it.application.source }.toSet(),
        )
        assertTrue(applications.mapNotNull { it.application.roleType }.toSet().size >= 5)
        assertEquals(EXPECTED_LIVE_COUNT, applications.count { it.application.status?.isLive == true })
        assertTrue(applications.size in 8..10)
    }

    @Test
    fun `contains the caller alert situations the demo needs`() {
        val numbersByApplication = applications.associate { app ->
            app.key to app.contacts.flatMap { c -> c.phoneNumbers.map { it.e164 } }.toSet()
        }
        val byKey = applications.associateBy { it.key }
        fun isLive(key: String) = byKey.getValue(key).application.status?.isLive == true

        // A live application with no contact at all.
        assertTrue(applications.any { isLive(it.key) && it.contacts.isEmpty() })
        // One recruiter number on two applications: one live, one not.
        val shared = numbersByApplication.values.flatten().groupingBy { it }.eachCount().filterValues { it == 2 }.keys
        assertEquals(setOf("+61491570157"), shared)
        val sharedOn = numbersByApplication.filterValues { "+61491570157" in it }.keys.map(::isLive)
        assertEquals(setOf(true, false), sharedOn.toSet())
        // A contact with a number on a non-live application, and no other application with that number.
        val nonLiveOnly = applications.filter { !isLive(it.key) }.flatMap { numbersByApplication.getValue(it.key) } -
            applications.filter { isLive(it.key) }.flatMap { numbersByApplication.getValue(it.key) }.toSet()
        assertTrue("expected a number saved only on non-live applications", nonLiveOnly.isNotEmpty())
        // The README's "unknown caller" is not saved anywhere.
        val unknown = libPhoneNumberNormaliser().normalise(UNSAVED_DEMO_NUMBER)
        assertTrue(numbersByApplication.values.none { unknown in it })
        // At least one call from a withheld number (read and checked, not stored).
        assertTrue(applications.flatMap { it.callLogs }.any { it.e164 == null })
    }

    @Test
    fun `employers, organisations and people are obviously invented`() {
        for (app in applications) {
            assertTrue("employer <${app.application.employer}>", app.application.employer.startsWith("Example "))
            for (contact in app.contacts.map { it.contact }) {
                contact.organisation?.let { assertTrue("organisation <$it>", it.startsWith("Example ")) }
                val surname = contact.name.substringAfterLast(' ')
                assertTrue(
                    "contact name <${contact.name}> must use an obviously fake surname or be a team",
                    surname in FAKE_SURNAMES || contact.name.endsWith(" Team"),
                )
            }
        }
    }

    @Test
    fun `dates tell a consistent story whatever day the set is loaded`() {
        for (app in applications) {
            val a = app.application
            val label = app.key
            if (a.status == ApplicationStatus.DRAFT) {
                assertNull("$label: a draft has not been applied for", a.appliedOn)
                assertNull("$label: snapshots are taken on Applied", app.snapshot)
                assertTrue(label, app.callLogs.isEmpty() && app.contacts.isEmpty())
                continue
            }
            val appliedOn = requireNotNull(a.appliedOn) { "$label: every non-draft has an applied date" }
            val appliedAt = appliedOn.atStartOfDay(FIXED_CLOCK.zone).toInstant()
            assertTrue("$label: applied in the past", appliedOn.isBefore(today))
            a.closesOn?.let { assertTrue("$label: closes after it was applied for", it.isAfter(appliedOn)) }
            app.snapshot?.let {
                assertEquals("$label: snapshot taken on the day of applying", appliedOn, it.capturedAt.atZone(FIXED_CLOCK.zone).toLocalDate())
            }
            val instants = listOfNotNull(app.snapshot?.capturedAt, app.prepCard?.generatedAt, app.matchScore?.computedAt) +
                app.callLogs.map { it.startedAt }
            for (instant in instants) {
                assertTrue("$label: $instant is after applying", !instant.isBefore(appliedAt))
                // Before the start of the load day, so nothing is in the future whatever the load time.
                assertTrue("$label: $instant is in the past", instant.isBefore(startOfToday))
            }
            if (a.status?.isLive == true) {
                a.nextStepDue?.let { assertTrue("$label: a live next step is not overdue", !it.isBefore(today)) }
            }
        }
    }

    @Test
    fun `prep cards are cards within the limits, labelled as demo content`() {
        val cards = applications.mapNotNull { it.prepCard }
        assertEquals(2, cards.size)
        for (entity in cards) {
            val card = DemoDataReader.strictJson.decodeFromString(DemoPrepCard.serializer(), entity.json)
            assertEquals(emptyList<String>(), card.problems())
            assertTrue(card.keyRequirements.size in 1..DemoPrepCard.MAX_KEY_REQUIREMENTS)
            assertTrue(card.likelyQuestions.size in 1..DemoPrepCard.MAX_LIKELY_QUESTIONS)
            assertTrue(card.questionsToAsk.size in 1..DemoPrepCard.MAX_QUESTIONS_TO_ASK)
            assertTrue(card.stories.isNotEmpty())
            assertEquals("summary is two sentences: <${card.summary}>", 2, card.summary.trim().split(SENTENCE_END).size)
            assertEquals("demo-handwritten", entity.model)
        }
    }

    @Test
    fun `each prep card file parses strictly on its own`() {
        val source = assetDemoDataSource()
        val files = listOf("prep-cards/health-intern.json", "prep-cards/freight-data-intern.json")
        for (file in files) {
            val card = DemoDataReader.strictJson.decodeFromString(DemoPrepCard.serializer(), source.read(file).toString(Charsets.UTF_8))
            assertEquals(file, emptyList<String>(), card.problems())
        }
    }

    @Test
    fun `snapshots are read with the bundled ad text, though not stored`() {
        val adTexts = applications.mapNotNull { it.snapshot?.adText }.toSet()
        val bundledAds = rawBundledFiles().filterKeys { it.startsWith("job-ads/") }.values
            .map { it.readText().replace("\r\n", "\n").trimEnd() }.toSet()

        assertEquals(bundledAds, adTexts)
    }

    @Test
    fun `match scores are labelled as hand-written demo values`() {
        val scores = applications.mapNotNull { it.matchScore }
        assertEquals(3, scores.size)
        scores.forEach {
            assertEquals("demo-handwritten", it.method)
            assertTrue(it.score in 0..100)
            assertTrue(it.matchedSkills.isNotEmpty() && it.missingSkills.isNotEmpty())
        }
    }

    @Test
    fun `screens and interviews record the questions asked, and every call type appears`() {
        val calls = applications.flatMap { it.callLogs }
        val screensAndInterviews = calls.filter { it.callType == CallType.SCREEN || it.callType == CallType.INTERVIEW }
        assertTrue(screensAndInterviews.size >= 3)
        screensAndInterviews.forEach { assertTrue(it.questionsAsked.isNotEmpty()) }
        assertEquals(CallType.entries.toSet(), calls.map { it.callType }.toSet())
    }

    @Test
    fun `ids are demo ids made from the record's key and positions, and children point at their parents`() {
        for (app in applications) {
            val applicationId = "demo:${app.key}"
            assertEquals(applicationId, app.application.id)
            assertTrue(app.application.isDemo)
            app.prepCard?.let { assertEquals(applicationId, it.applicationId) }
            app.contacts.forEachIndexed { i, demoContact ->
                assertEquals("$applicationId:$i", demoContact.contact.id)
                assertEquals(applicationId, demoContact.contact.applicationId)
                demoContact.phoneNumbers.forEachIndexed { j, number ->
                    assertEquals("$applicationId:$i:$j", number.id)
                    assertEquals(demoContact.contact.id, number.contactId)
                }
            }
        }
        val allIds = applications.flatMap { app ->
            listOf(app.application.id) + app.contacts.flatMap { c -> listOf(c.contact.id) + c.phoneNumbers.map { it.id } }
        }
        assertEquals("ids are unique", allIds.size, allIds.toSet().size)
        assertTrue(allIds.all { it.startsWith(DemoIds.PREFIX) })
    }

    @Test
    fun `every application gets a distinct creation time from one reading of the clock, the first record newest`() {
        val created = applications.map { it.application.createdAt }

        assertEquals(FIXED_CLOCK.instant(), created.first())
        assertEquals(created.sortedDescending(), created)
        assertEquals(created.size, created.toSet().size)
        assertTrue(applications.all { it.application.updatedAt == it.application.createdAt })
    }

    private companion object {
        val FAKE_SURNAMES = setOf("Example", "Sample", "Demo", "Placeholder", "Mockup")
        val SENTENCE_END = Regex("(?<=[.!?])\\s+")
    }
}
