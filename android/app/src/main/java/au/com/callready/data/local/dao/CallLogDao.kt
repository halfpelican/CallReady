package au.com.callready.data.local.dao

import androidx.room3.Dao
import androidx.room3.Insert
import androidx.room3.Query
import androidx.room3.Update
import au.com.callready.data.local.entity.CallLogEntity
import java.time.Instant
import kotlinx.coroutines.flow.Flow

/**
 * The outbox of after-call notes (C-12, "The outbox"). Lists are newest call first
 * (`startedAt DESC`, then the random id, so two calls that started at the same instant fall in an
 * arbitrary but stable order, as C-12 accepts).
 *
 * The delivery methods change only the delivery columns, so a send in progress cannot overwrite
 * an edit the user makes to the note's fields at the same time. S4-3 builds the retries; S6-4 the
 * form and the screens.
 */
@Dao
interface CallLogDao {

    /** Saves a new note. Fails if its id already exists, so a note is never replaced. */
    @Insert
    suspend fun insert(note: CallLogEntity)

    /** Saves an edit to a note's fields. Returns the number of rows changed (0 or 1). */
    @Update
    suspend fun update(note: CallLogEntity): Int

    @Query("SELECT * FROM call_log WHERE id = :id")
    suspend fun getById(id: String): CallLogEntity?

    /** Every note in the outbox, refused ones included. */
    @Query("SELECT * FROM call_log ORDER BY startedAt DESC, id DESC")
    fun observeAll(): Flow<List<CallLogEntity>>

    @Query("SELECT * FROM call_log WHERE applicationId = :applicationId ORDER BY startedAt DESC, id DESC")
    fun observeForApplication(applicationId: String): Flow<List<CallLogEntity>>

    /** Notes still to be sent: every note the server has not refused, oldest call first. */
    @Query("SELECT * FROM call_log WHERE refused = 0 ORDER BY startedAt ASC, id ASC")
    suspend fun getDeliverable(): List<CallLogEntity>

    /** Counts one more attempt to send the note, made at [at]. */
    @Query("UPDATE call_log SET attemptCount = attemptCount + 1, lastAttemptAt = :at WHERE id = :id")
    suspend fun recordAttempt(id: String, at: Instant): Int

    /** The server refused the note in a way a retry cannot fix: stop retrying it, and keep it. */
    @Query("UPDATE call_log SET refused = 1 WHERE id = :id")
    suspend fun markRefused(id: String): Int

    /** The server accepted the note: it leaves the phone (C-12, ruling 4). */
    @Query("DELETE FROM call_log WHERE id = :id")
    suspend fun deleteById(id: String): Int
}
