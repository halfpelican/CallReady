package au.com.callready.data.sync

import au.com.callready.data.local.entity.ApplicationEntity
import au.com.callready.data.local.entity.ApplicationSource
import au.com.callready.data.local.entity.ApplicationStatus
import au.com.callready.data.local.entity.ContactEntity
import au.com.callready.data.local.entity.DocumentKind
import au.com.callready.data.local.entity.LinkedDocumentEntity
import au.com.callready.data.local.entity.LinkedMeetingEntity
import au.com.callready.data.local.entity.PhoneNumberEntity
import au.com.callready.data.remote.SyncApplicationDto
import java.time.DateTimeException
import java.time.Instant
import java.time.LocalDate
import java.time.OffsetDateTime
import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.serialization.json.JsonNull

/** Typed reason a sync payload failed validation. Carries zero payload values or IDs. */
enum class SyncValidationFailureReason {
    InvalidId,
    DuplicateId,
    InvalidTimestampOrDate,
    RowTooLarge,
}

/** Pre-validated Room rows extracted from a `GET /api/sync` response before opening any DB lock. */
data class ValidatedSyncBatch(
    val applications: List<ApplicationEntity>,
    val contacts: List<ContactEntity>,
    val numbers: List<PhoneNumberEntity>,
    val documentsByApplication: Map<String, List<LinkedDocumentEntity>>,
    val meetingsByApplication: Map<String, List<LinkedMeetingEntity>>,
    val applicationIdsWithoutPrepCard: Set<String>,
)

/** Outcome of validating a `GET /api/sync` response. */
sealed interface SyncPayloadValidationResult {
    data class Valid(val batch: ValidatedSyncBatch) : SyncPayloadValidationResult
    data class Invalid(val reason: SyncValidationFailureReason) : SyncPayloadValidationResult
}

/**
 * Validates and converts `GET /api/sync` DTOs into Room entities strictly BEFORE acquiring
 * [au.com.callready.data.local.CacheWriteCoordinator] or opening a Room write transaction (C-12).
 *
 * Enforces canonical hyphenated UUIDs at every depth (rejecting `demo:` and colon-bearing IDs),
 * uniqueness matching Room's primary keys, ISO-8601 timestamp/date parsing, contract null/empty
 * text rules, and per-row UTF-8 byte caps well below SQLite's 2 MB CursorWindow limit.
 */
@Singleton
class SyncPayloadValidator @Inject constructor() {

    fun validate(dtos: List<SyncApplicationDto>): SyncPayloadValidationResult {
        val applications = ArrayList<ApplicationEntity>(dtos.size)
        val contacts = ArrayList<ContactEntity>()
        val numbers = ArrayList<PhoneNumberEntity>()
        val documentsByApplication = LinkedHashMap<String, List<LinkedDocumentEntity>>(dtos.size)
        val meetingsByApplication = LinkedHashMap<String, List<LinkedMeetingEntity>>(dtos.size)
        val applicationIdsWithoutPrepCard = LinkedHashSet<String>()

        val seenApplicationIds = HashSet<String>(dtos.size)
        val seenContactIds = HashSet<String>()
        val seenPhoneNumberIds = HashSet<String>()

        for (appDto in dtos) {
            val appId = appDto.applicationId
            if (!isCanonicalUuid(appId)) {
                return SyncPayloadValidationResult.Invalid(SyncValidationFailureReason.InvalidId)
            }
            if (!seenApplicationIds.add(appId.lowercase())) {
                return SyncPayloadValidationResult.Invalid(SyncValidationFailureReason.DuplicateId)
            }

            val createdAt = parseTimestamp(appDto.createdAt)
                ?: return SyncPayloadValidationResult.Invalid(SyncValidationFailureReason.InvalidTimestampOrDate)
            val updatedAt = parseTimestamp(appDto.updatedAt)
                ?: return SyncPayloadValidationResult.Invalid(SyncValidationFailureReason.InvalidTimestampOrDate)
            val appliedOn = parseOptionalDate(appDto.appliedOn) {
                return SyncPayloadValidationResult.Invalid(SyncValidationFailureReason.InvalidTimestampOrDate)
            }
            val closesOn = parseOptionalDate(appDto.closesOn) {
                return SyncPayloadValidationResult.Invalid(SyncValidationFailureReason.InvalidTimestampOrDate)
            }
            val nextStepDue = parseOptionalDate(appDto.nextStepDue) {
                return SyncPayloadValidationResult.Invalid(SyncValidationFailureReason.InvalidTimestampOrDate)
            }

            val status = ApplicationStatus.fromStoredValue(appDto.status)
            val source = ApplicationSource.fromStoredValue(appDto.source)
            val appEntity = ApplicationEntity(
                id = appId,
                roleTitle = appDto.roleTitle.orEmpty(),
                employer = appDto.employer.orEmpty(),
                roleType = appDto.roleType.nullIfEmpty(),
                source = source,
                sourceUrl = appDto.sourceUrl.nullIfEmpty(),
                status = status,
                appliedOn = appliedOn,
                closesOn = closesOn,
                nextStep = appDto.nextStep.nullIfEmpty(),
                nextStepDue = nextStepDue,
                resumeVersionLabel = appDto.resumeVersionLabel.nullIfEmpty(),
                notes = appDto.notes.nullIfEmpty(),
                createdAt = createdAt,
                updatedAt = updatedAt,
                isDemo = false,
            )
            if (exceedsRowTextLimit(
                    appEntity.id,
                    appEntity.roleTitle,
                    appEntity.employer,
                    appEntity.roleType,
                    appEntity.source?.storedValue,
                    appEntity.sourceUrl,
                    appEntity.status?.storedValue,
                    appEntity.nextStep,
                    appEntity.resumeVersionLabel,
                    appEntity.notes,
                )
            ) {
                return SyncPayloadValidationResult.Invalid(SyncValidationFailureReason.RowTooLarge)
            }
            applications.add(appEntity)

            for (contactDto in appDto.contacts) {
                val contactId = contactDto.contactId
                if (!isCanonicalUuid(contactId)) {
                    return SyncPayloadValidationResult.Invalid(SyncValidationFailureReason.InvalidId)
                }
                if (!seenContactIds.add(contactId.lowercase())) {
                    return SyncPayloadValidationResult.Invalid(SyncValidationFailureReason.DuplicateId)
                }
                val contactEntity = ContactEntity(
                    id = contactId,
                    applicationId = appId,
                    name = contactDto.name.orEmpty(),
                    organisation = contactDto.organisation.nullIfEmpty(),
                    role = contactDto.role.nullIfEmpty(),
                    email = contactDto.email.nullIfEmpty(),
                )
                if (exceedsRowTextLimit(
                        contactEntity.id,
                        contactEntity.applicationId,
                        contactEntity.name,
                        contactEntity.organisation,
                        contactEntity.role,
                        contactEntity.email,
                    )
                ) {
                    return SyncPayloadValidationResult.Invalid(SyncValidationFailureReason.RowTooLarge)
                }
                contacts.add(contactEntity)

                for (numberDto in contactDto.phoneNumbers) {
                    val phoneNumberId = numberDto.phoneNumberId
                    if (!isCanonicalUuid(phoneNumberId)) {
                        return SyncPayloadValidationResult.Invalid(SyncValidationFailureReason.InvalidId)
                    }
                    if (!seenPhoneNumberIds.add(phoneNumberId.lowercase())) {
                        return SyncPayloadValidationResult.Invalid(SyncValidationFailureReason.DuplicateId)
                    }
                    val phoneEntity = PhoneNumberEntity(
                        id = phoneNumberId,
                        contactId = contactId,
                        e164 = numberDto.e164.orEmpty(),
                        label = numberDto.label.nullIfEmpty(),
                    )
                    if (exceedsRowTextLimit(
                            phoneEntity.id,
                            phoneEntity.contactId,
                            phoneEntity.e164,
                            phoneEntity.label,
                        )
                    ) {
                        return SyncPayloadValidationResult.Invalid(SyncValidationFailureReason.RowTooLarge)
                    }
                    numbers.add(phoneEntity)
                }
            }

            val seenDocIdsForApp = HashSet<String>(appDto.documents.size)
            val appDocs = ArrayList<LinkedDocumentEntity>(appDto.documents.size)
            appDto.documents.forEachIndexed { index, docDto ->
                val docId = docDto.documentId
                if (!isCanonicalUuid(docId)) {
                    return SyncPayloadValidationResult.Invalid(SyncValidationFailureReason.InvalidId)
                }
                if (!seenDocIdsForApp.add(docId.lowercase())) {
                    return SyncPayloadValidationResult.Invalid(SyncValidationFailureReason.DuplicateId)
                }
                val docEntity = LinkedDocumentEntity(
                    applicationId = appId,
                    documentId = docId,
                    title = docDto.title.orEmpty(),
                    kind = DocumentKind.fromStoredValue(docDto.kind),
                    position = index,
                )
                if (exceedsRowTextLimit(
                        docEntity.applicationId,
                        docEntity.documentId,
                        docEntity.title,
                        docEntity.kind.storedValue,
                    )
                ) {
                    return SyncPayloadValidationResult.Invalid(SyncValidationFailureReason.RowTooLarge)
                }
                appDocs.add(docEntity)
            }
            if (appDocs.isNotEmpty()) {
                documentsByApplication[appId] = appDocs
            }

            val seenMeetingIdsForApp = HashSet<String>(appDto.meetings.size)
            val appMeetings = ArrayList<LinkedMeetingEntity>(appDto.meetings.size)
            appDto.meetings.forEachIndexed { index, meetingDto ->
                val meetingId = meetingDto.meetingId
                if (!isCanonicalUuid(meetingId)) {
                    return SyncPayloadValidationResult.Invalid(SyncValidationFailureReason.InvalidId)
                }
                if (!seenMeetingIdsForApp.add(meetingId.lowercase())) {
                    return SyncPayloadValidationResult.Invalid(SyncValidationFailureReason.DuplicateId)
                }
                val meetingDate = parseRequiredDate(meetingDto.meetingDate)
                    ?: return SyncPayloadValidationResult.Invalid(SyncValidationFailureReason.InvalidTimestampOrDate)
                val meetingEntity = LinkedMeetingEntity(
                    applicationId = appId,
                    meetingId = meetingId,
                    title = meetingDto.title.orEmpty(),
                    meetingDate = meetingDate,
                    position = index,
                )
                if (exceedsRowTextLimit(
                        meetingEntity.applicationId,
                        meetingEntity.meetingId,
                        meetingEntity.title,
                    )
                ) {
                    return SyncPayloadValidationResult.Invalid(SyncValidationFailureReason.RowTooLarge)
                }
                appMeetings.add(meetingEntity)
            }
            if (appMeetings.isNotEmpty()) {
                meetingsByApplication[appId] = appMeetings
            }

            // Until S6-2 caches live cards, track prep_card == null so stale cached cards are deleted.
            if (appDto.prepCard == null || appDto.prepCard is JsonNull) {
                applicationIdsWithoutPrepCard.add(appId)
            }
        }

        return SyncPayloadValidationResult.Valid(
            ValidatedSyncBatch(
                applications = applications,
                contacts = contacts,
                numbers = numbers,
                documentsByApplication = documentsByApplication,
                meetingsByApplication = meetingsByApplication,
                applicationIdsWithoutPrepCard = applicationIdsWithoutPrepCard,
            ),
        )
    }

    private fun isCanonicalUuid(value: String): Boolean = CANONICAL_UUID_REGEX.matches(value)

    private fun parseTimestamp(value: String): Instant? = try {
        OffsetDateTime.parse(value).toInstant().also { it.toEpochMilli() }
    } catch (_: DateTimeException) {
        null
    } catch (_: ArithmeticException) {
        null
    }

    private fun parseRequiredDate(value: String): LocalDate? = try {
        LocalDate.parse(value)
    } catch (_: DateTimeException) {
        null
    }

    private inline fun parseOptionalDate(value: String?, onFailure: () -> Nothing): LocalDate? {
        if (value == null) return null
        return parseRequiredDate(value) ?: onFailure()
    }

    private fun String?.nullIfEmpty(): String? = if (this.isNullOrEmpty()) null else this

    private fun exceedsRowTextLimit(vararg values: String?): Boolean {
        var totalBytes = 0L
        for (value in values) {
            if (value != null) {
                totalBytes += utf8ByteCount(value)
                if (totalBytes > MAX_ROW_TEXT_UTF8_BYTES) {
                    return true
                }
            }
        }
        return false
    }

    private fun utf8ByteCount(text: String): Int {
        var bytes = 0
        var i = 0
        while (i < text.length) {
            val ch = text[i]
            when {
                ch.code < 0x80 -> {
                    bytes += 1
                    i += 1
                }
                ch.code < 0x800 -> {
                    bytes += 2
                    i += 1
                }
                Character.isHighSurrogate(ch) && i + 1 < text.length && Character.isLowSurrogate(text[i + 1]) -> {
                    bytes += 4
                    i += 2
                }
                else -> {
                    bytes += 3
                    i += 1
                }
            }
        }
        return bytes
    }

    companion object {
        const val MAX_ROW_TEXT_UTF8_BYTES: Int = 256 * 1024
        private val CANONICAL_UUID_REGEX =
            Regex("^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")
    }
}
