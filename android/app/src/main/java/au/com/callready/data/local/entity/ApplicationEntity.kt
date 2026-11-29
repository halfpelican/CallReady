package au.com.callready.data.local.entity

import androidx.room3.Entity
import androidx.room3.PrimaryKey
import java.time.LocalDate

/**
 * One job application (SPEC section 6, Application). Column names are the spec's field names.
 *
 * Nullable fields are the ones a Draft may not have yet: [roleType], [source], [sourceUrl],
 * [appliedOn], [closesOn] (many ads have none), [nextStep], [nextStepDue], [resumeVersionLabel]
 * and [notes]. A role title, employer and status are known from the moment an application exists.
 *
 * Never write this table with `OnConflictStrategy.REPLACE`: SQLite implements REPLACE as
 * delete-then-insert, which would cascade-delete the application's contacts, snapshot, prep card
 * and match score. Use insert + update, or upsert. The same applies to every parent table,
 * including `contact` (REPLACE there deletes its phone numbers); see [ContactEntity].
 */
@Entity(tableName = "application")
data class ApplicationEntity(
    @PrimaryKey(autoGenerate = true)
    val id: Long = 0,
    val roleTitle: String,
    val employer: String,
    /** Free text, for example "Internship" or "Graduate". */
    val roleType: String? = null,
    val source: ApplicationSource? = null,
    val sourceUrl: String? = null,
    val status: ApplicationStatus,
    val appliedOn: LocalDate? = null,
    val closesOn: LocalDate? = null,
    val nextStep: String? = null,
    val nextStepDue: LocalDate? = null,
    val resumeVersionLabel: String? = null,
    val notes: String? = null,
    /** True only for rows loaded by demo mode, so they can be removed without touching real data. */
    val isDemo: Boolean = false,
)
