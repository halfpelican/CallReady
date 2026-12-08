package au.com.callready.data.local.entity

import androidx.room3.Entity
import androidx.room3.PrimaryKey
import java.time.Instant
import java.time.LocalDate

/**
 * One job application, cached from the server (CR-01, CR-06; C-12). Only the sync, sign-out and
 * the demo loader write this table; no screen does.
 *
 * Every field the sync sends for an application is held here under the phone's own name
 * (`backend/docs/api-contract.md`, "CallReady — CR-06 sync"); its contacts, linked titles and prep
 * card are the child tables. [id] is the server's `application_id` as text, or a demo id that
 * starts with `demo:` (a server id never holds a colon, C-12).
 *
 * Nullable fields are the ones the sync may send as null: [roleType], [source], [sourceUrl],
 * [appliedOn], [closesOn], [nextStep], [nextStepDue], [resumeVersionLabel] and [notes]. [status] is
 * null for a status this phone does not know, or one the server sends as null; see
 * [ApplicationStatus.UNKNOWN_READS_AS]. [roleTitle] and [employer] stay non-null: the server's
 * routes require them, and the sync sends one as null only after a write around those routes
 * left it blank, so the cache can hold that as an empty string without losing anything.
 *
 * [createdAt] is the server's creation time. It replaces the id as "most recent" wherever two
 * applications tie on their applied date, because a server id is random (C-12, "The cache").
 * Stored to the millisecond (see TimeConverters); the server's microseconds only break ties
 * within one millisecond, where the id then decides.
 *
 * Never write this table with `OnConflictStrategy.REPLACE`: SQLite implements REPLACE as
 * delete-then-insert, which would cascade-delete the application's contacts, numbers, prep card
 * and linked titles. Use insert for a new row, upsert for the sync. The same applies to `contact`
 * (REPLACE there deletes its phone numbers); see [ContactEntity].
 */
@Entity(tableName = "application")
data class ApplicationEntity(
    @PrimaryKey
    val id: String,
    val roleTitle: String,
    val employer: String,
    /** Free text, for example "Internship" or "Graduate". */
    val roleType: String? = null,
    val source: ApplicationSource? = null,
    val sourceUrl: String? = null,
    val status: ApplicationStatus?,
    val appliedOn: LocalDate? = null,
    val closesOn: LocalDate? = null,
    val nextStep: String? = null,
    val nextStepDue: LocalDate? = null,
    val resumeVersionLabel: String? = null,
    val notes: String? = null,
    val createdAt: Instant,
    val updatedAt: Instant,
    /**
     * True only for rows loaded by demo mode. The sync reads and writes only rows where this is
     * false, and the demo loader only rows where it is true (C-12, "What does not change").
     */
    val isDemo: Boolean = false,
)
