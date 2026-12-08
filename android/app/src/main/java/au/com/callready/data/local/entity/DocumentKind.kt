package au.com.callready.data.local.entity

/**
 * What a document linked to an application is (CR-02): the four kinds the server's routes store,
 * spelled as the sync sends them (`backend/docs/api-contract.md`, "CallReady — CR-06 sync").
 *
 * [storedValue] is the text written to the database. It must not change once data exists.
 */
enum class DocumentKind(val storedValue: String) {
    JOB_AD("job_ad"),
    RESUME("resume"),
    COVER_LETTER("cover_letter"),
    OTHER("other"),
    ;

    companion object {
        private val byStoredValue: Map<String, DocumentKind> = entries.associateBy { it.storedValue }

        /**
         * Inverse of [storedValue], and the reader of a kind the server sends. Never throws.
         *
         * A kind that is null, empty or not one of the four reads as [OTHER]. That is Benjamin's
         * ruling, not a choice made here (C-12, "Addition, S2-5", "Ruled after the reviews"): the
         * server's model does not check the kind, so a write around its routes can leave one
         * blank or unknown, and the sync sends it as stored, null when blank.
         */
        fun fromStoredValue(value: String?): DocumentKind = value?.let { byStoredValue[it] } ?: OTHER
    }
}
