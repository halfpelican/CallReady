package au.com.callready.data.phone

import au.com.callready.testing.libPhoneNumberNormaliser
import com.google.i18n.phonenumbers.PhoneNumberUtil
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.junit.runners.Parameterized

/**
 * Canary for the numbers tests and demo data rely on: every ACMA number reserved for fiction
 * that docs/decisions/2026-11-29-stage1-library-versions.md section 6 lists as confirmed.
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
        private val mobiles = listOf(
            "0491 570 006", "0491 570 110", "0491 570 156", "0491 570 157", "0491 570 158", "0491 570 159",
            "0491 570 313", "0491 570 737", "0491 571 266", "0491 579 212", "0491 579 455", "0491 579 760",
        )

        private val landlineBlocks = listOf("02", "03", "07", "08").flatMap { area ->
            listOf("5550", "7010").map { block -> area to block }
        }

        @JvmStatic
        @Parameterized.Parameters(name = "{0}")
        fun numbers(): List<Array<Any>> {
            val mobileCases = mobiles.map { written ->
                arrayOf<Any>("mobile $written", written, "+61" + written.filter(Char::isDigit).drop(1))
            }
            val landlineCases = landlineBlocks.flatMap { (area, block) ->
                listOf("0000", "9999").map { edge ->
                    val written = "($area) $block $edge"
                    arrayOf<Any>("landline $written", written, "+61${area.drop(1)}$block$edge")
                }
            }
            val freephone = arrayOf<Any>("freephone 1800 160 401", "1800 160 401", "+611800160401")
            return mobileCases + landlineCases + listOf(freephone)
        }
    }
}
