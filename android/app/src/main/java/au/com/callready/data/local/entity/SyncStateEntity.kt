package au.com.callready.data.local.entity

import androidx.room3.Entity
import androidx.room3.PrimaryKey
import java.time.Instant

/**
 * When the last sync succeeded (C-12, "Sync state"). The table holds at most one row, the one
 * whose [id] is [ONLY_ROW].
 *
 * No row means the phone has never synced, or has signed out since. A row with no synced
 * applications means it synced and the account has none. The screens can also say how old the
 * cache is from [lastSucceededAt].
 *
 * The sync writes this row in the same write transaction that replaces the cache, and sign-out
 * deletes it with the synced rows. The device token is never here: it lives in encrypted storage
 * (C-02).
 */
@Entity(tableName = "sync_state")
data class SyncStateEntity(
    val lastSucceededAt: Instant,
    @PrimaryKey
    val id: Int = ONLY_ROW,
) {
    companion object {
        /** The key of the table's one row. */
        const val ONLY_ROW: Int = 1
    }
}
