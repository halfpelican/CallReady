package au.com.callready.data.local.dao

import androidx.room3.Dao
import androidx.room3.Insert
import androidx.room3.Query
import au.com.callready.data.local.entity.LinkedDocumentEntity
import kotlinx.coroutines.flow.Flow

/**
 * Titles of the documents linked to each application (C-12, "Addition, S2-5"). Written by the
 * sync only: inside its write transaction it deletes an application's links and inserts the ones
 * the reply carries. A link row has no children and nothing refers to it, so replacing an
 * application's links this way deletes nothing else, which is the hazard the "never REPLACE" rule
 * guards against on the parent tables.
 */
@Dao
interface LinkedDocumentDao {

    /** Fails if a pair already exists or an application is not cached. */
    @Insert
    suspend fun insertAll(links: List<LinkedDocumentEntity>)

    /** The application's links in the order the sync sent them. */
    @Query("SELECT * FROM linked_document WHERE applicationId = :applicationId ORDER BY position, documentId")
    suspend fun getForApplication(applicationId: String): List<LinkedDocumentEntity>

    @Query("SELECT * FROM linked_document WHERE applicationId = :applicationId ORDER BY position, documentId")
    fun observeForApplication(applicationId: String): Flow<List<LinkedDocumentEntity>>

    @Query("DELETE FROM linked_document WHERE applicationId = :applicationId")
    suspend fun deleteForApplication(applicationId: String): Int
}
