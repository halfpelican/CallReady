package au.com.callready.data.phone

import au.com.callready.testing.AcmaFictionNumbers
import au.com.callready.testing.SharedPhoneNumberCases
import au.com.callready.testing.libPhoneNumberNormaliser
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.junit.runners.Parameterized

/**
 * The phone's normaliser against `shared/phone-number-cases.json`, the file the server's suite
 * reads too (C-12, "Phone numbers are compared as exact text"). The server stores a number as its
 * normaliser writes it and the phone compares exact text, so if the two ever disagreed about a
 * number, that contact would silently stop matching. One named result per case. Plain JUnit over
 * the real libphonenumber.
 */
@RunWith(Parameterized::class)
class SharedPhoneNumberCasesTest(
    @Suppress("unused") private val description: String,
    private val input: String?,
    private val expected: String?,
) {

    private val normaliser = libPhoneNumberNormaliser()

    @Test
    fun `the phone normalises the case as the shared file expects`() {
        assertEquals("input <$input>", expected, normaliser.normalise(input))
    }

    companion object {
        @JvmStatic
        @Parameterized.Parameters(name = "{0}")
        fun cases(): List<Array<Any?>> = SharedPhoneNumberCases.load().map { arrayOf(it.description, it.input, it.expected) }
    }
}

/** What the shared file must hold for the parameterised test above to mean anything. */
class SharedPhoneNumberCasesFileTest {

    private val cases = SharedPhoneNumberCases.load()

    private fun accepted(predicate: (SharedPhoneNumberCases.Case) -> Boolean) =
        cases.filter { it.expected != null && predicate(it) }

    @Test
    fun `the file is found and holds cases with unique descriptions`() {
        assertTrue("${SharedPhoneNumberCases.file()} holds no cases", cases.isNotEmpty())
        assertEquals(cases.size, cases.map { it.description }.toSet().size)
    }

    @Test
    fun `the file covers mobile, landline, +61, 0-prefixed, spaces and no number at all`() {
        // The forms the root CLAUDE.md asks number matching to be tested on.
        assertTrue("a mobile", accepted { it.expected!!.startsWith("+614") }.isNotEmpty())
        assertTrue("a landline", accepted { it.expected!![3] in "2378" }.isNotEmpty())
        assertTrue("a +61 form", accepted { it.input!!.startsWith("+61") }.isNotEmpty())
        assertTrue("a 0-prefixed form", accepted { it.input!!.startsWith("0") }.isNotEmpty())
        assertTrue("a form with spaces", accepted { ' ' in it.input!!.trim() }.isNotEmpty())
        val refused = cases.filter { it.expected == null }.map { it.input }
        assertTrue("none: null, a withheld caller", null in refused)
        assertTrue("none: empty", "" in refused)
    }

    @Test
    fun `every expected number is on the phone's allow-list of ACMA fiction numbers`() {
        val expected = cases.mapNotNull { it.expected }.toSet()

        assertTrue(expected.isNotEmpty())
        assertEquals(emptySet<String>(), expected - AcmaFictionNumbers.allowedE164)
    }
}
