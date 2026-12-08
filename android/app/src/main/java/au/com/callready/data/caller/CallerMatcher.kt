package au.com.callready.data.caller

/**
 * Decides what an incoming call means for the user (SPEC section 6). Used by the call-screening
 * service (S5-3) after it has already allowed the call.
 *
 * An interface so that the service's tests can substitute a fake.
 */
interface CallerMatcher {

    /**
     * Matches [rawNumber] (as the platform hands it over; null for a withheld caller) against
     * saved contacts and live applications. Local Room queries only, in one read transaction,
     * never the network.
     *
     * Main-safe: the work runs on a background dispatcher. Never throws for any input.
     *
     * Failures degrade one step at a time: if the saved-contact lookup fails, the call is treated
     * as coming from an unsaved number and the live count still decides between
     * [CallerMatch.PossibleRecruiter] and [CallerMatch.Silent]. Only if the live count itself
     * cannot be read is the result [CallerMatch.Silent]. Failures are logged by exception class
     * name only, never with the number. Cancellation is passed through as usual.
     */
    suspend fun match(rawNumber: String?): CallerMatch
}
