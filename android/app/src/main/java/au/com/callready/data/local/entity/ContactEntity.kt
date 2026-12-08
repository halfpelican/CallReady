package au.com.callready.data.local.entity

import androidx.room3.Entity
import androidx.room3.ForeignKey
import androidx.room3.Index
import androidx.room3.PrimaryKey

/**
 * A person or desk connected to one application, cached from the server (CR-01; C-12). Deleting
 * the application deletes its contacts, and with them their phone numbers.
 *
 * [id] is the server's `contact_id` as text and [applicationId] its application's id, or demo ids
 * that start with `demo:`. The same recruiter on two applications is two Contact rows. [name] is
 * the label shown for the contact (the server stores "Hiring Panel" when given none). The sync
 * may send [organisation], [role] and [email] as null.
 *
 * Never write this table with `OnConflictStrategy.REPLACE`: SQLite's REPLACE is delete-then-insert,
 * which would cascade-delete the contact's phone numbers. Use insert, or upsert for the sync.
 */
@Entity(
    tableName = "contact",
    foreignKeys = [
        ForeignKey(
            entity = ApplicationEntity::class,
            parentColumns = ["id"],
            childColumns = ["applicationId"],
            onDelete = ForeignKey.CASCADE,
        ),
    ],
    indices = [Index("applicationId")],
)
data class ContactEntity(
    @PrimaryKey
    val id: String,
    val applicationId: String,
    val name: String,
    val organisation: String? = null,
    val role: String? = null,
    val email: String? = null,
)
