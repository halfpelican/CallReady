package au.com.callready.data.phone

import androidx.annotation.WorkerThread
import com.google.i18n.phonenumbers.NumberParseException
import com.google.i18n.phonenumbers.PhoneNumberUtil
import com.google.i18n.phonenumbers.PhoneNumberUtil.PhoneNumberFormat
import com.google.i18n.phonenumbers.PhoneNumberUtil.PhoneNumberType
import com.google.i18n.phonenumbers.PhoneNumberUtil.ValidationResult
import java.io.UnsupportedEncodingException
import java.net.URLDecoder
import javax.inject.Inject

/**
 * [PhoneNumberNormaliser] backed by Google's libphonenumber, default region AU.
 *
 * Policy (approved for S1-3; each rule is pinned by PhoneNumberNormaliserTest):
 *
 * 1. Null or blank input returns null without touching libphonenumber.
 * 2. A percent-encoded `tel:` URI (what Android's `Uri.toString()` produces, e.g.
 *    `tel:%2B61491570156`) is decoded first. Broken encoding returns null.
 * 3. `parse(input, "AU")`. Numbers written in national format are read as Australian; a number
 *    written with `+` or the Australian `0011` prefix keeps its own country code. Anything the
 *    parser rejects (no digits, "Private", too long, bad country code) returns null.
 * 4. The number must be *possible* (right length for its country), not *valid*. Validity depends
 *    on number-range data that goes stale between library releases, and a real recruiter's
 *    number must never be dropped because of that. `isValidNumber` is deliberately not called.
 * 5. A number that is only possible as a local fixed-line number without its area code (an
 *    8-digit Australian number such as "5550 0100") returns null. A caller's number always
 *    arrives with its area code, so a stored local number could never match. This needs the
 *    fixed-line check because AU's general possible lengths include 8 (shared-cost and pager
 *    numbers), so the general check alone reports these as possible.
 * 6. An Australian number whose significant part still starts with 0 returns null. In Australia
 *    0 is only ever the trunk prefix, so this means the input was mis-written, typically
 *    "0061 ..." (the European way of writing +61; Australia's international prefix is 0011).
 *    libphonenumber would otherwise produce "+61061...", which could never match.
 * 7. The result is E.164. An extension ("ext. 23", "x23") is dropped: caller ID never carries
 *    one, so keeping it would stop a saved switchboard number from matching its own calls.
 *
 * [phoneNumberUtil] is a [dagger.Lazy] so that constructing this class (which Hilt may do on the
 * main thread) does not load libphonenumber; the first [normalise] call does, on the caller's
 * background thread.
 */
class LibPhoneNumberNormaliser @Inject constructor(
    private val phoneNumberUtil: dagger.Lazy<PhoneNumberUtil>,
) : PhoneNumberNormaliser {

    @WorkerThread
    override fun normalise(raw: String?): String? {
        if (raw.isNullOrBlank()) return null
        val input = decodePercentEncoding(raw) ?: return null
        return try {
            val util = phoneNumberUtil.get()
            val number = util.parse(input, DEFAULT_REGION)
            when {
                util.isPossibleNumberWithReason(number) != ValidationResult.IS_POSSIBLE -> null
                util.isPossibleNumberForTypeWithReason(number, PhoneNumberType.FIXED_LINE) ==
                    ValidationResult.IS_POSSIBLE_LOCAL_ONLY -> null
                number.countryCode == AU_COUNTRY_CODE &&
                    util.getNationalSignificantNumber(number).startsWith(AU_TRUNK_PREFIX) -> null
                else -> util.format(number, PhoneNumberFormat.E164)
            }
        } catch (e: NumberParseException) {
            null
        } catch (e: RuntimeException) {
            // Not expected from libphonenumber for any input, but the contract is "never throw":
            // an unreadable number is treated like a withheld one, never as a crash on the call path.
            null
        }
    }

    /**
     * Decodes `%XX` sequences when present. A literal `+` is protected first, because
     * [URLDecoder] would otherwise turn it into a space. Returns null for malformed encoding.
     */
    private fun decodePercentEncoding(raw: String): String? {
        if ('%' !in raw) return raw
        return try {
            URLDecoder.decode(raw.replace("+", "%2B"), "UTF-8")
        } catch (e: IllegalArgumentException) {
            null
        } catch (e: UnsupportedEncodingException) {
            null
        }
    }

    private companion object {
        const val DEFAULT_REGION = "AU"
        const val AU_COUNTRY_CODE = 61
        const val AU_TRUNK_PREFIX = '0'
    }
}
