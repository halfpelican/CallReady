package au.com.callready.data.local.dao

import androidx.room3.Dao
import androidx.room3.Insert
import androidx.room3.Query
import androidx.room3.Transaction
import androidx.room3.Upsert
import au.com.callready.data.local.entity.ApplicationStatus
import au.com.callready.data.local.entity.ContactEntity
import au.com.callready.data.local.model.ContactWithApplication
import au.com.callready.data.local.model.ContactWithPhoneNumbers
import kotlinx.coroutines.flow.Flow

/**
 * Contacts, cached from the server under their application (C-12). Writers are the demo loader
 * (insert) and the sync (upsert, and delete of contacts the server no longer returns).
 */
@Dao
interface ContactDao {

    /** Inserts a contact. Fails if the id exists or the application does not. */
    @Insert
    suspend fun insert(contact: ContactEntity)

    /**
     * Inserts each contact, or updates it in place if its id is already cached, so its numbers
     * stay (unlike REPLACE). Fails if a contact's application is not cached. For the sync.
     */
    @Upsert
    suspend fun upsertAll(contacts: List<ContactEntity>)

    @Query("SELECT * FROM contact WHERE id = :id")
    suspend fun getById(id: String): ContactEntity?

    /** Contacts of one application with their phone numbers, by name then id. */
    @Transaction
    @Query("SELECT * FROM contact WHERE applicationId = :applicationId ORDER BY name COLLATE NOCASE, id")
    fun observeWithPhoneNumbersForApplication(applicationId: String): Flow<List<ContactWithPhoneNumbers>>

    /** Ids of every contact of a synced (non-demo) application, for the sync. */
    @Query("SELECT c.id FROM contact AS c INNER JOIN application AS a ON a.id = c.applicationId WHERE a.isDemo = 0")
    suspend fun syncedIds(): List<String>

    /** Deletes one contact; its phone numbers cascade. */
    @Query("DELETE FROM contact WHERE id = :id")
    suspend fun deleteById(id: String): Int

    /**
     * Incoming-call lookup: every contact with a phone number equal to [e164], each with its
     * application. One local query (uses the `phone_number.e164` index), no network. The caller
     * matcher runs it inside one read transaction with [ApplicationDao.countLive] (C-12).
     *
     * Order: live applications first, then most recent (newest `appliedOn`, undated last, newest
     * server creation time, then application id), then contact id. The id tie-breaks are stable
     * and arbitrary by design. Every match is returned, including matches on non-live
     * applications and on applications whose status this phone does not know; deciding what to
     * show is the caller's job. A contact holding the same number twice still appears once
     * (DISTINCT). Returns an empty list when nothing matches.
     *
     * [e164] must already be normalised; the query compares exact text.
     */
    @Query(
        """
        SELECT DISTINCT
            c.id AS contact_id,
            c.applicationId AS contact_applicationId,
            c.name AS contact_name,
            c.organisation AS contact_organisation,
            c.role AS contact_role,
            c.email AS contact_email,
            a.*
        FROM phone_number AS p
        INNER JOIN contact AS c ON c.id = p.contactId
        INNER JOIN application AS a ON a.id = c.applicationId
        WHERE p.e164 = :e164
        ORDER BY
            CASE WHEN a.status IN ${ApplicationStatus.LIVE_SQL_LIST} THEN 0 ELSE 1 END,
            a.appliedOn IS NULL,
            a.appliedOn DESC,
            a.createdAt DESC,
            a.id DESC,
            c.id ASC
        """,
    )
    suspend fun findByE164(e164: String): List<ContactWithApplication>
}
