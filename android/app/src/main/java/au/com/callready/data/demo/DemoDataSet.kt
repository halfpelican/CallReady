package au.com.callready.data.demo

import au.com.callready.data.local.entity.ApplicationEntity
import au.com.callready.data.local.entity.CallLogEntity
import au.com.callready.data.local.entity.ContactEntity
import au.com.callready.data.local.entity.MatchScoreEntity
import au.com.callready.data.local.entity.PhoneNumberEntity
import au.com.callready.data.local.entity.PrepCardEntity
import au.com.callready.data.local.entity.SnapshotEntity

/**
 * The demo set after reading and checking: Room entities ready to insert, in file order.
 *
 * Ids and foreign keys are [UNSAVED_ID] placeholders. The repository fills them in from the ids
 * generated as it inserts parents before children. A placeholder that slipped through would fail
 * the foreign key check, never attach a row to the wrong parent.
 */
data class DemoDataSet(val applications: List<DemoApplication>) {

    fun summary(): DemoDataSummary = DemoDataSummary(
        applications = applications.size,
        contacts = applications.sumOf { it.contacts.size },
        phoneNumbers = applications.sumOf { app -> app.contacts.sumOf { it.phoneNumbers.size } },
        snapshots = applications.count { it.snapshot != null },
        prepCards = applications.count { it.prepCard != null },
        matchScores = applications.count { it.matchScore != null },
        callLogs = applications.sumOf { it.callLogs.size },
    )

    companion object {
        /** Placeholder for an id that Room has not generated yet. */
        const val UNSAVED_ID: Long = 0
    }
}

/** One demo application and its children. [application] already has `isDemo = true`. */
data class DemoApplication(
    /** The record's key in demo-set.json, for tests and error messages. Not stored. */
    val key: String,
    val application: ApplicationEntity,
    val snapshot: SnapshotEntity?,
    val contacts: List<DemoContact>,
    val prepCard: PrepCardEntity?,
    val matchScore: MatchScoreEntity?,
    val callLogs: List<CallLogEntity>,
)

/** A demo contact and its phone numbers, already normalised to E.164. */
data class DemoContact(
    val contact: ContactEntity,
    val phoneNumbers: List<PhoneNumberEntity>,
)
