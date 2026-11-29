package au.com.callready.data.local.entity

/**
 * Where an application is in the pipeline (SPEC section 4 F1).
 *
 * [storedValue] is the text written to the database. It is spelled as in the spec and must not
 * change once data exists: renaming a Kotlin constant must never silently rewrite what is on disk.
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

    /** True for the statuses SPEC F1 calls "live". Must agree with [LIVE_SQL_LIST]. */
    val isLive: Boolean
        get() = this == APPLIED || this == CONTACTED || this == INTERVIEW

    companion object {
        /**
         * The live statuses as an SQL value list, used as `status IN $LIVE_SQL_LIST` by every
         * DAO query that means "live". Room needs the query to be a compile-time constant, so
         * this cannot be computed from [isLive]; the two sit side by side here and
         * ApplicationStatusTest plus the DAO tests prove they agree.
         */
        const val LIVE_SQL_LIST: String = "('Applied', 'Contacted', 'Interview')"

        private val byStoredValue: Map<String, ApplicationStatus> = entries.associateBy { it.storedValue }

        /** Inverse of [storedValue]. An unknown value means a bug or a missing migration. */
        fun fromStoredValue(value: String): ApplicationStatus =
            byStoredValue[value]
                ?: throw IllegalArgumentException("Unknown application status in database: '$value'")
    }
}
