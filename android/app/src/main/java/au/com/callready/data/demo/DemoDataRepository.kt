package au.com.callready.data.demo

/**
 * Loads and removes the synthetic demo set. Demo mode on the phone (S4-5) is the intended caller;
 * nothing calls this at app start.
 *
 * Neither operation ever touches synced (non-demo) data, the outbox or the sync state. Demo rows
 * are the applications with `isDemo = true` and everything that cascades from them.
 */
interface DemoDataRepository {

    /**
     * Replaces any demo data with the bundled set, in one write transaction: existing demo data is
     * removed first, so loading twice never duplicates, and if anything fails nothing changes.
     * Dates are resolved against the current day.
     *
     * Main-safe. Returns how many rows of each kind were inserted.
     *
     * @throws DemoDataException if the bundled set is broken. It is checked completely before
     *   anything is written.
     */
    suspend fun load(): DemoDataSummary

    /** Removes all demo data, in one statement. Main-safe. Does nothing if none is loaded. */
    suspend fun clear()
}

/** Rows inserted by [DemoDataRepository.load], by table. */
data class DemoDataSummary(
    val applications: Int,
    val contacts: Int,
    val phoneNumbers: Int,
    val prepCards: Int,
)
