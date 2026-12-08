package au.com.callready.data.demo

import au.com.callready.data.local.entity.ApplicationEntity
import au.com.callready.data.local.entity.CallType
import au.com.callready.data.local.entity.ContactEntity
import au.com.callready.data.local.entity.PhoneNumberEntity
import au.com.callready.data.local.entity.PrepCardEntity
import java.time.Instant
import java.time.LocalDate

/**
 * The demo set after reading and checking, in file order. The rows the loader stores are Room
 * entities with their final demo ids ([DemoIds]), so the repository inserts them as they are.
 *
 * The snapshot, match-score and call-log sections are read and checked but never stored (C-12):
 * the phone no longer has snapshot or match-score tables, and nothing from demo mode enters the
 * outbox. They stay in `demo-set.json` for the server-side demo corpus (S2-6), and the reader
 * rejects unknown keys, so it still reads them; checking them keeps the shared file honest.
 */
data class DemoDataSet(val applications: List<DemoApplication>) {

    /** What [DemoDataRepository.load] inserts, by table. */
    fun summary(): DemoDataSummary = DemoDataSummary(
        applications = applications.size,
        contacts = applications.sumOf { it.contacts.size },
        phoneNumbers = applications.sumOf { app -> app.contacts.sumOf { it.phoneNumbers.size } },
        prepCards = applications.count { it.prepCard != null },
    )
}

/** One demo application and its children. [application] already has `isDemo = true`. */
data class DemoApplication(
    /** The record's key in demo-set.json, for tests and error messages; also the end of its id. */
    val key: String,
    val application: ApplicationEntity,
    val contacts: List<DemoContact>,
    val prepCard: PrepCardEntity?,
    /** Checked, not stored. */
    val snapshot: DemoSnapshot?,
    /** Checked, not stored. */
    val matchScore: DemoMatchScore?,
    /** Checked, not stored: no demo call enters the outbox. */
    val callLogs: List<DemoCallLog>,
)

/** A demo contact and its phone numbers, already normalised to E.164. */
data class DemoContact(
    val contact: ContactEntity,
    val phoneNumbers: List<PhoneNumberEntity>,
)

/** A demo snapshot section: the ad file's text, and when it was captured. Never stored. */
data class DemoSnapshot(
    val adText: String,
    val capturedAt: Instant,
)

/** A demo match-score section, checked to be 0 to 100. Never stored. */
data class DemoMatchScore(
    val score: Int,
    val matchedSkills: List<String>,
    val missingSkills: List<String>,
    val method: String,
    val computedAt: Instant,
)

/**
 * A demo call-log section, with its number normalised (null for a withheld caller). Never stored,
 * and deliberately not a `CallLogEntity`, so it cannot be put in the outbox by mistake.
 */
data class DemoCallLog(
    val e164: String?,
    val startedAt: Instant,
    val callType: CallType,
    val whoCalled: String?,
    val questionsAsked: List<String>,
    val outcome: String?,
    val nextStep: String?,
    val nextStepDue: LocalDate?,
)
