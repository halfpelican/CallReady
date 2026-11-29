package au.com.callready.data.phone

import au.com.callready.testing.AcmaFictionNumbers
import au.com.callready.testing.libPhoneNumberNormaliser
import com.google.i18n.phonenumbers.PhoneNumberUtil
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.junit.runners.Parameterized

/**
 * Canary for the numbers tests and demo data rely on: every entry of [AcmaFictionNumbers], the
 * ACMA numbers reserved for fiction that docs/decisions/2026-11-29-stage1-library-versions.md
 * section 6 lists as confirmed, plus the specific block numbers demo-data/ uses.
 * Source: https://www.acma.gov.au/phone-numbers-use-tv-shows-films-and-creative-works
 *
 * The geographic blocks are whole 10,000-number blocks, so each is sampled at both edges.
 *
 * Two checks per number:
 * - It normalises to the expected E.164. This is what matching depends on.
 * - libphonenumber accepts it as valid. The normaliser does not use validity, so a failure here
 *   would not break matching; it means a libphonenumber upgrade reclassified a fiction range,
 *   which anything else that checks validity (such as a "this number looks wrong" hint) would
 *   then trip over. All of them are valid with 9.0.44.
 */
@RunWith(Parameterized::class)
class AcmaFictionNumberCanaryTest(
    @Suppress("unused") private val label: String,
    private val written: String,
    private val expected: String,
) {

    private val normaliser = libPhoneNumberNormaliser()
    private val util = PhoneNumberUtil.getInstance()

    @Test
    fun `normalises to the expected E164`() {
        assertEquals(expected, normaliser.normalise(written))
    }

    @Test
    fun `libphonenumber accepts it as a valid number`() {
        assertTrue("$written is no longer valid in this libphonenumber", util.isValidNumber(util.parse(written, "AU")))
    }

    companion object {
        @JvmStatic
        @Parameterized.Parameters(name = "{0}")
        fun numbers(): List<Array<Any>> =
            AcmaFictionNumbers.entries.map { arrayOf<Any>(it.label, it.written, it.e164) }
    }
}
