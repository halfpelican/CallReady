package au.com.callready.data.local.dao

import androidx.room3.Dao
import androidx.room3.Delete
import androidx.room3.Query
import androidx.room3.Upsert
import au.com.callready.data.local.entity.PrepCardEntity
import kotlinx.coroutines.flow.Flow

/** The one cached prep card per application, keyed by application id. */
@Dao
interface PrepCardDao {

    /** Inserts the card, or replaces its contents in place if the application already has one. */
    @Upsert
    suspend fun upsert(prepCard: PrepCardEntity)

    @Delete
    suspend fun delete(prepCard: PrepCardEntity): Int

    @Query("SELECT * FROM prep_card WHERE applicationId = :applicationId")
    suspend fun getForApplication(applicationId: Long): PrepCardEntity?

    @Query("SELECT * FROM prep_card WHERE applicationId = :applicationId")
    fun observeForApplication(applicationId: Long): Flow<PrepCardEntity?>
}
