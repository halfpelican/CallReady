package au.com.callready.data.demo

import au.com.callready.testing.AcmaFictionNumbers
import au.com.callready.testing.DemoDataTesting.rawBundledFiles
import au.com.callready.testing.DemoDataTesting.rawDemoDataDirectory
import au.com.callready.testing.SyntheticDataGuard
import java.io.File
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * Keeps real personal data out of demo-data/, which is published in a public repo. Scans every raw
 * file in the directory, README included, not just what the loader reads. Plain JVM test: the
 * directory comes from the `callready.demoDataDir` system property that Gradle sets.
 *
 * The detector self-tests at the bottom prove the scans can actually fail, so the guard can never
 * pass because a pattern quietly stopped matching anything.
 */
class DemoDataFilesGuardTest {

    private val root = rawDemoDataDirectory()
    private val files: List<File> = root.walkTopDown().filter { it.isFile }.sortedBy { it.path }.toList()
    private val guard = SyntheticDataGuard()

    @Test
    fun `the guard is scanning the real demo-data directory`() {
        assertTrue("$root has no ${DemoDataReader.MANIFEST}", File(root, DemoDataReader.MANIFEST).isFile)
        assertTrue(File(root, "README.md").isFile)
        assertTrue("only ${files.size} files found under $root", files.size >= 10)
    }

    @Test
    fun `only text, JSON and Markdown files`() {
        val others = files.filter { it.extension !in setOf("txt", "json", "md") }.map(::relative)
        assertEquals(emptyList<String>(), others)
    }

    @Test
    fun `every file is plain printable ASCII`() {
        assertClean { guard.nonAsciiOffenders(it) }
    }

    @Test
    fun `every phone-number-like digit string is an allow-listed ACMA fiction number`() {
        assertClean { guard.phoneOffenders(it) }
    }

    @Test
    fun `every email address is at example dot com`() {
        assertClean { guard.emailOffenders(it) }
    }

    @Test
    fun `every URL and domain name is example dot com or example dot org`() {
        assertClean { guard.webOffenders(it) }
    }

    @Test
    fun `every bundled file is referenced by the manifest, so the loader checks every one`() {
        val manifest = DemoDataReader.strictJson.decodeFromString(
            DemoSetFile.serializer(),
            File(root, DemoDataReader.MANIFEST).readText(),
        )
        val referenced = manifest.applications.flatMap { app ->
            listOfNotNull(app.snapshot?.adFile, app.snapshot?.resumeFile, app.prepCard?.file)
        }.toSet() + DemoDataReader.MANIFEST

        assertEquals(rawBundledFiles().keys, referenced)
    }

    // --- Detector self-tests (no real data: bad examples use reserved fiction ranges and domains) ---

    @Test
    fun `the phone detector flags numbers outside the allow-list in every common format`() {
        // Inside the ACMA (02) 5550 fiction block, so certainly not real, but not on the allow-list; then
        // unusable shapes: no area code, an unassigned country code, six digits that dial nothing.
        val notAllowed = listOf(
            "(02) 5550 1234", "02 5550 1234", "0255501234", "+61 2 5550 1234", "+61255501234", "02-5550-1234",
            "02.5550.1234", "5550 1234", "+999 1234 5678", "55 50 12",
        )
        for (text in notAllowed) {
            assertEquals(text, listOf(text), guard.phoneOffenders("Call $text today."))
        }
        // Allowed numbers in any format pass; short digit runs are ignored.
        val fine = "0491 570 156, +61 491 570 157, (03) 7010 2481, 0255503170, 12 weeks, 2 to 3 days, 10:30, 40000"
        assertEquals(emptyList<String>(), guard.phoneOffenders(fine))
        assertTrue("+61491570156" in AcmaFictionNumbers.allowedE164)
    }

    @Test
    fun `the phone detector flags numbers pasted with slashes, underscores, commas, tabs or Unicode spaces and dashes`() {
        val nbsp = Char(0x00A0)
        val thinSpace = Char(0x2009)
        val enDash = Char(0x2013)
        // All inside the ACMA (02) 5550 fiction block, not on the allow-list.
        val notAllowed = listOf(
            "02/5550/1234", "+61/2/5550/1234", "02_5550_1234", "02,5550,1234", "02\t5550\t1234",
            "02${nbsp}5550${nbsp}1234", "02${thinSpace}5550${thinSpace}1234", "02${enDash}5550${enDash}1234",
            "(02)/5550-1234", "02 - 5550 - 1234", "02 5550 12 34",
        )
        for (text in notAllowed) {
            assertEquals(text, listOf(text), guard.phoneOffenders("Call $text today."))
        }
    }

    @Test
    fun `lists and figures stay clean, and allowed numbers pass however they are punctuated`() {
        val fine = listOf(
            "0491 570 156, 0491 570 157 and (03) 7010 2481",
            "0491/570/156", "0491_570_156", "0491,570,156", "+61\t491\t570\t156",
            "10, 20, 30, 40 and 50 hours", "\$65,000 to \$75,000", "2/3 days a week", "rated 4.5/5",
        )
        for (text in fine) {
            assertEquals(text, emptyList<String>(), guard.phoneOffenders(text))
        }
    }

    @Test
    fun `the email detector flags any domain but example dot com`() {
        assertEquals(listOf("someone@mail.invalid"), guard.emailOffenders("write to someone@mail.invalid now"))
        assertEquals(listOf("x@jobs.example.com"), guard.emailOffenders("x@jobs.example.com"))
        assertEquals(1, guard.emailOffenders("ping me @handle").size)
        assertEquals(emptyList<String>(), guard.emailOffenders("jordan.sample@example.com and graduates@EXAMPLE.com"))
    }

    @Test
    fun `the web detector flags hosts and bare domains outside example dot com and org`() {
        assertEquals(listOf("careers.invalid"), guard.webOffenders("see https://careers.invalid/jobs"))
        assertEquals(listOf("jobs.example.net"), guard.webOffenders("see https://jobs.example.net/x"))
        assertEquals(listOf("jobs.example.com"), guard.webOffenders("see http://jobs.example.com"))
        assertEquals(listOf("someboard.com.au"), guard.webOffenders("listed on someboard.com.au"))
        assertEquals(listOf("notarealemployer.careers"), guard.webOffenders("apply at notarealemployer.careers today"))
        assertEquals(listOf("www.notarealemployer.xyz"), guard.webOffenders("see www.notarealemployer.xyz/jobs"))
        val fine = "https://example.com/jobs/1, https://example.org/museum, example.com, a@example.com, Node.js, " +
            "team.global@example.com, demo-set.json, demo-resume.txt, AcmaFictionNumbers.kt, README.md"
        assertEquals(emptyList<String>(), guard.webOffenders(fine))
    }

    @Test
    fun `the ASCII detector flags smart quotes and other non-ASCII characters`() {
        val text = "it${Char(0x2019)}s 2023${Char(0x2013)}2026" // a smart apostrophe and an en dash
        assertEquals(listOf("U+2019", "U+2013"), guard.nonAsciiOffenders(text))
        assertEquals(emptyList<String>(), guard.nonAsciiOffenders("plain text\twith tabs\r\nand newlines"))
    }

    // --- Helpers ---

    private fun relative(file: File): String = file.relativeTo(root).invariantSeparatorsPath

    /** Runs [scan] over every file, line by line, and fails listing every offender with its location. */
    private fun assertClean(scan: (String) -> List<String>) {
        val offenders = files.flatMap { file ->
            file.readText().lines().flatMapIndexed { index, line ->
                scan(line).map { "${relative(file)}:${index + 1}: $it" }
            }
        }
        assertEquals(emptyList<String>(), offenders)
    }
}
