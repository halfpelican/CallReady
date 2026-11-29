package au.com.callready.data.phone

import au.com.callready.testing.libPhoneNumberNormaliser
import com.google.i18n.phonenumbers.PhoneNumberUtil
import kotlin.random.Random
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** Properties of [LibPhoneNumberNormaliser] that hold for every input, not just the table. */
class PhoneNumberNormaliserPropertiesTest {

    private val normaliser = libPhoneNumberNormaliser()

    /** A normaliser whose libphonenumber must never be asked for. */
    private fun normaliserThatMustNotLoadTheLibrary() = LibPhoneNumberNormaliser(
        dagger.Lazy { throw AssertionError("libphonenumber was loaded") },
    )

    @Test
    fun `constructing the normaliser does not load libphonenumber`() {
        normaliserThatMustNotLoadTheLibrary()
    }

    @Test
    fun `null and blank input return null without loading libphonenumber`() {
        val normaliser = normaliserThatMustNotLoadTheLibrary()

        for (input in listOf(null, "", " ", "\t\n")) {
            assertNull("input <$input>", normaliser.normalise(input))
        }
    }

    @Test
    fun `a failure inside the library returns null instead of throwing`() {
        val broken = LibPhoneNumberNormaliser(dagger.Lazy { throw IllegalStateException("synthetic metadata failure") })

        assertNull(broken.normalise("0491 570 156"))
    }

    @Test
    fun `a number the library calls invalid is still normalised, because only possibility is checked`() {
        // Ofcom's drama range (07700 900000 to 07700 900999) is not allocated, and libphonenumber 9.0.44
        // reports it as invalid. If the normaliser gated on isValidNumber, this number would be dropped.
        val util = PhoneNumberUtil.getInstance()
        assertFalse(
            "precondition: libphonenumber now treats this number as valid; pick another possible-but-invalid number",
            util.isValidNumber(util.parse("+44 7700 900123", "AU")),
        )

        assertEquals("+447700900123", normaliser.normalise("+44 7700 900123"))
    }

    @Test
    fun `a very long input returns null`() {
        assertNull(normaliser.normalise("9".repeat(100_000)))
        assertNull(normaliser.normalise("0491 570 156 ".repeat(1_000)))
    }

    @Test
    fun `every E164 result normalises to itself, so stored values can be normalised again safely`() {
        val outputs = PhoneNumberNormaliserTest.cases().mapNotNull { it[2] as String? } +
            PhoneNumberEquivalenceTest.numbers().map { it[1] as String } +
            AcmaFictionNumberCanaryTest.numbers().map { it[2] as String }

        for (e164 in outputs.distinct()) {
            assertEquals("re-normalising $e164", e164, normaliser.normalise(e164))
        }
    }

    @Test
    fun `random input never throws and only ever gives an idempotent E164 string or null`() {
        val random = Random(seed = 20261129)
        val alphabet = "0123456789 0123456789 +-().,;#*/xX%tel:sipPrivateUnknown "
        repeat(5_000) {
            val input = buildString { repeat(random.nextInt(0, 40)) { append(alphabet[random.nextInt(alphabet.length)]) } }

            val result = normaliser.normalise(input)

            if (result != null) {
                assertTrue("input <$input> gave <$result>", E164_SHAPE.matches(result))
                assertEquals("input <$input> is not idempotent", result, normaliser.normalise(result))
            }
        }
    }

    private companion object {
        /** A plus, a non-zero first digit, then digits only. */
        val E164_SHAPE = Regex("""\+[1-9][0-9]{4,19}""")
    }
}
