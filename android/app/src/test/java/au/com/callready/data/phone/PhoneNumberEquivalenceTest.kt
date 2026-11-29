package au.com.callready.data.phone

import au.com.callready.testing.libPhoneNumberNormaliser
import org.junit.Assert.assertEquals
import org.junit.Test
import org.junit.runner.RunWith
import org.junit.runners.Parameterized

/**
 * Every way of writing the same number normalises to the same E.164, so a number saved in one
 * form matches a call that arrives in another. One named result per number.
 *
 * ACMA fiction numbers only, plus Ofcom's drama range for the UK number (see
 * PhoneNumberNormaliserTest for the sources).
 */
@RunWith(Parameterized::class)
class PhoneNumberEquivalenceTest(
    @Suppress("unused") private val label: String,
    private val expected: String,
    private val spellings: List<String>,
) {

    private val normaliser = libPhoneNumberNormaliser()

    @Test
    fun `every spelling normalises to the same E164`() {
        val results = spellings.associateWith { normaliser.normalise(it) }
        val wrong = results.filterValues { it != expected }

        assertEquals("spellings that did not give $expected: $wrong", emptyMap<String, String?>(), wrong)
    }

    companion object {
        @JvmStatic
        @Parameterized.Parameters(name = "{0}")
        fun numbers(): List<Array<Any>> = listOf(
            arrayOf(
                "mobile 0491 570 156",
                "+61491570156",
                listOf(
                    "0491 570 156", "0491570156", "0491-570-156", "0491.570.156", "(04) 9157 0156",
                    "  0491 570 156  ", "+61 491 570 156", "+61491570156", "+ 61 491 570 156",
                    "+61 (0) 491 570 156", "+610491570156", "61491570156", "0011 61 491 570 156",
                    "0014 61 491 570 156", "tel:+61-491-570-156", "tel:%2B61491570156",
                    "+61 491 570 156",
                ),
            ),
            arrayOf(
                "landline (02) 5550 0100",
                "+61255500100",
                listOf(
                    "(02) 5550 0100", "02 5550 0100", "0255500100", "02-5550-0100", "02.5550.0100",
                    "+61 2 5550 0100", "+61255500100", "+61 (0)2 5550 0100", "0011 61 2 5550 0100",
                    "(02) 5550 0100 ext. 23", "tel:+61-2-5550-0100",
                ),
            ),
            arrayOf(
                "freephone 1800 160 401",
                "+611800160401",
                listOf("1800 160 401", "1800160401", "1800-160-401", "+61 1800 160 401", "+611800160401"),
            ),
            arrayOf(
                "UK drama mobile 07700 900123",
                "+447700900123",
                listOf("+44 7700 900123", "+447700900123", "+44 (0)7700 900123", "0011 44 7700 900123"),
            ),
        )
    }
}
