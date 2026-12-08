package au.com.callready.data.local.dao

import androidx.room3.Dao
import androidx.room3.Query
import androidx.room3.Upsert
import au.com.callready.data.local.entity.SyncStateEntity
import kotlinx.coroutines.flow.Flow

/** The one sync-state row (C-12, "Sync state"). See [SyncStateEntity]. */
@Dao
interface SyncStateDao {

    /** Records a successful sync. The sync calls it inside the write transaction that replaces the cache. */
    @Upsert
    suspend fun upsert(state: SyncStateEntity)

    /** Null when the phone has never synced, or has signed out since. */
    @Query("SELECT * FROM sync_state WHERE id = ${SyncStateEntity.ONLY_ROW}")
    suspend fun get(): SyncStateEntity?

    @Query("SELECT * FROM sync_state WHERE id = ${SyncStateEntity.ONLY_ROW}")
    fun observe(): Flow<SyncStateEntity?>

    /** Back to "never synced". For sign-out. */
    @Query("DELETE FROM sync_state")
    suspend fun clear(): Int
}
