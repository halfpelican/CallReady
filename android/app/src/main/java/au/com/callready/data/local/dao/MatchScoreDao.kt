package au.com.callready.data.local.dao

import androidx.room3.Dao
import androidx.room3.Delete
import androidx.room3.Query
import androidx.room3.Upsert
import au.com.callready.data.local.entity.MatchScoreEntity
import kotlinx.coroutines.flow.Flow

/** The one match score per application, keyed by application id. */
@Dao
interface MatchScoreDao {

    /** Inserts the score, or replaces its contents in place if the application already has one. */
    @Upsert
    suspend fun upsert(matchScore: MatchScoreEntity)

    @Delete
    suspend fun delete(matchScore: MatchScoreEntity): Int

    @Query("SELECT * FROM match_score WHERE applicationId = :applicationId")
    suspend fun getForApplication(applicationId: Long): MatchScoreEntity?

    @Query("SELECT * FROM match_score WHERE applicationId = :applicationId")
    fun observeForApplication(applicationId: Long): Flow<MatchScoreEntity?>
}
