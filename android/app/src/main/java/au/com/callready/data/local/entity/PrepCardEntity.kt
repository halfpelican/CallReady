package au.com.callready.data.local.entity

import androidx.room3.Entity
import androidx.room3.ForeignKey
import androidx.room3.PrimaryKey
import java.time.Instant

/**
 * The cached prep card for one application (CR-04, CR-06), so it opens offline. One per
 * application, so [applicationId] is the primary key: the server's application id as text, or a
 * demo id. Deleting the application deletes it.
 *
 * The sync caches cards for live applications only (C-12, ruling 1), and sends `prep_card` as null
 * on every application until S6-2 fills it; S6-2 decides what the object holds. The contents here
 * are as S1-2 built them: [json] is the card exactly as received, parsed where it is shown, and
 * [model] names the model that generated it.
 */
@Entity(
    tableName = "prep_card",
    foreignKeys = [
        ForeignKey(
            entity = ApplicationEntity::class,
            parentColumns = ["id"],
            childColumns = ["applicationId"],
            onDelete = ForeignKey.CASCADE,
        ),
    ],
)
data class PrepCardEntity(
    @PrimaryKey
    val applicationId: String,
    val json: String,
    val model: String,
    val generatedAt: Instant,
)
