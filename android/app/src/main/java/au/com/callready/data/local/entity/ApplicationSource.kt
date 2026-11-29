package au.com.callready.data.local.entity

/**
 * Where the job was found (SPEC section 6, Application.source).
 *
 * [storedValue] is the text written to the database, spelled exactly as in the spec. It must not
 * change once data exists.
 */
enum class ApplicationSource(val storedValue: String) {
    SEEK("Seek"),
    LINKEDIN("LinkedIn"),
    DIRECT("direct"),
    UNI("uni"),
    ;

    companion object {
        private val byStoredValue: Map<String, ApplicationSource> = entries.associateBy { it.storedValue }

        /** Inverse of [storedValue]. An unknown value means a bug or a missing migration. */
        fun fromStoredValue(value: String): ApplicationSource =
            byStoredValue[value]
                ?: throw IllegalArgumentException("Unknown application source in database: '$value'")
    }
}
