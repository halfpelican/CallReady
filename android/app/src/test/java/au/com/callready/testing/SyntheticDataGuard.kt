package au.com.callready.testing

import au.com.callready.data.phone.PhoneNumberNormaliser

/**
 * Finds things in text that could be real personal data: phone numbers outside the ACMA
 * allow-list, email addresses outside example.com, and URLs or domain names outside example.com and
 * example.org. Used by DemoDataFilesGuardTest over every file in demo-data/.
 *
 * Deliberately over-eager: a false alarm fails the test and costs a rewrite of the sentence, while a
 * miss could publish someone's number. Each function returns the offending strings (empty = clean).
 */
class SyntheticDataGuard(
    private val normaliser: PhoneNumberNormaliser = libPhoneNumberNormaliser(),
    private val allowedE164: Set<String> = AcmaFictionNumbers.allowedE164,
) {

    /**
     * Every run of digits and phone separators that holds [MIN_PHONE_DIGITS] or more digits must
     * normalise to an allow-listed number. Six digits catches Australian 13 numbers.
     *
     * Separators: any space character (including tab and non-breaking space), any dash (hyphen, en
     * dash and the like), dot, slash, underscore, brackets and a leading +, in any combination. A
     * comma counts only when a digit follows it directly: a number pasted with commas
     * ("02,5550,1234") has none after a space, while a list ("12, 34, 56" or "0491 570 156, 0491
     * 570 157") always does, so lists are checked item by item instead of as one long run.
     *
     * Before normalising, every separator is turned into a space, so an allowed number passes however
     * it is punctuated and a number that libphonenumber cannot parse at all still fails. Anything else
     * with six or more digits in one run (a figure such as 120 000, a date such as 29/11 written with
     * its year) has to be reworded; demo data uses relative dates and no absolute ones anyway.
     */
    fun phoneOffenders(text: String): List<String> =
        PHONE_RUN.findAll(text).map { it.value }
            .filter { run -> run.count(Char::isDigit) >= MIN_PHONE_DIGITS }
            .filter { run -> normaliser.normalise(run.replace(NOT_DIGIT_PLUS_OR_BRACKET, " ")) !in allowedE164 }
            .toList()

    /** Every `@` must belong to an address whose domain is exactly example.com. */
    fun emailOffenders(text: String): List<String> {
        val addresses = EMAIL.findAll(text).toList()
        val offenders = addresses.filter { it.groupValues[1].lowercase() != "example.com" }.map { it.value }
        val strayAts = text.count { it == '@' } - addresses.size
        return offenders + List(strayAts) { "a stray @ that is not part of an example.com address" }
    }

    /**
     * Every URL's host, and every bare domain name (one with a listed top-level domain, or any name
     * starting with www.), must be exactly example.com or example.org (domains reserved for
     * documentation, RFC 2606).
     */
    fun webOffenders(text: String): List<String> {
        val urlHosts = URL.findAll(text).map { it.groupValues[1] }
            .filter { it.lowercase().substringBefore(':') !in ALLOWED_HOSTS }
            .toList()
        // URLs are blanked out first so a URL's host is not reported twice.
        val bareDomains = BARE_DOMAIN.findAll(URL.replace(text, " ")).map { it.value }
            .filter { it.lowercase() !in ALLOWED_HOSTS }
            .toList()
        return urlHosts + bareDomains
    }

    /** Characters other than printable ASCII, newline, carriage return and tab. */
    fun nonAsciiOffenders(text: String): List<String> =
        text.filter { !(it in ' '..'~' || it == '\n' || it == '\r' || it == '\t') }
            .map { "U+%04X".format(it.code) }
            .distinct()

    private companion object {
        const val MIN_PHONE_DIGITS = 6
        val ALLOWED_HOSTS = setOf("example.com", "example.org")
        val PHONE_RUN = Regex("""[+(]*\d(?:[\d()./_\p{Zs}\t\p{Pd}]|,(?=\d))*\d\)?""")
        val NOT_DIGIT_PLUS_OR_BRACKET = Regex("""[^\d+()]""")
        val EMAIL = Regex("""[A-Za-z0-9._%+\-]+@([A-Za-z0-9\-]+(?:\.[A-Za-z0-9\-]+)+)""")
        val URL = Regex("""[A-Za-z][A-Za-z0-9+.\-]*://(?:[^/\s@]*@)?([^/\s"'<>)\]?#]+)""")
        // Common country and generic top-level domains, newer ones a careers site might use, and
        // anything at all that starts with www. A file name such as demo-set.json is not matched.
        val BARE_DOMAIN = Regex(
            """(?<![@\w.\-])(?:www\.(?:[A-Za-z0-9\-]+\.)+[A-Za-z]{2,}|(?:[A-Za-z0-9\-]+\.)+(?:com|org|net|edu|gov|au|io|co|dev|app|ai|info|biz|me|uk|nz|us|careers|jobs|work|xyz|online|site|website|tech|store|shop|cloud|page|link|club|group|agency|company|digital|email|live|network|solutions|team|today|world|global|life|studio|services|consulting|academy))(?![\w\-@])""",
            RegexOption.IGNORE_CASE,
        )
    }
}
