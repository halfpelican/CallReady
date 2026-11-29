package au.com.callready.data.local.dao

import androidx.room3.Dao
import androidx.room3.Delete
import androidx.room3.Query
import androidx.room3.Upsert
import au.com.callready.data.local.entity.SnapshotEntity
import kotlinx.coroutines.flow.Flow

/** The one snapshot per application, keyed by application id. */
@Dao
interface SnapshotDao {

    /** Inserts the snapshot, or updates it in place if the application already has one. */
    @Upsert
    suspend fun upsert(snapshot: SnapshotEntity)

    @Delete
    suspend fun delete(snapshot: SnapshotEntity): Int

    @Query("SELECT * FROM snapshot WHERE applicationId = :applicationId")
    suspend fun getForApplication(applicationId: Long): SnapshotEntity?

    @Query("SELECT * FROM snapshot WHERE applicationId = :applicationId")
    fun observeForApplication(applicationId: Long): Flow<SnapshotEntity?>
}
