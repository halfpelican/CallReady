package au.com.callready.data.local.dao

import androidx.room3.Dao
import androidx.room3.Delete
import androidx.room3.Insert
import androidx.room3.Query
import androidx.room3.Update
import au.com.callready.data.local.entity.PhoneNumberEntity

/**
 * Phone numbers of contacts. To read numbers for display use
 * [ContactDao.observeWithPhoneNumbersForApplication]; to match an incoming call use
 * [ContactDao.findByE164].
 */
@Dao
interface PhoneNumberDao {

    /** Inserts a number and returns its generated id. Fails if the contact does not exist. */
    @Insert
    suspend fun insert(phoneNumber: PhoneNumberEntity): Long

    @Insert
    suspend fun insertAll(phoneNumbers: List<PhoneNumberEntity>): List<Long>

    @Update
    suspend fun update(phoneNumber: PhoneNumberEntity): Int

    @Delete
    suspend fun delete(phoneNumber: PhoneNumberEntity): Int

    @Query("SELECT * FROM phone_number WHERE id = :id")
    suspend fun getById(id: Long): PhoneNumberEntity?

    @Query("SELECT * FROM phone_number WHERE contactId = :contactId ORDER BY id")
    suspend fun getForContact(contactId: Long): List<PhoneNumberEntity>
}
