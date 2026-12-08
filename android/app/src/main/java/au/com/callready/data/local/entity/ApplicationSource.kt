package au.com.callready.data.local.entity

/**
 * Where the job was found (CR-01): the server's five sources, spelled as the server stores them.
 * `backend/apps/applications/tests/test_phone_agreement.py` compares this list with the server's.
 *
 * [OTHER] was added in S4-1. Until then the phone held the first four and the server a fifth,
 * "other", which the phone could not read (C-12, "Still open"; Benjamin's ruling for S2-1).
 *
 * [storedValue] is the text written to the database. It must not change once data exists.
 */
enum class ApplicationSource(val storedValue: String) {
    SEEK("Seek"),
    LINKEDIN("LinkedIn"),
    DIRECT("direct"),
    UNI("uni"),
    OTHER("other"),
    ;

    companion object {
        /**
         * What a source this phone does not know reads as (C-12, "Still open"; decided in S4-1).
         * THE ONE PLACE THIS CHOICE IS MADE.
         *
         * A newer server could send a source this version has never heard of. The constraint is
         * that such a value must never make a contact unreadable on the call path.
         *
         * [OTHER]: the server's own catch-all. To rule otherwise (for example `null`, "not
         * recorded"), change this one value. Every read of a stored or sent source goes through
         * [fromStoredValue], and no query compares the source column, so nothing else changes.
         */
        val UNKNOWN_READS_AS: ApplicationSource? = OTHER

        private val byStoredValue: Map<String, ApplicationSource> = entries.associateBy { it.storedValue }

        /**
         * Inverse of [storedValue], and the reader of a source the server sends. Never throws.
         * Null or empty text is "not recorded" and gives null: the server sends a blank source as
         * null (C-13). Any other text it does not know gives [UNKNOWN_READS_AS].
         */
        fun fromStoredValue(value: String?): ApplicationSource? =
            if (value.isNullOrEmpty()) null else byStoredValue[value] ?: UNKNOWN_READS_AS
    }
}
