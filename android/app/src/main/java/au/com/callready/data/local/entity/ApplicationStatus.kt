package au.com.callready.data.local.entity

/**
 * Where an application is in the pipeline (CR-01): the server's eight statuses, spelled as the
 * server stores them. `backend/apps/applications/tests/test_phone_agreement.py` holds this list,
 * in this order, equal to the server's.
 *
 * [storedValue] is the text written to the database. It must not change once data exists:
 * renaming a Kotlin constant must never silently rewrite what is on disk.
 */
enum class ApplicationStatus(val storedValue: String) {
    DRAFT("Draft"),
    APPLIED("Applied"),
    CONTACTED("Contacted"),
    INTERVIEW("Interview"),
    OFFER("Offer"),
    REJECTED("Rejected"),
    WITHDRAWN("Withdrawn"),
    CLOSED("Closed"),
    ;

    /** True for the statuses CR-01 calls "live". Must agree with [LIVE_SQL_LIST]. */
    val isLive: Boolean
        get() = this == APPLIED || this == CONTACTED || this == INTERVIEW

    companion object {
        /**
         * The live statuses as an SQL value list, used as `status IN $LIVE_SQL_LIST` by every
         * DAO query that means "live". Room needs the query to be a compile-time constant, so
         * this cannot be computed from [isLive]; the two sit side by side here and
         * ApplicationStatusTest plus the DAO tests prove they agree. A NULL status is never in
         * the list, so SQL counts it as not live, as [UNKNOWN_READS_AS] requires.
         */
        const val LIVE_SQL_LIST: String = "('Applied', 'Contacted', 'Interview')"

        /**
         * What a status this phone does not know reads as (C-12, "Still open"; decided in S4-1).
         * THE ONE PLACE THIS CHOICE IS MADE.
         *
         * A newer server could send a status this version has never heard of, and a write
         * around the server's routes could leave one blank, which the sync sends as null. The
         * constraint is that such a value must never make a contact unreadable on the call path.
         *
         * `null`: the application is cached with no status the phone can name, and it is not
         * live. SQL agrees without a change: NULL is not `IN` [LIVE_SQL_LIST]. A saved contact on
         * such an application still gets the saved-contact alert, as one on any non-live
         * application does (docs/decisions/2026-11-29-match-on-non-live-application.md).
         *
         * To rule otherwise, change this one value. Only Kotlin writes the status column, and
         * every write of a server value goes through [fromStoredValue], so the database holds
         * only what this returns and SQL and Kotlin keep agreeing. The one exception is a value
         * written around the mapping by raw SQL, which only tests do: it is read through this
         * constant, but SQL counts it as not live whatever this says.
         */
        val UNKNOWN_READS_AS: ApplicationStatus? = null

        private val byStoredValue: Map<String, ApplicationStatus> = entries.associateBy { it.storedValue }

        /**
         * Inverse of [storedValue], and the reader of a status the server sends. Never throws:
         * null, empty or unknown text gives [UNKNOWN_READS_AS].
         */
        fun fromStoredValue(value: String?): ApplicationStatus? =
            value?.let { byStoredValue[it] } ?: UNKNOWN_READS_AS
    }
}
