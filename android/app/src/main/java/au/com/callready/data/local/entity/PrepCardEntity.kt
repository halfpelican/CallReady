package au.com.callready.data.local.entity

import androidx.room3.Entity
import androidx.room3.ForeignKey
import androidx.room3.PrimaryKey
import java.time.Instant

/**
 * The cached prep card for one application (SPEC section 6, PrepCard; F4), so it opens offline.
 * One per application, so [applicationId] is the primary key. Deleting the application deletes it.
 *
 * [json] is the backend's card exactly as received (section 7 shape); it is parsed where it is
 * shown, not here. [model] is the name of the model that generated it.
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
    val applicationId: Long,
    val json: String,
    val model: String,
    val generatedAt: Instant,
)
