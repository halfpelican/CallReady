package au.com.callready.data.local.dao

import androidx.room3.Dao
import androidx.room3.Insert
import androidx.room3.Query
import au.com.callready.data.local.entity.LinkedMeetingEntity
import kotlinx.coroutines.flow.Flow

/** Titles and dates of the meetings linked to each application. Written as [LinkedDocumentDao] is. */
@Dao
interface LinkedMeetingDao {

    /** Fails if a pair already exists or an application is not cached. */
    @Insert
    suspend fun insertAll(links: List<LinkedMeetingEntity>)

    /** The application's links in the order the sync sent them. */
    @Query("SELECT * FROM linked_meeting WHERE applicationId = :applicationId ORDER BY position, meetingId")
    suspend fun getForApplication(applicationId: String): List<LinkedMeetingEntity>

    @Query("SELECT * FROM linked_meeting WHERE applicationId = :applicationId ORDER BY position, meetingId")
    fun observeForApplication(applicationId: String): Flow<List<LinkedMeetingEntity>>

    @Query("DELETE FROM linked_meeting WHERE applicationId = :applicationId")
    suspend fun deleteForApplication(applicationId: String): Int
}
