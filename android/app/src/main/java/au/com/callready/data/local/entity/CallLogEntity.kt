package au.com.callready.data.local.entity

import androidx.room3.Entity
import androidx.room3.Index
import androidx.room3.PrimaryKey
import java.time.Instant
import java.time.LocalDate
import java.util.UUID

/**
 * The outbox: one after-call note (CR-05) not yet accepted by the server (C-12, "The outbox"). A
 * note is deleted once the server accepts it; call history lives on the server.
 *
 * [id] is a random UUID, fixed when the note is saved (the default makes a new one) and sent with
 * every attempt, so the server can treat a repeated post as the same record (S6-4). A counter key
 * would start again from 1 after a reinstall or a wiped database and could repeat an old note's
 * number. `copy()` keeps the id.
 *
 * [applicationId] is the application's server id as plain text, or [NO_APPLICATION]. There is
 * deliberately no foreign key: a sync that removes the application from the cache must not detach
 * or delete a note the user has written and not yet sent. Nothing from demo mode is ever written
 * here.
 *
 * The form's fields are as S1-2 built them. [e164] is null for a private or withheld number.
 * [whoCalled] is nullable because the caller may not give a name; [outcome], [nextStep] and
 * [nextStepDue] may not be known when the form is filled in. [callType] is required: the list ends
 * with "other". [questionsAsked] is an empty list, never null, when none were recorded.
 *
 * Delivery state: [attemptCount] and [lastAttemptAt] record the attempts made, and [refused] is
 * true once the server has refused the note in a way a retry cannot fix. A refused note stops
 * being retried and is kept to be shown; a note is never dropped silently. S4-3 builds the
 * retries. Nothing written in a note is ever logged.
 */
@Entity(
    tableName = "call_log",
    indices = [Index("applicationId")],
)
data class CallLogEntity(
    @PrimaryKey
    val id: String = newId(),
    val applicationId: String = NO_APPLICATION,
    val e164: String? = null,
    val startedAt: Instant,
    val callType: CallType,
    val whoCalled: String? = null,
    val questionsAsked: List<String> = emptyList(),
    val outcome: String? = null,
    val nextStep: String? = null,
    val nextStepDue: LocalDate? = null,
    val attemptCount: Int = 0,
    val lastAttemptAt: Instant? = null,
    val refused: Boolean = false,
) {
    companion object {
        /** The [applicationId] of a note linked to no application. */
        const val NO_APPLICATION: String = ""

        /** A new random (version 4) UUID in its lower-case hyphenated form. */
        fun newId(): String = UUID.randomUUID().toString()
    }
}
