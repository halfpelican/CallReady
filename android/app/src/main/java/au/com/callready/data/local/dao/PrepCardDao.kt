package au.com.callready.data.local.dao

import androidx.room3.Dao
import androidx.room3.Query
import androidx.room3.Upsert
import au.com.callready.data.local.entity.PrepCardEntity
import kotlinx.coroutines.flow.Flow

/**
 * The one cached prep card per application, keyed by application id. Written by the demo loader
 * and the sync: the sync upserts the card of an application that has one and deletes the card of
 * one that no longer does (C-12: cards are cached for live applications only).
 */
@Dao
interface PrepCardDao {

    /** Inserts the card, or replaces its contents in place if the application already has one. */
    @Upsert
    suspend fun upsert(prepCard: PrepCardEntity)

    @Query("SELECT * FROM prep_card WHERE applicationId = :applicationId")
    suspend fun getForApplication(applicationId: String): PrepCardEntity?

    @Query("SELECT * FROM prep_card WHERE applicationId = :applicationId")
    fun observeForApplication(applicationId: String): Flow<PrepCardEntity?>

    @Query("DELETE FROM prep_card WHERE applicationId = :applicationId")
    suspend fun deleteForApplication(applicationId: String): Int
}
