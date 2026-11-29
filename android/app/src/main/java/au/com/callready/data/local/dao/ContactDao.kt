package au.com.callready.data.local.dao

import androidx.room3.Dao
import androidx.room3.Delete
import androidx.room3.Insert
import androidx.room3.Query
import androidx.room3.Transaction
import androidx.room3.Update
import au.com.callready.data.local.entity.ApplicationStatus
import au.com.callready.data.local.entity.ContactEntity
import au.com.callready.data.local.model.ContactWithApplication
import au.com.callready.data.local.model.ContactWithPhoneNumbers
import kotlinx.coroutines.flow.Flow

@Dao
interface ContactDao {

    /** Inserts a contact and returns its generated id. Fails if the application does not exist. */
    @Insert
    suspend fun insert(contact: ContactEntity): Long

    @Update
    suspend fun update(contact: ContactEntity): Int

    /** Deletes the contact; its phone numbers go with it. */
    @Delete
    suspend fun delete(contact: ContactEntity): Int

    @Query("SELECT * FROM contact WHERE id = :id")
    suspend fun getById(id: Long): ContactEntity?

    /** Contacts of one application with their phone numbers, by name then id. */
    @Transaction
    @Query("SELECT * FROM contact WHERE applicationId = :applicationId ORDER BY name COLLATE NOCASE, id")
    fun observeWithPhoneNumbersForApplication(applicationId: Long): Flow<List<ContactWithPhoneNumbers>>

    /**
     * Incoming-call lookup: every contact with a phone number equal to [e164], each with its
     * application. One local query (uses the `phone_number.e164` index), no network.
     *
     * Order: live applications first, then most recent (newest `appliedOn`, undated last, newest
     * application id), then contact id. Every match is returned, including matches on non-live
     * applications; deciding what to show is the caller's job. A contact holding the same number
     * twice still appears once (DISTINCT). Returns an empty list when nothing matches.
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
            a.id DESC,
            c.id ASC
        """,
    )
    suspend fun findByE164(e164: String): List<ContactWithApplication>
}
