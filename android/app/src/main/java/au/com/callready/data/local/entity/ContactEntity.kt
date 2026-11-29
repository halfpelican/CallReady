package au.com.callready.data.local.entity

import androidx.room3.Entity
import androidx.room3.ForeignKey
import androidx.room3.Index
import androidx.room3.PrimaryKey

/**
 * A person or desk connected to one application (SPEC section 6, Contact). Deleting the
 * application deletes its contacts, and with them their phone numbers.
 *
 * The same recruiter on two applications is two Contact rows. [name] is the label shown for the
 * contact, so it is required (it may be a desk such as "Talent team"). [organisation] is nullable
 * because it is often just the application's employer; [role] and [email] are often unknown.
 *
 * Never write this table with `OnConflictStrategy.REPLACE`: SQLite's REPLACE is delete-then-insert,
 * which would cascade-delete the contact's phone numbers. Use insert + update, or upsert.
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
    @PrimaryKey(autoGenerate = true)
    val id: Long = 0,
    val applicationId: Long,
    val name: String,
    val organisation: String? = null,
    val role: String? = null,
    val email: String? = null,
)
