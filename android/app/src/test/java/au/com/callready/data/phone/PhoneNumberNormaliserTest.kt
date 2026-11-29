package au.com.callready.data.phone

import au.com.callready.testing.libPhoneNumberNormaliser
import org.junit.Assert.assertEquals
import org.junit.Test
import org.junit.runner.RunWith
import org.junit.runners.Parameterized

/**
 * One named result per input form. Plain JUnit over the real libphonenumber (no Robolectric).
 *
 * Every Australian number here is an ACMA number reserved for fiction: the mobiles 0491 570 006,
 * 0491 570 110 and 0491 570 156, the (02) 5550 block and 1800 160 401. The only foreign number is
 * +44 7700 900123, from Ofcom's range reserved for drama (07700 900000 to 07700 900999,
 * https://www.ofcom.org.uk/phones-and-broadband/phone-numbers/numbers-for-drama).
 * Inputs that could never be a phone number (junk, too short, too long) are not real numbers.
 */
@RunWith(Parameterized::class)
class PhoneNumberNormaliserTest(
    @Suppress("unused") private val label: String,
    private val input: String?,
    private val expected: String?,
) {

    private val normaliser = libPhoneNumberNormaliser()

    @Test
    fun normalises() {
        assertEquals("input <$input>", expected, normaliser.normalise(input))
    }

    companion object {
        private const val MOBILE = "+61491570156"
        private const val LANDLINE = "+61255500100"
        private const val FREEPHONE = "+611800160401"
        private const val UK_DRAMA_MOBILE = "+447700900123"

        private fun case(label: String, input: String?, expected: String?): Array<Any?> =
            arrayOf(label, input, expected)

        @JvmStatic
        @Parameterized.Parameters(name = "{0}")
        fun cases(): List<Array<Any?>> = listOf(
            // The formats CLAUDE.md lists: mobile, landline, +61, 0-prefixed, spaces.
            case("mobile, 0-prefixed with spaces", "0491 570 156", MOBILE),
            case("mobile, 0-prefixed without spaces", "0491570156", MOBILE),
            case("mobile, +61 with spaces", "+61 491 570 156", MOBILE),
            case("mobile, already E164", "+61491570156", MOBILE),
            case("landline, area code in brackets", "(02) 5550 0100", LANDLINE),
            case("landline, 0-prefixed with spaces", "02 5550 0100", LANDLINE),
            case("landline, +61 with spaces", "+61 2 5550 0100", LANDLINE),
            case("landline, already E164", "+61255500100", LANDLINE),

            // Separators and whitespace.
            case("hyphens", "0491-570-156", MOBILE),
            case("dots", "0491.570.156", MOBILE),
            case("brackets around the mobile prefix", "(04) 9157 0156", MOBILE),
            case("leading and trailing spaces", "  0491 570 156  ", MOBILE),
            case("tab and newline around the number", "\t0491 570 156\n", MOBILE),
            case("non-breaking spaces, as pasted from a web page", "+61 491 570 156", MOBILE),

            // International prefixes and foreign numbers.
            case("0011 international prefix, Australian number", "0011 61 491 570 156", MOBILE),
            case("0011 international prefix, UK number keeps +44", "0011 44 7700 900123", UK_DRAMA_MOBILE),
            case("UK number written with +", "+44 7700 900123", UK_DRAMA_MOBILE),
            case("1800 freephone", "1800 160 401", FREEPHONE),
            // libphonenumber's E.164 for 1800 numbers; consistent for matching though not diallable from overseas.
            case("1800 freephone written with +61", "+61 1800 160 401", FREEPHONE),

            // Pinned: behaviour that is not obvious, with the decision taken.
            // Carriers sometimes send the country code without the plus; libphonenumber strips the leading 61.
            case("pinned, country code without plus", "61491570156", MOBILE),
            // The common written form "+61 (0)..." drops the bracketed trunk 0.
            case("pinned, +61 with bracketed trunk 0", "+61 (0) 491 570 156", MOBILE),
            // A national number missing its trunk 0 is still a complete Australian number.
            case("pinned, national number without the trunk 0", "491570156", MOBILE),
            // Extensions are dropped: caller ID never carries one, so the switchboard number must still match.
            case("pinned, extension written as ext.", "(02) 5550 0100 ext. 23", LANDLINE),
            case("pinned, extension written as x", "02 5550 0100 x23", LANDLINE),
            // RFC 3966 tel: URIs, as the platform hands over a caller's number.
            case("pinned, tel URI with hyphens", "tel:+61-491-570-156", MOBILE),
            // Android's Uri.toString() percent-encodes the plus; the normaliser decodes it.
            case("pinned, tel URI with percent-encoded plus", "tel:%2B61491570156", MOBILE),
            case("pinned, tel URI with percent-encoded plus and spaces", "tel:%2B61%20491%20570%20156", MOBILE),
            // A literal plus next to percent-encoding must survive decoding (URLDecoder alone turns + into a space).
            case("pinned, tel URI with literal plus and encoded spaces", "tel:+44%207700%20900123", UK_DRAMA_MOBILE),
            // Default region AU: a number in UK national format is read as Australian. Only + or 0011 marks a foreign number.
            case("pinned, UK national format is read as Australian", "07700 900123", "+617700900123"),

            // Withheld callers: what Android and carriers hand over.
            case("withheld, null", null, null),
            case("withheld, empty", "", null),
            case("withheld, spaces only", "   ", null),
            case("withheld, tab and newline only", "\t\n", null),
            case("withheld, Private", "Private", null),
            case("withheld, PRIVATE", "PRIVATE", null),
            case("withheld, Unknown", "Unknown", null),
            case("withheld, anonymous", "anonymous", null),
            case("withheld, Restricted", "Restricted", null),
            case("withheld, Withheld", "Withheld", null),
            case("withheld, Unavailable", "Unavailable", null),
            case("withheld, Payphone", "Payphone", null),
            case("withheld, Android marker -1 (unknown)", "-1", null),
            case("withheld, Android marker -2 (private)", "-2", null),
            case("withheld, Android marker -3 (payphone)", "-3", null),
            case("withheld, tel URI with no number", "tel:", null),

            // Junk.
            case("junk, plus sign only", "+", null),
            case("junk, punctuation only", "()", null),
            case("junk, exclamation marks", "!!!", null),
            case("junk, letters only", "abc", null),
            case("junk, emergency-length 000", "000", null),
            case("junk, three digits", "123", null),
            case("junk, plus then trunk 0 (no country code)", "+0491570156", null),
            case("junk, malformed percent encoding", "tel:%2G61491570156", null),
            case("junk, truncated percent encoding", "tel:0491570156%", null),

            // Pinned: possible-looking inputs that must not produce a misleading E.164.
            // Local number without its area code: callers always arrive with one, so it could never match.
            case("pinned, local number without area code", "5550 0100", null),
            case("pinned, local number without area code but with +61", "+61 5550 0100", null),
            // A mobile with a digit missing has 8 significant digits: local-only length, so rejected too.
            case("pinned, mobile with a digit missing", "0491 57 015", null),
            // 00 is not an Australian international prefix (0011 is); libphonenumber would give +61061...
            case("pinned, European-style 0061 prefix", "0061 491 570 156", null),
            case("pinned, European-style 0044 prefix", "0044 7700 900123", null),
            case("pinned, +61 followed by 00", "+61 00 491 570 156", null),
            // Two numbers in one field: rejected (too long) rather than picking one.
            case("pinned, two numbers in one field", "0491 570 006 / 0491 570 110", null),
            // Very long digit strings are too long for any country.
            case("pinned, 20 digits", "04915700060491570110", null),
            // SIP URIs are not parsed; S4-3 decides whether SIP handles need support.
            case("pinned, SIP URI", "sip:+61491570156@example.com", null),
        )
    }
}
