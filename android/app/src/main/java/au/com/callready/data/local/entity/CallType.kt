package au.com.callready.data.local.entity

/**
 * What kind of call it turned out to be (SPEC section 4 F5).
 *
 * [storedValue] is the text written to the database, spelled exactly as in the spec. It must not
 * change once data exists.
 */
enum class CallType(val storedValue: String) {
    ADMIN("admin"),
    SCREEN("screen"),
    INTERVIEW("interview"),
    OTHER("other"),
    ;

    companion object {
        private val byStoredValue: Map<String, CallType> = entries.associateBy { it.storedValue }

        /** Inverse of [storedValue]. An unknown value means a bug or a missing migration. */
        fun fromStoredValue(value: String): CallType =
            byStoredValue[value]
                ?: throw IllegalArgumentException("Unknown call type in database: '$value'")
    }
}
