package au.com.callready.data.demo

import androidx.annotation.WorkerThread
import au.com.callready.data.local.entity.ApplicationEntity
import au.com.callready.data.local.entity.ApplicationSource
import au.com.callready.data.local.entity.ApplicationStatus
import au.com.callready.data.local.entity.CallType
import au.com.callready.data.local.entity.ContactEntity
import au.com.callready.data.local.entity.PhoneNumberEntity
import au.com.callready.data.local.entity.PrepCardEntity
import au.com.callready.data.phone.PhoneNumberNormaliser
import java.io.IOException
import java.nio.ByteBuffer
import java.nio.charset.CharacterCodingException
import java.nio.charset.CodingErrorAction
import java.time.Clock
import java.time.Instant
import java.time.LocalDate
import java.time.LocalTime
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.time.format.DateTimeParseException
import java.time.format.ResolverStyle
import javax.inject.Inject
import kotlinx.serialization.KSerializer
import kotlinx.serialization.json.Json

/**
 * Reads the bundled demo set ([MANIFEST] and the files it points to) and turns it into Room
 * entities ready to insert ([DemoDataSet]). It never touches the database, so everything that can
 * be wrong with the files is found before the repository starts its write transaction.
 *
 * Fails loudly: the first problem throws [DemoDataException] naming the file and the record. There
 * is no skipping and no best effort, because a quietly incomplete demo is worse than a failing
 * test. What it checks:
 *
 * - JSON is parsed strictly ([strictJson]): unknown keys, missing required keys, wrong types and
 *   malformed JSON fail.
 * - Status, source and call type must be one of the stored values of the entity enums. This is
 *   stricter than reading the server's values, where an unknown status or source is tolerated
 *   (C-12): an unknown value in the app's own demo file is a typo.
 * - Every phone number goes through the app's [PhoneNumberNormaliser]. One that does not
 *   normalise fails the load.
 * - Referenced files must exist under the right folder, be UTF-8 and not be blank. Prep cards must
 *   have the CR-04 card's shape within its limits ([DemoPrepCard.problems]).
 * - Present text values must not be blank (leave an optional field out instead), keys must be
 *   unique, scores must be 0 to 100, times must be `HH:mm`.
 *
 * The snapshot, match-score and call-log sections are checked like everything else but never
 * stored (see [DemoDataSet]).
 *
 * Dates in the files are relative ([RelativeDate], [RelativeDateTime]) and are resolved against
 * [clock], read once per [read] so one load has one "today". Times are wall-clock times in the
 * clock's zone.
 *
 * Ids are demo ids made from the record's key and positions ([DemoIds]). Every application is
 * marked `isDemo = true`, which is what lets `deleteDemoApplications()` find it and everything
 * that cascades from it. The file carries no creation time, so each application gets one: the
 * moment of the load for the first record, one second earlier for each record after it. File
 * order is then newest first, as the sync lists applications, and "most recent" among demo rows
 * with the same applied date follows the file. The update time is the creation time.
 *
 * Error messages include the offending value, phone numbers included. Every value here comes from
 * the public, synthetic demo files, never from the user.
 */
class DemoDataReader @Inject constructor(
    private val source: DemoDataSource,
    private val normaliser: PhoneNumberNormaliser,
    private val clock: Clock,
) {

    /**
     * Reads and checks the whole set. Blocking (file reads, libphonenumber): call it off the main
     * thread.
     *
     * @throws DemoDataException on the first problem found.
     */
    @WorkerThread
    fun read(): DemoDataSet {
        val file = decode(MANIFEST, DemoSetFile.serializer())
        if (file.formatVersion != FORMAT_VERSION) {
            fail(MANIFEST, "formatVersion is ${file.formatVersion}; this app reads version $FORMAT_VERSION")
        }
        if (file.applications.isEmpty()) fail(MANIFEST, "applications is empty")
        val repeated = file.applications.groupingBy { it.key }.eachCount().filterValues { it > 1 }.keys
        if (repeated.isNotEmpty()) fail(MANIFEST, "application keys must be unique; repeated: $repeated")

        val dates = DateResolver(clock)
        return DemoDataSet(file.applications.mapIndexed { index, record -> application(record, index, dates) })
    }

    private fun application(record: ApplicationRecord, index: Int, dates: DateResolver): DemoApplication {
        val at = "$MANIFEST, application $index ('${record.key}')"
        // Also keeps colons out of demo ids after the prefix, so the id's parts cannot be confused.
        if (!KEY_PATTERN.matches(record.key)) fail(at, "key must be lower-case letters, digits and hyphens")

        val id = DemoIds.application(record.key)
        val createdAt = dates.now.minusSeconds(index.toLong())
        val application = ApplicationEntity(
            id = id,
            roleTitle = text(at, "roleTitle", record.roleTitle),
            employer = text(at, "employer", record.employer),
            roleType = optionalText(at, "roleType", record.roleType),
            source = record.source?.let { storedValue(at, "source", it, ApplicationSource.entries) { e -> e.storedValue } },
            sourceUrl = optionalText(at, "sourceUrl", record.sourceUrl),
            status = storedValue(at, "status", record.status, ApplicationStatus.entries) { it.storedValue },
            appliedOn = record.appliedOn?.let { dates.date(at, "appliedOn", it) },
            closesOn = record.closesOn?.let { dates.date(at, "closesOn", it) },
            nextStep = optionalText(at, "nextStep", record.nextStep),
            nextStepDue = record.nextStepDue?.let { dates.date(at, "nextStepDue", it) },
            resumeVersionLabel = optionalText(at, "resumeVersionLabel", record.resumeVersionLabel),
            notes = optionalText(at, "notes", record.notes),
            createdAt = createdAt,
            updatedAt = createdAt,
            isDemo = true,
        )

        return DemoApplication(
            key = record.key,
            application = application,
            contacts = record.contacts.mapIndexed { i, contact -> contact(contact, "$at, contacts[$i]", record.key, i) },
            prepCard = record.prepCard?.let { prepCard(it, "$at, prepCard", id, dates) },
            snapshot = record.snapshot?.let { snapshot(it, "$at, snapshot", dates) },
            matchScore = record.matchScore?.let { matchScore(it, "$at, matchScore", dates) },
            callLogs = record.callLogs.mapIndexed { i, log -> callLog(log, "$at, callLogs[$i]", dates) },
        )
    }

    private fun snapshot(record: SnapshotRecord, at: String, dates: DateResolver): DemoSnapshot {
        val adText = readText(checkedPath(at, "adFile", record.adFile, AD_FOLDER))
        if (adText.isBlank()) fail(record.adFile, "is blank")
        // Not kept, but it must exist and not be blank: the server-side demo corpus reads it (S2-6).
        record.resumeFile?.let { path ->
            if (readText(checkedPath(at, "resumeFile", path, RESUME_FOLDER)).isBlank()) fail(path, "is blank")
        }
        return DemoSnapshot(
            adText = adText,
            capturedAt = dates.instant(at, "capturedAt", record.capturedAt),
        )
    }

    private fun contact(record: ContactRecord, at: String, applicationKey: String, index: Int): DemoContact {
        val email = optionalText(at, "email", record.email)
        if (email != null && !EMAIL_SHAPE.matches(email)) fail(at, "email '$email' is not an email address")
        val contactId = DemoIds.contact(applicationKey, index)
        return DemoContact(
            contact = ContactEntity(
                id = contactId,
                applicationId = DemoIds.application(applicationKey),
                name = text(at, "name", record.name),
                organisation = optionalText(at, "organisation", record.organisation),
                role = optionalText(at, "role", record.role),
                email = email,
            ),
            phoneNumbers = record.phoneNumbers.mapIndexed { i, number ->
                val numberAt = "$at, phoneNumbers[$i]"
                PhoneNumberEntity(
                    id = DemoIds.phoneNumber(applicationKey, index, i),
                    contactId = contactId,
                    e164 = e164(numberAt, number.number),
                    label = optionalText(numberAt, "label", number.label),
                )
            },
        )
    }

    private fun prepCard(record: PrepCardRecord, at: String, applicationId: String, dates: DateResolver): PrepCardEntity {
        val path = checkedPath(at, "file", record.file, PREP_CARD_FOLDER)
        val card = decode(path, DemoPrepCard.serializer())
        val problems = card.problems()
        if (problems.isNotEmpty()) fail(path, problems.joinToString("; "))
        return PrepCardEntity(
            applicationId = applicationId,
            // Re-encoded from the checked model, so the stored JSON has exactly the card's fields.
            json = strictJson.encodeToString(DemoPrepCard.serializer(), card),
            model = text(at, "model", record.model),
            generatedAt = dates.instant(at, "generatedAt", record.generatedAt),
        )
    }

    private fun matchScore(record: MatchScoreRecord, at: String, dates: DateResolver): DemoMatchScore {
        if (record.score !in MIN_SCORE..MAX_SCORE) fail(at, "score ${record.score} is outside $MIN_SCORE to $MAX_SCORE")
        return DemoMatchScore(
            score = record.score,
            matchedSkills = texts(at, "matchedSkills", record.matchedSkills),
            missingSkills = texts(at, "missingSkills", record.missingSkills),
            method = text(at, "method", record.method),
            computedAt = dates.instant(at, "computedAt", record.computedAt),
        )
    }

    private fun callLog(record: CallLogRecord, at: String, dates: DateResolver): DemoCallLog = DemoCallLog(
        // Null only when the file says "number": null (a withheld caller).
        e164 = record.number?.let { e164(at, it) },
        startedAt = dates.instant(at, "startedAt", record.startedAt),
        callType = storedValue(at, "callType", record.callType, CallType.entries) { it.storedValue },
        whoCalled = optionalText(at, "whoCalled", record.whoCalled),
        questionsAsked = texts(at, "questionsAsked", record.questionsAsked),
        outcome = optionalText(at, "outcome", record.outcome),
        nextStep = optionalText(at, "nextStep", record.nextStep),
        nextStepDue = record.nextStepDue?.let { dates.date(at, "nextStepDue", it) },
    )

    private fun e164(at: String, written: String): String =
        normaliser.normalise(written) ?: fail(at, "phone number '$written' does not normalise to E.164")

    // --- Files ---

    private fun checkedPath(at: String, field: String, path: String, folder: String): String {
        if (!PATH_PATTERN.matches(path) || !path.startsWith(folder)) {
            fail(at, "$field '$path' must be a .txt or .json file under $folder, in lower case, relative to demo-data/")
        }
        return path
    }

    private fun <T> decode(path: String, serializer: KSerializer<T>): T {
        val text = readText(path)
        return try {
            strictJson.decodeFromString(serializer, text)
        } catch (e: IllegalArgumentException) {
            // kotlinx.serialization's SerializationException is an IllegalArgumentException.
            fail(path, "is not valid: ${e.message}", e)
        }
    }

    /** UTF-8 text with any byte-order mark removed and Windows line endings turned into `\n`. */
    private fun readText(path: String): String {
        val bytes = try {
            source.read(path)
        } catch (e: IOException) {
            fail(path, "is missing or cannot be read (${e.javaClass.simpleName})", e)
        }
        val text = try {
            Charsets.UTF_8.newDecoder()
                .onMalformedInput(CodingErrorAction.REPORT)
                .onUnmappableCharacter(CodingErrorAction.REPORT)
                .decode(ByteBuffer.wrap(bytes))
                .toString()
        } catch (e: CharacterCodingException) {
            fail(path, "is not valid UTF-8", e)
        }
        return text.removePrefix(BYTE_ORDER_MARK).replace("\r\n", "\n").trimEnd()
    }

    // --- Values ---

    private fun text(at: String, field: String, value: String): String {
        if (value.isBlank()) fail(at, "$field is blank")
        return value
    }

    private fun optionalText(at: String, field: String, value: String?): String? {
        if (value != null && value.isBlank()) fail(at, "$field is blank; leave it out instead")
        return value
    }

    private fun texts(at: String, field: String, values: List<String>): List<String> {
        values.forEachIndexed { i, value -> if (value.isBlank()) fail(at, "$field[$i] is blank") }
        return values
    }

    private fun <E> storedValue(at: String, field: String, value: String, all: List<E>, stored: (E) -> String): E =
        all.firstOrNull { stored(it) == value }
            ?: fail(at, "$field '$value' is not one of ${all.map(stored)}")

    /** Resolves relative days, and gives creation times, from one reading of the clock. */
    private class DateResolver(clock: Clock) {
        private val zone: ZoneId = clock.zone

        /** The moment of the load. */
        val now: Instant = clock.instant()
        private val today: LocalDate = now.atZone(zone).toLocalDate()

        fun date(at: String, field: String, value: RelativeDate): LocalDate =
            today.plusDays(checkedDay(at, field, value.day))

        fun instant(at: String, field: String, value: RelativeDateTime): Instant {
            val day = checkedDay(at, field, value.day)
            val time = try {
                LocalTime.parse(value.time, TIME_FORMAT)
            } catch (e: DateTimeParseException) {
                fail(at, "$field.time '${value.time}' is not a 24-hour HH:mm time", e)
            }
            return today.plusDays(day).atTime(time).atZone(zone).toInstant()
        }

        private fun checkedDay(at: String, field: String, day: Int): Long {
            if (day !in -MAX_DAY_OFFSET..MAX_DAY_OFFSET) {
                fail(at, "$field.day $day is more than $MAX_DAY_OFFSET days from the load date")
            }
            return day.toLong()
        }
    }

    companion object {
        /** The set's index file, relative to `demo-data/`. */
        const val MANIFEST: String = "demo-set.json"

        /** The [MANIFEST] format this code reads. Change both together. */
        const val FORMAT_VERSION: Int = 1

        const val AD_FOLDER: String = "job-ads/"
        const val RESUME_FOLDER: String = "resume/"
        const val PREP_CARD_FOLDER: String = "prep-cards/"

        /**
         * The JSON settings for the demo files. These are kotlinx.serialization's defaults, written
         * out because strictness is the point: an unknown key, a quoted literal, a null for a
         * non-null field or a missing required key is an error. (The network Json in NetworkModule
         * ignores unknown keys on purpose; it must not be used here.)
         */
        internal val strictJson: Json = Json {
            ignoreUnknownKeys = false
            isLenient = false
            coerceInputValues = false
            explicitNulls = true
        }

        private const val MIN_SCORE = 0
        private const val MAX_SCORE = 100

        /** A sanity bound that catches typos such as -240 for -24. */
        private const val MAX_DAY_OFFSET = 366

        private val BYTE_ORDER_MARK: String = Char(0xFEFF).toString()
        private val KEY_PATTERN = Regex("[a-z0-9]+(-[a-z0-9]+)*")
        private val PATH_PATTERN = Regex("[a-z0-9-]+(/[a-z0-9-]+)*\\.(txt|json)")
        private val EMAIL_SHAPE = Regex("[^@\\s]+@[^@\\s]+\\.[^@\\s]+")
        private val TIME_FORMAT: DateTimeFormatter =
            DateTimeFormatter.ofPattern("HH:mm").withResolverStyle(ResolverStyle.STRICT)

        private fun fail(where: String, problem: String, cause: Throwable? = null): Nothing =
            throw DemoDataException("$where: $problem", cause)
    }
}
