package au.com.callready.data.local.entity

import androidx.room3.Entity
import androidx.room3.ForeignKey
import androidx.room3.Index
import androidx.room3.PrimaryKey
import java.time.Instant
import java.time.LocalDate

/**
 * What happened on one call (SPEC section 6, CallLog; F5).
 *
 * [applicationId] is nullable (spec) and uses SET NULL on delete: the call history is the
 * question-and-outcome dataset (goal 4), so it outlives the application it was linked to.
 * [e164] is null for a private or withheld number.
 *
 * [whoCalled] is nullable because the caller may not give a name (common on withheld calls);
 * [outcome], [nextStep] and [nextStepDue] may not be known when the form is filled in.
 * [nextStepDue] is a calendar date stored like [ApplicationEntity.nextStepDue]. [callType] is required:
 * the spec's list ends with "other". [questionsAsked] is an empty list, never null, when no
 * questions were recorded.
 */
@Entity(
    tableName = "call_log",
    foreignKeys = [
        ForeignKey(
            entity = ApplicationEntity::class,
            parentColumns = ["id"],
            childColumns = ["applicationId"],
            onDelete = ForeignKey.SET_NULL,
        ),
    ],
    indices = [Index("applicationId")],
)
data class CallLogEntity(
    @PrimaryKey(autoGenerate = true)
    val id: Long = 0,
    val applicationId: Long? = null,
    val e164: String? = null,
    val startedAt: Instant,
    val callType: CallType,
    val whoCalled: String? = null,
    val questionsAsked: List<String> = emptyList(),
    val outcome: String? = null,
    val nextStep: String? = null,
    val nextStepDue: LocalDate? = null,
)
