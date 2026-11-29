package au.com.callready.data.local.entity

import androidx.room3.Entity
import androidx.room3.ForeignKey
import androidx.room3.Index
import androidx.room3.PrimaryKey

/**
 * A phone number belonging to a contact (SPEC section 6, PhoneNumber). Deleting the contact
 * deletes its numbers.
 *
 * [e164] is the incoming-call lookup key, so it is indexed. It is deliberately not unique: the same
 * recruiter number can belong to contacts on several applications. Callers must store it already
 * normalised to E.164 (the normaliser arrives in S1-3); this table does not check the format.
 * [label] is free text such as "mobile" or "switchboard".
 */
@Entity(
    tableName = "phone_number",
    foreignKeys = [
        ForeignKey(
            entity = ContactEntity::class,
            parentColumns = ["id"],
            childColumns = ["contactId"],
            onDelete = ForeignKey.CASCADE,
        ),
    ],
    indices = [Index("contactId"), Index("e164")],
)
data class PhoneNumberEntity(
    @PrimaryKey(autoGenerate = true)
    val id: Long = 0,
    val contactId: Long,
    val e164: String,
    val label: String? = null,
)
