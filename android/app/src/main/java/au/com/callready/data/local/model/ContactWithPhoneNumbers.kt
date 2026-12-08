package au.com.callready.data.local.model

import androidx.room3.Embedded
import androidx.room3.Relation
import au.com.callready.data.local.entity.ContactEntity
import au.com.callready.data.local.entity.PhoneNumberEntity

/**
 * A contact with all of its phone numbers, for the application detail screen (S4-4). Room fills
 * [phoneNumbers] with a second query inside the same transaction, so this is not used on the
 * incoming-call path, which runs [au.com.callready.data.local.dao.ContactDao.findByE164] as one
 * query.
 */
data class ContactWithPhoneNumbers(
    @Embedded
    val contact: ContactEntity,
    @Relation(parentColumns = ["id"], entityColumns = ["contactId"])
    val phoneNumbers: List<PhoneNumberEntity>,
)
