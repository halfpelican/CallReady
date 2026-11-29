package au.com.callready.data.local.dao

import androidx.room3.Dao
import androidx.room3.Delete
import androidx.room3.Insert
import androidx.room3.Query
import androidx.room3.Transaction
import androidx.room3.Update
import au.com.callready.data.local.entity.ApplicationEntity
import au.com.callready.data.local.entity.ApplicationStatus
import kotlinx.coroutines.flow.Flow

/**
 * Applications. Lists are "most recent first": newest [ApplicationEntity.appliedOn] first, then
 * undated rows (Drafts), with `id DESC` (newest row first) as the deterministic tie-break.
 *
 * There is deliberately no REPLACE insert here; see [ApplicationEntity].
 */
@Dao
interface ApplicationDao {

    /** Inserts a new application and returns its generated id. Fails if the id already exists. */
    @Insert
    suspend fun insert(application: ApplicationEntity): Long

    /** Updates the row with the same id. Returns the number of rows changed (0 or 1). */
    @Update
    suspend fun update(application: ApplicationEntity): Int

    /**
     * Deletes the row with the same id. Contacts (and their phone numbers), the snapshot, prep
     * card and match score go with it; its call logs stay, with `applicationId` set to null.
     */
    @Delete
    suspend fun delete(application: ApplicationEntity): Int

    @Query("SELECT * FROM application WHERE id = :id")
    suspend fun getById(id: Long): ApplicationEntity?

    @Query("SELECT * FROM application WHERE id = :id")
    fun observeById(id: Long): Flow<ApplicationEntity?>

    @Query("SELECT * FROM application ORDER BY $MOST_RECENT_FIRST")
    fun observeAll(): Flow<List<ApplicationEntity>>

    @Query("SELECT * FROM application WHERE status = :status ORDER BY $MOST_RECENT_FIRST")
    fun observeByStatus(status: ApplicationStatus): Flow<List<ApplicationEntity>>

    /** Live applications (Applied, Contacted, Interview), most recent first. */
    @Query("SELECT * FROM application WHERE status IN ${ApplicationStatus.LIVE_SQL_LIST} ORDER BY $MOST_RECENT_FIRST")
    fun observeLive(): Flow<List<ApplicationEntity>>

    /** One-shot version of [observeLive], for code that needs the list once. */
    @Query("SELECT * FROM application WHERE status IN ${ApplicationStatus.LIVE_SQL_LIST} ORDER BY $MOST_RECENT_FIRST")
    suspend fun getLive(): List<ApplicationEntity>

    /** Number of live applications. A single local query; safe for the incoming-call path. */
    @Query("SELECT COUNT(*) FROM application WHERE status IN ${ApplicationStatus.LIVE_SQL_LIST}")
    suspend fun countLive(): Int

    /**
     * Deletes call logs linked to demo applications. Must run before [deleteDemoApplications];
     * afterwards SET NULL has detached them and they can no longer be told apart from real logs.
     */
    @Query("DELETE FROM call_log WHERE applicationId IN (SELECT id FROM application WHERE isDemo = 1)")
    suspend fun deleteCallLogsOfDemoApplications(): Int

    /** Deletes every demo application. Its contacts, numbers, snapshot, card and score cascade. */
    @Query("DELETE FROM application WHERE isDemo = 1")
    suspend fun deleteDemoApplications(): Int

    /**
     * Removes all demo data atomically, in the only safe order: linked call logs first, then the
     * demo applications. Real (non-demo) rows are untouched. Prefer this over calling the two
     * steps separately.
     */
    @Transaction
    suspend fun deleteAllDemoData() {
        deleteCallLogsOfDemoApplications()
        deleteDemoApplications()
    }
}

/**
 * Most recent first. `appliedOn IS NULL` sorts undated rows last explicitly; `NULLS LAST` is not
 * used because it needs SQLite 3.30 and Android 10 (minSdk 29) ships an older SQLite.
 */
private const val MOST_RECENT_FIRST = "appliedOn IS NULL, appliedOn DESC, id DESC"
