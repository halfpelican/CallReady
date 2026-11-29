package au.com.callready.testing

/**
 * The ACMA numbers reserved for fiction that tests and demo data may use: the numbers that
 * docs/decisions/2026-11-29-stage1-library-versions.md section 6 lists as confirmed. Source:
 * https://www.acma.gov.au/phone-numbers-use-tv-shows-films-and-creative-works
 *
 * This is the single allow-list. AcmaFictionNumberCanaryTest checks every entry against
 * libphonenumber, and the demo-data guard test rejects any number in demo-data/ that is not here.
 * To use a new number in demo data, add it here (from the confirmed ACMA ranges only) so the canary
 * checks it too.
 *
 * Expected E.164 values are worked out by hand from the digits ([auE164]), not by libphonenumber, so
 * the canary compares the library against an independent answer.
 */
object AcmaFictionNumbers {

    /** One number as written, with its expected E.164 form. */
    data class Entry(val label: String, val written: String, val e164: String)

    /** Mobile numbers are reserved one by one, not as a block. Only these are confirmed. */
    val mobiles: List<String> = listOf(
        "0491 570 006", "0491 570 110", "0491 570 156", "0491 570 157", "0491 570 158", "0491 570 159",
        "0491 570 313", "0491 570 737", "0491 571 266", "0491 579 212", "0491 579 455", "0491 579 760",
    )

    /** The eight reserved geographic blocks of 10,000 numbers, as (area code, block). */
    val landlineBlocks: List<Pair<String, String>> = listOf("02", "03", "07", "08").flatMap { area ->
        listOf("5550", "7010").map { block -> area to block }
    }

    /**
     * Specific numbers from inside the reserved geographic blocks that demo-data/ uses. Each block is
     * reserved whole, but every number the demo uses is listed so the canary checks it directly.
     */
    val demoDataLandlines: List<String> = listOf(
        "(03) 7010 2481", // Example Talent Partners office
        "(02) 5550 3170", // Example Bank graduate recruitment switchboard
    )

    const val FREEPHONE: String = "1800 160 401"

    /** Every allowed number: mobiles, both edges of each block, the demo landlines and the freephone number. */
    val entries: List<Entry> = buildList {
        mobiles.forEach { add(Entry("mobile $it", it, auE164(it))) }
        landlineBlocks.forEach { (area, block) ->
            listOf("0000", "9999").forEach { edge ->
                val written = "($area) $block $edge"
                add(Entry("landline $written", written, auE164(written)))
            }
        }
        demoDataLandlines.forEach { add(Entry("demo-data landline $it", it, auE164(it))) }
        add(Entry("freephone $FREEPHONE", FREEPHONE, auE164(FREEPHONE)))
    }

    /** The E.164 form of every entry: the only numbers allowed in demo-data/. */
    val allowedE164: Set<String> = entries.map { it.e164 }.toSet()

    /**
     * E.164 for an Australian number written in national format, by hand: drop the leading trunk 0
     * if there is one (1800 numbers have none) and prefix +61.
     */
    fun auE164(written: String): String {
        val digits = written.filter(Char::isDigit)
        return "+61" + digits.removePrefix("0")
    }
}
