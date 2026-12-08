package au.com.callready.data.demo

import androidx.test.ext.junit.runners.AndroidJUnit4
import au.com.callready.testing.DemoDataTesting.assetDemoDataSource
import au.com.callready.testing.DemoDataTesting.repository
import au.com.callready.testing.InMemoryDatabaseRule
import au.com.callready.testing.OverridingDemoDataSource
import au.com.callready.testing.dump
import au.com.callready.testing.insertSyncedGraph
import kotlinx.coroutines.test.TestScope
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith

/**
 * A broken demo file must fail the load loudly ([DemoDataException] naming the problem) and change
 * nothing. Each case takes the real bundled file and breaks one thing in it.
 *
 * Every case starts from a database with synced rows, outbox notes, the sync state and an earlier
 * good load, so "nothing changed" means the earlier demo set and everything else are still exactly
 * there. The snapshot, match-score and call-log sections are still checked although not stored.
 */
@RunWith(AndroidJUnit4::class)
class DemoDataMalformedTest {

    @get:Rule
    val db = InMemoryDatabaseRule()

    private val real = assetDemoDataSource()
    private val manifest = real.read(DemoDataReader.MANIFEST).toString(Charsets.UTF_8)
    private val healthCard = real.read("prep-cards/health-intern.json").toString(Charsets.UTF_8)

    // --- Unknown or missing keys, malformed JSON ---

    @Test
    fun `an unknown key fails, including an attempt to set isDemo`() = runTest {
        assertLoadFails(
            manifestWith("\"roleType\": \"Internship\",", "\"roleType\": \"Internship\", \"isDemo\": false,"),
            "isDemo",
        )
    }

    @Test
    fun `a misspelt optional key fails instead of being ignored`() = runTest {
        assertLoadFails(manifestWith("\"nextStepDue\": { \"day\": 2 },", "\"nextStepDeu\": { \"day\": 2 },"), "nextStepDeu")
    }

    @Test
    fun `a call log without an explicit number fails, so a forgotten number cannot pass as withheld`() = runTest {
        assertLoadFails(manifestWith("\"number\": null,", ""), "number")
    }

    @Test
    fun `malformed JSON fails`() = runTest {
        assertLoadFails(mapOf(DemoDataReader.MANIFEST to manifest.dropLast(20).toByteArray()), DemoDataReader.MANIFEST)
    }

    @Test
    fun `an unsupported format version fails`() = runTest {
        assertLoadFails(manifestWith("\"formatVersion\": 1", "\"formatVersion\": 2"), "formatVersion is 2")
    }

    // --- Bad values ---

    @Test
    fun `an unknown status fails`() = runTest {
        assertLoadFails(manifestWith("\"status\": \"Contacted\"", "\"status\": \"Shortlisted\""), "status 'Shortlisted'")
    }

    @Test
    fun `an unknown source fails`() = runTest {
        assertLoadFails(manifestWith("\"source\": \"Seek\"", "\"source\": \"Jobs board\""), "source 'Jobs board'")
    }

    @Test
    fun `an unknown call type fails`() = runTest {
        assertLoadFails(manifestWith("\"callType\": \"admin\"", "\"callType\": \"Admin\""), "callType 'Admin'")
    }

    @Test
    fun `a contact number that does not normalise fails instead of being skipped`() = runTest {
        // A local number without its area code: possible on its own, never matchable (normaliser rule 5).
        assertLoadFails(
            manifestWith("{ \"number\": \"0491 570 156\", \"label\": \"mobile\" }", "{ \"number\": \"5550 0100\", \"label\": \"mobile\" }"),
            "contacts[0], phoneNumbers[0]",
            "'5550 0100' does not normalise",
        )
    }

    @Test
    fun `a call log number that does not normalise fails`() = runTest {
        assertLoadFails(manifestWith("\"number\": \"+61 491 570 158\"", "\"number\": \"not a number\""), "callLogs[1]", "does not normalise")
    }

    @Test
    fun `a null contact number fails`() = runTest {
        assertLoadFails(manifestWith("{ \"number\": \"(02) 5550 3170\"", "{ \"number\": null"), DemoDataReader.MANIFEST)
    }

    @Test
    fun `a score outside 0 to 100 fails`() = runTest {
        assertLoadFails(manifestWith("\"score\": 78", "\"score\": 101"), "score 101")
    }

    @Test
    fun `a time that is not HH mm fails`() = runTest {
        assertLoadFails(manifestWith("\"time\": \"21:40\"", "\"time\": \"9:40 pm\""), "'9:40 pm' is not a 24-hour HH:mm time")
    }

    @Test
    fun `a day offset far from the load date fails`() = runTest {
        assertLoadFails(manifestWith("\"appliedOn\": { \"day\": -24 }", "\"appliedOn\": { \"day\": -2400 }"), "appliedOn.day -2400")
    }

    @Test
    fun `a blank required value fails`() = runTest {
        assertLoadFails(manifestWith("\"roleTitle\": \"Digital Health Intern\"", "\"roleTitle\": \" \""), "roleTitle is blank")
    }

    @Test
    fun `a blank optional value fails instead of being stored`() = runTest {
        assertLoadFails(manifestWith("\"role\": \"Senior Recruiter\"", "\"role\": \"\""), "role is blank")
    }

    @Test
    fun `a repeated application key fails`() = runTest {
        assertLoadFails(manifestWith("\"key\": \"freight-data-intern\"", "\"key\": \"health-intern\""), "repeated: [health-intern]")
    }

    // --- Referenced files ---

    @Test
    fun `a missing ad file fails`() = runTest {
        assertLoadFails(
            manifestWith("\"adFile\": \"job-ads/health-intern.txt\"", "\"adFile\": \"job-ads/no-such-ad.txt\""),
            "job-ads/no-such-ad.txt: is missing",
        )
    }

    @Test
    fun `a path outside its folder fails before anything is read`() = runTest {
        assertLoadFails(
            manifestWith("\"adFile\": \"job-ads/health-intern.txt\"", "\"adFile\": \"../job-ads/health-intern.txt\""),
            "must be a .txt or .json file under job-ads/",
        )
    }

    @Test
    fun `an ad file that is not UTF-8 fails`() = runTest {
        val notUtf8 = byteArrayOf(0x41, 0xC3.toByte(), 0x28)
        assertLoadFails(mapOf("job-ads/health-intern.txt" to notUtf8), "job-ads/health-intern.txt: is not valid UTF-8")
    }

    @Test
    fun `an unknown key in a prep card fails`() = runTest {
        val card = replaced(healthCard, "\"pitch60s\":", "\"pitch90s\": \"extra\",\n  \"pitch60s\":")
        assertLoadFails(mapOf("prep-cards/health-intern.json" to card.toByteArray()), "prep-cards/health-intern.json", "pitch90s")
    }

    @Test
    fun `a prep card over the section 7 limits fails`() = runTest {
        val card = replaced(healthCard, "\"keyRequirements\": [", "\"keyRequirements\": [\n    \"A seventh requirement\",")
        assertLoadFails(
            mapOf("prep-cards/health-intern.json" to card.toByteArray()),
            "keyRequirements has 7 items; SPEC section 7 allows at most 6",
        )
    }

    @Test
    fun `a prep card missing a section 7 field fails`() = runTest {
        val card = replaced(healthCard, "\"questionsToAsk\": [", "\"questionsWeMightAsk\": [")
        assertLoadFails(mapOf("prep-cards/health-intern.json" to card.toByteArray()), "prep-cards/health-intern.json")
    }

    // --- Helpers ---

    private fun manifestWith(target: String, replacement: String): Map<String, ByteArray> =
        mapOf(DemoDataReader.MANIFEST to replaced(manifest, target, replacement).toByteArray())

    /** Replaces the first [target]; fails if the real file no longer contains it (fixture out of date). */
    private fun replaced(text: String, target: String, replacement: String): String {
        assertTrue("fixture out of date: the bundled file no longer contains <$target>", text.contains(target))
        return text.replaceFirst(target, replacement)
    }

    private suspend fun TestScope.assertLoadFails(overrides: Map<String, ByteArray>, vararg messageParts: String) {
        db.database.insertSyncedGraph()
        repository(db.database).load()
        val before = db.database.dump()

        val error = runCatching { repository(db.database, source = OverridingDemoDataSource(real, overrides)).load() }
            .exceptionOrNull()

        assertTrue("expected DemoDataException, got $error", error is DemoDataException)
        for (part in messageParts) {
            assertTrue("<${error!!.message}> should mention <$part>", error.message!!.contains(part))
        }
        assertEquals("a failed load must not change the database", before, db.database.dump())
    }
}
