package au.com.callready.data.local.entity

import androidx.room3.Entity
import androidx.room3.ForeignKey
import java.time.LocalDate

/**
 * The title and date of one meeting linked to an application (CR-02; C-12, "Addition, S2-5",
 * ruling 2). Never its transcript, summary or attendees. Deleting the application deletes its
 * links.
 *
 * One row per (application, meeting), the server's own uniqueness, so the pair is the key.
 * [meetingId] is the server's `meeting_id` as text; [meetingDate] is never null in the sync.
 * [title] and [position] are as on [LinkedDocumentEntity].
 */
@Entity(
    tableName = "linked_meeting",
    primaryKeys = ["applicationId", "meetingId"],
    foreignKeys = [
        ForeignKey(
            entity = ApplicationEntity::class,
            parentColumns = ["id"],
            childColumns = ["applicationId"],
            onDelete = ForeignKey.CASCADE,
        ),
    ],
)
data class LinkedMeetingEntity(
    val applicationId: String,
    val meetingId: String,
    val title: String,
    val meetingDate: LocalDate,
    val position: Int,
)
