package au.com.callready.data.local.dao

import androidx.room3.Dao
import androidx.room3.Insert
import androidx.room3.Query
import androidx.room3.Upsert
import au.com.callready.data.local.entity.ApplicationEntity
import au.com.callready.data.local.entity.ApplicationStatus
import kotlinx.coroutines.flow.Flow

/**
 * Applications, the root of the cache (C-12). Lists are "most recent first": newest
 * [ApplicationEntity.appliedOn] first, then undated rows (Drafts), then the server's creation time,
 * newest first, with the id as the last, stable tie-break. A server id is random, so it says
 * nothing about age (C-12, "'Most recent' no longer comes from the id").
 *
 * Writers: the demo loader inserts and deletes demo rows; the sync (S4-3) upserts and deletes
 * synced rows, all in one write transaction with the sync-state row; sign-out deletes the synced
 * rows. There is deliberately no update and no REPLACE here; see [ApplicationEntity].
 */
@Dao
interface ApplicationDao {

    /** Inserts a new application. Fails if the id already exists, so it never replaces a row. */
    @Insert
    suspend fun insert(application: ApplicationEntity)

    /**
     * Inserts each application, or updates it in place if its id is already cached. An update
     * never deletes the row, so its children stay (unlike REPLACE). For the sync.
     */
    @Upsert
    suspend fun upsertAll(applications: List<ApplicationEntity>)

    @Query("SELECT * FROM application WHERE id = :id")
    suspend fun getById(id: String): ApplicationEntity?

    @Query("SELECT * FROM application WHERE id = :id")
    fun observeById(id: String): Flow<ApplicationEntity?>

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

    /**
     * Number of live applications. A single local query; safe for the incoming-call path. A status
     * this phone does not know is not counted ([ApplicationStatus.UNKNOWN_READS_AS]).
     */
    @Query("SELECT COUNT(*) FROM application WHERE status IN ${ApplicationStatus.LIVE_SQL_LIST}")
    suspend fun countLive(): Int

    /** Ids of every synced (non-demo) application, for the sync to find rows the server dropped. */
    @Query("SELECT id FROM application WHERE isDemo = 0")
    suspend fun syncedIds(): List<String>

    /**
     * Deletes one application. Its contacts, their numbers, its prep card and its linked titles
     * cascade. Outbox notes naming it are not touched: the outbox has no foreign key.
     */
    @Query("DELETE FROM application WHERE id = :id")
    suspend fun deleteById(id: String): Int

    /** Deletes every synced application and everything that cascades from it. For sign-out. */
    @Query("DELETE FROM application WHERE isDemo = 0")
    suspend fun deleteAllSynced(): Int

    /**
     * Deletes every demo application and everything that cascades from it. Synced rows and the
     * outbox are untouched; no demo row ever enters the outbox (C-12, "The outbox").
     */
    @Query("DELETE FROM application WHERE isDemo = 1")
    suspend fun deleteDemoApplications(): Int
}

/**
 * Most recent first. `appliedOn IS NULL` sorts undated rows last explicitly; `NULLS LAST` is not
 * used because it needs SQLite 3.30 and Android 10 (minSdk 29) ships an older SQLite. ContactDao's
 * caller lookup uses the same order after its live-first rule; change both together.
 */
private const val MOST_RECENT_FIRST = "appliedOn IS NULL, appliedOn DESC, createdAt DESC, id DESC"
