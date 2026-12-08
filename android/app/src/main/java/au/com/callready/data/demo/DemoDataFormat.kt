package au.com.callready.data.demo

import kotlinx.serialization.Serializable

/*
 * The file format of demo-data/demo-set.json, as strict kotlinx.serialization models.
 *
 * These mirror the JSON exactly and are never stored. DemoDataReader turns them into Room
 * entities, and the snapshot, match-score and call-log sections into checked values that are not
 * stored (C-12; see DemoDataSet). The file itself is unchanged since S1-5: the server-side demo
 * corpus (S2-6) reads the same sections. Parsing is strict (see DemoDataReader.strictJson): an
 * unknown key, a missing required key, a wrong type or malformed JSON fails the whole load.
 *
 * Optional fields have defaults so they can be left out of the file. That stays safe because
 * unknown keys are rejected: a misspelt optional key is an error, never a silently missing value.
 *
 * Text values that map to enums (status, source, callType) are kept as strings here and matched
 * against the entity enums' own `storedValue`, so the spellings live in one place (CR-01 and
 * CR-05) and an unknown value gets an error that lists the allowed ones.
 *
 * Dates are relative to the day the set is loaded, so the demo never goes stale: see
 * [RelativeDate] and [RelativeDateTime].
 */

/** The whole file. [formatVersion] must be [DemoDataReader.FORMAT_VERSION]. */
@Serializable
internal data class DemoSetFile(
    val formatVersion: Int,
    val applications: List<ApplicationRecord>,
)

/**
 * One application with everything that hangs off it. Children are nested, so a contact cannot
 * exist without its demo application: every row the loader inserts cascades from an application
 * with `isDemo = true`, which is what `deleteDemoApplications()` removes.
 *
 * There is deliberately no `isDemo` field: the loader sets it on every row, and a file that tries
 * to set it fails as an unknown key.
 */
@Serializable
internal data class ApplicationRecord(
    /** Stable, unique, lower-case id used in file names and error messages, and in demo ids. */
    val key: String,
    val roleTitle: String,
    val employer: String,
    val roleType: String? = null,
    val source: String? = null,
    val sourceUrl: String? = null,
    val status: String,
    val appliedOn: RelativeDate? = null,
    val closesOn: RelativeDate? = null,
    val nextStep: String? = null,
    val nextStepDue: RelativeDate? = null,
    val resumeVersionLabel: String? = null,
    val notes: String? = null,
    val snapshot: SnapshotRecord? = null,
    val contacts: List<ContactRecord> = emptyList(),
    val prepCard: PrepCardRecord? = null,
    val matchScore: MatchScoreRecord? = null,
    val callLogs: List<CallLogRecord> = emptyList(),
)

/**
 * [adFile] (under `job-ads/`) holds the ad's text and [resumeFile] (under `resume/`) records which
 * resume was sent. Both are checked to exist and not be blank; neither is stored on the phone.
 */
@Serializable
internal data class SnapshotRecord(
    val adFile: String,
    val resumeFile: String? = null,
    val capturedAt: RelativeDateTime,
)

@Serializable
internal data class ContactRecord(
    val name: String,
    val organisation: String? = null,
    val role: String? = null,
    val email: String? = null,
    val phoneNumbers: List<PhoneNumberRecord> = emptyList(),
)

/** [number] is written as a person would write it; the loader normalises it to E.164. */
@Serializable
internal data class PhoneNumberRecord(
    val number: String,
    val label: String? = null,
)

/** [file] (under `prep-cards/`) holds the card in [DemoPrepCard]'s shape. */
@Serializable
internal data class PrepCardRecord(
    val file: String,
    val model: String,
    val generatedAt: RelativeDateTime,
)

@Serializable
internal data class MatchScoreRecord(
    val score: Int,
    val matchedSkills: List<String>,
    val missingSkills: List<String>,
    val method: String,
    val computedAt: RelativeDateTime,
)

/**
 * [number] has no default on purpose: every call log must say `"number": null` to mean a withheld
 * caller, so a forgotten number cannot pass as withheld.
 */
@Serializable
internal data class CallLogRecord(
    val number: String?,
    val startedAt: RelativeDateTime,
    val callType: String,
    val whoCalled: String? = null,
    val questionsAsked: List<String> = emptyList(),
    val outcome: String? = null,
    val nextStep: String? = null,
    val nextStepDue: RelativeDate? = null,
)

/** A calendar date as whole days from the load date: 0 is today, -3 three days ago, 2 in two days. */
@Serializable
internal data class RelativeDate(val day: Int)

/**
 * A moment as whole days from the load date plus a wall-clock [time] (`HH:mm`, 24-hour) in the
 * device's time zone. The demo's "applied at 9:40 pm" stays 9:40 pm whatever day it is loaded.
 */
@Serializable
internal data class RelativeDateTime(val day: Int, val time: String)
