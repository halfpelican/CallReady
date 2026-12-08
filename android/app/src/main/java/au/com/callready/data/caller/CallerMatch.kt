package au.com.callready.data.caller

import au.com.callready.data.local.entity.ApplicationEntity
import au.com.callready.data.local.entity.ContactEntity

/**
 * What the app should do about an incoming call (SPEC section 6, as decided in
 * docs/decisions/2026-11-29-match-on-non-live-application.md). Exactly three outcomes.
 *
 * Each outcome carries everything the notification needs, so the call-screening service (S5-3)
 * can post it without another query.
 *
 * `toString()` is redacted on every outcome: it shows ids, status and counts only, never a name,
 * email, employer, role or number, so logging an outcome cannot leak personal data. The ids are
 * the server's random ids or demo ids, which carry nothing personal.
 */
sealed interface CallerMatch {

    /**
     * The number belongs to a saved contact. Returned whatever the status of the contact's
     * application (including Rejected, Withdrawn, Closed, Offer, Draft and a status this phone
     * does not know) and whether or not anything else is live. When the number is on several
     * contacts, this is the best match: live application first, then the most recent (the order
     * of `ContactDao.findByE164`).
     *
     * Headline fields: [contact] name and organisation; [application] id, role title, employer,
     * applied date and status. The status is included so the notification can avoid implying a
     * closed application is still open; it is null for a status this phone does not know
     * (`ApplicationStatus.UNKNOWN_READS_AS`). [e164] is the normalised incoming number.
     */
    data class SavedContact(
        val contact: ContactEntity,
        val application: ApplicationEntity,
        val e164: String,
    ) : CallerMatch {
        override fun toString(): String =
            "SavedContact(contactId=${contact.id}, applicationId=${application.id}, " +
                "status=${application.status?.storedValue ?: UNKNOWN_STATUS})"

        private companion object {
            /** What [toString] shows for a status this phone does not know. */
            const val UNKNOWN_STATUS = "unknown"
        }
    }

    /**
     * Not a saved contact and at least one application is live. That covers an unknown,
     * withheld or unreadable number, and a saved-contact lookup that failed.
     * [liveApplicationCount] is always at least 1. [e164] is the normalised number, or null when
     * the caller withheld it or it could not be read.
     */
    data class PossibleRecruiter(
        val liveApplicationCount: Int,
        val e164: String?,
    ) : CallerMatch {
        init {
            require(liveApplicationCount > 0) { "PossibleRecruiter needs at least one live application" }
        }

        override fun toString(): String =
            "PossibleRecruiter(liveApplicationCount=$liveApplicationCount, numberKnown=${e164 != null})"
    }

    /**
     * No notification: not a saved contact and nothing is live. Also the result when the live
     * count cannot be read (see [CallerMatcher.match]). Its generated `toString()` is just
     * "Silent", which holds no data.
     */
    data object Silent : CallerMatch
}
