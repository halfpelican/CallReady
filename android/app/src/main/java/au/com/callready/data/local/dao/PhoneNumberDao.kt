package au.com.callready.data.local.dao

import androidx.room3.Dao
import androidx.room3.Insert
import androidx.room3.Query
import androidx.room3.Upsert
import au.com.callready.data.local.entity.PhoneNumberEntity

/**
 * Phone numbers of contacts, cached from the server (C-12). To read numbers for display use
 * [ContactDao.observeWithPhoneNumbersForApplication]; to match an incoming call use
 * [ContactDao.findByE164]. Writers are the demo loader (insert) and the sync (upsert, and delete of
 * numbers the server no longer returns).
 */
@Dao
interface PhoneNumberDao {

    /** Inserts the numbers. Fails if an id exists or a contact does not. */
    @Insert
    suspend fun insertAll(phoneNumbers: List<PhoneNumberEntity>)

    /** Inserts each number, or updates it in place if its id is already cached. For the sync. */
    @Upsert
    suspend fun upsertAll(phoneNumbers: List<PhoneNumberEntity>)

    @Query("SELECT * FROM phone_number WHERE id = :id")
    suspend fun getById(id: String): PhoneNumberEntity?

    /**
     * The contact's numbers by id: stable, but with server ids not the order they were added
     * (C-12, "The cache"). Nothing in the app depends on this order.
     */
    @Query("SELECT * FROM phone_number WHERE contactId = :contactId ORDER BY id")
    suspend fun getForContact(contactId: String): List<PhoneNumberEntity>

    /** Ids of every number of a synced (non-demo) application's contacts, for the sync. */
    @Query(
        """
        SELECT p.id FROM phone_number AS p
        INNER JOIN contact AS c ON c.id = p.contactId
        INNER JOIN application AS a ON a.id = c.applicationId
        WHERE a.isDemo = 0
        """,
    )
    suspend fun syncedIds(): List<String>

    @Query("DELETE FROM phone_number WHERE id = :id")
    suspend fun deleteById(id: String): Int
}
