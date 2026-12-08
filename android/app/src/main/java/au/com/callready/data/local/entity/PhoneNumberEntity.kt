package au.com.callready.data.local.entity

import androidx.room3.Entity
import androidx.room3.ForeignKey
import androidx.room3.Index
import androidx.room3.PrimaryKey

/**
 * A phone number belonging to a contact, cached from the server (CR-01; C-12). Deleting the
 * contact deletes its numbers.
 *
 * [id] is the server's `phone_number_id` as text and [contactId] its contact's id, or demo ids that
 * start with `demo:`. [e164] is the incoming-call lookup key, so it is indexed. It is deliberately
 * not unique: the same recruiter number can belong to contacts on several applications. The server
 * normalises a number to E.164 when it is saved and the phone stores it as received; only the
 * incoming number is normalised on the phone (C-12, "Phone numbers are compared as exact text").
 * This table does not check the format. [label] is free text such as "mobile" or "switchboard",
 * and the sync may send it as null.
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
    @PrimaryKey
    val id: String,
    val contactId: String,
    val e164: String,
    val label: String? = null,
)
