package au.com.callready.data.local.dao

import androidx.room3.Dao
import androidx.room3.Delete
import androidx.room3.Insert
import androidx.room3.Query
import androidx.room3.Update
import au.com.callready.data.local.entity.CallLogEntity
import kotlinx.coroutines.flow.Flow

/** Call logs, newest call first (`startedAt DESC`, then `id DESC`). */
@Dao
interface CallLogDao {

    /** Inserts a log and returns its generated id. A non-null applicationId must exist. */
    @Insert
    suspend fun insert(callLog: CallLogEntity): Long

    @Update
    suspend fun update(callLog: CallLogEntity): Int

    @Delete
    suspend fun delete(callLog: CallLogEntity): Int

    @Query("SELECT * FROM call_log WHERE id = :id")
    suspend fun getById(id: Long): CallLogEntity?

    /** Every call log, including ones not linked to an application. */
    @Query("SELECT * FROM call_log ORDER BY startedAt DESC, id DESC")
    fun observeAll(): Flow<List<CallLogEntity>>

    @Query("SELECT * FROM call_log WHERE applicationId = :applicationId ORDER BY startedAt DESC, id DESC")
    fun observeForApplication(applicationId: Long): Flow<List<CallLogEntity>>
}
