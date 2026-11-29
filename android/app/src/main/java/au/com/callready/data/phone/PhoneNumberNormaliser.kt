package au.com.callready.data.phone

import androidx.annotation.WorkerThread

/**
 * Turns a phone number as typed, pasted or handed over by the platform into its E.164 form
 * (for example `+61491570156`), or null when there is no usable number.
 *
 * The same normaliser must be used when a number is saved and when a call comes in, so the two
 * can never disagree: the incoming-call lookup ([au.com.callready.data.local.dao.ContactDao.findByE164])
 * compares exact text.
 *
 * Null is a normal answer, not an error: it covers withheld callers (null, blank, "Private",
 * "-2" and similar), junk, and numbers that could never match an incoming call. Implementations
 * never throw.
 */
interface PhoneNumberNormaliser {

    /**
     * Returns [raw] as E.164, or null. Does CPU work and, on first use, reads metadata from
     * resources, so call it off the main thread.
     */
    @WorkerThread
    fun normalise(raw: String?): String?
}
