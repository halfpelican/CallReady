package au.com.callready.data.local.entity

import androidx.room3.Entity
import androidx.room3.ForeignKey
import androidx.room3.PrimaryKey
import java.time.Instant

/**
 * The frozen copy of what was sent (SPEC section 6, Snapshot; F2). One per application, so
 * [applicationId] is the primary key. Deleting the application deletes its snapshot.
 *
 * [resumePath] and [coverLetterPath] point at files copied into app storage. Both are nullable:
 * not every application has a cover letter, and the resume file may not be on the phone when the
 * snapshot is captured (it can be attached later).
 */
@Entity(
    tableName = "snapshot",
    foreignKeys = [
        ForeignKey(
            entity = ApplicationEntity::class,
            parentColumns = ["id"],
            childColumns = ["applicationId"],
            onDelete = ForeignKey.CASCADE,
        ),
    ],
)
data class SnapshotEntity(
    @PrimaryKey
    val applicationId: Long,
    val adText: String,
    val resumePath: String? = null,
    val coverLetterPath: String? = null,
    val capturedAt: Instant,
)
