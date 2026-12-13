package au.com.callready.data.sync

import au.com.callready.data.local.entity.ApplicationSource
import au.com.callready.data.local.entity.ApplicationStatus
import au.com.callready.data.local.entity.DocumentKind
import au.com.callready.data.remote.SyncApplicationDto
import au.com.callready.data.remote.SyncContactDto
import au.com.callready.data.remote.SyncLinkedDocumentDto
import au.com.callready.data.remote.SyncLinkedMeetingDto
import au.com.callready.data.remote.SyncPhoneNumberDto
import au.com.callready.testing.TestData
import java.time.Instant
import java.time.LocalDate
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.buildJsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * Plain-JVM tests for [SyncPayloadValidator] covering UUID enforcement, duplicate rejection,
 * null/empty text normalization, timestamp/date parsing, enum fallbacks, and per-row CursorWindow
 * size limits.
 */
class SyncPayloadValidatorTest {

    private val validator = SyncPayloadValidator()

    @Test
    fun `valid multi-application payload converts cleanly with isDemo false and 0-based positions`() {
        val dto1 = SyncApplicationDto(
            applicationId = UUID_APP_1,
            roleTitle = "Graduate Data Analyst",
            employer = "Example Logistics Pty Ltd",
            roleType = "Graduate",
            source = "Seek",
            sourceUrl = "https://jobs.example.com/1",
            status = "Contacted",
            appliedOn = "2026-11-20",
            closesOn = "2026-12-10",
            nextStep = "Phone screen",
            nextStepDue = "2026-12-05",
            resumeVersionLabel = "resume-v1",
            notes = "Synthetic note.",
            createdAt = "2026-11-20T09:15:00.123456+11:00",
            updatedAt = "2026-11-21T14:02:11Z",
            contacts = listOf(
                SyncContactDto(
                    contactId = UUID_CONTACT_1,
                    name = "Pat Placeholder",
                    organisation = "Example Talent Partners",
                    role = "Recruiter",
                    email = "pat@example.com",
                    phoneNumbers = listOf(
                        SyncPhoneNumberDto(UUID_NUM_1, TestData.MOBILE_1, "mobile"),
                        SyncPhoneNumberDto(UUID_NUM_2, TestData.LANDLINE_1, null),
                    ),
                ),
            ),
            documents = listOf(
                SyncLinkedDocumentDto(UUID_DOC_1, "Job ad", "job_ad"),
                SyncLinkedDocumentDto(UUID_DOC_2, "Future kind", "portfolio"),
            ),
            meetings = listOf(
                SyncLinkedMeetingDto(UUID_MTG_1, "Phone screen", "2026-11-25"),
                SyncLinkedMeetingDto(UUID_MTG_2, "Panel", "2026-12-01"),
            ),
            prepCard = null,
        )
        val dto2 = SyncApplicationDto(
            applicationId = UUID_APP_2,
            roleTitle = null,
            employer = "",
            roleType = "",
            source = "future_source",
            sourceUrl = "",
            status = "FutureStatus",
            appliedOn = null,
            closesOn = null,
            nextStep = "",
            nextStepDue = null,
            resumeVersionLabel = "",
            notes = "",
            createdAt = "2026-11-19T00:00:00Z",
            updatedAt = "2026-11-19T00:00:00Z",
            contacts = listOf(
                SyncContactDto(
                    contactId = UUID_CONTACT_2,
                    name = null,
                    organisation = "",
                    role = "",
                    email = "",
                    phoneNumbers = listOf(
                        SyncPhoneNumberDto(UUID_NUM_3, null, ""),
                    ),
                ),
            ),
            documents = listOf(
                SyncLinkedDocumentDto(UUID_DOC_1, null, null),
            ),
            meetings = listOf(
                SyncLinkedMeetingDto(UUID_MTG_1, null, "2026-11-28"),
            ),
            prepCard = buildJsonObject { put("summary", JsonPrimitive("Synthetic card")) },
        )

        val result = validator.validate(listOf(dto1, dto2))
        assertTrue(result is SyncPayloadValidationResult.Valid)
        val batch = (result as SyncPayloadValidationResult.Valid).batch

        assertEquals(2, batch.applications.size)
        val app1 = batch.applications[0]
        assertEquals(UUID_APP_1, app1.id)
        assertFalse(app1.isDemo)
        assertEquals(ApplicationStatus.CONTACTED, app1.status)
        assertEquals(ApplicationSource.SEEK, app1.source)
        assertEquals(LocalDate.of(2026, 11, 20), app1.appliedOn)
        assertEquals(LocalDate.of(2026, 12, 10), app1.closesOn)
        assertEquals(LocalDate.of(2026, 12, 5), app1.nextStepDue)
        assertEquals(Instant.parse("2026-11-19T22:15:00.123456Z"), app1.createdAt)
        assertEquals(Instant.parse("2026-11-21T14:02:11Z"), app1.updatedAt)

        // Second app tests null/"" rules, unknown enum mappings, shared doc/meeting IDs across apps, non-null prep_card.
        val app2 = batch.applications[1]
        assertEquals("", app2.roleTitle)
        assertEquals("", app2.employer)
        assertNull(app2.roleType)
        assertEquals(ApplicationSource.OTHER, app2.source)
        assertNull(app2.sourceUrl)
        assertNull(app2.status)
        assertNull(app2.nextStep)
        assertNull(app2.resumeVersionLabel)
        assertNull(app2.notes)
        assertFalse(app2.isDemo)

        assertEquals(2, batch.contacts.size)
        assertEquals("", batch.contacts[1].name)
        assertNull(batch.contacts[1].organisation)
        assertNull(batch.contacts[1].role)
        assertNull(batch.contacts[1].email)

        assertEquals(3, batch.numbers.size)
        assertEquals("", batch.numbers[2].e164)
        assertNull(batch.numbers[2].label)

        val docs1 = batch.documentsByApplication.getValue(UUID_APP_1)
        assertEquals(listOf(0, 1), docs1.map { it.position })
        assertEquals(DocumentKind.JOB_AD, docs1[0].kind)
        assertEquals(DocumentKind.OTHER, docs1[1].kind)

        val docs2 = batch.documentsByApplication.getValue(UUID_APP_2)
        assertEquals("", docs2[0].title)
        assertEquals(DocumentKind.OTHER, docs2[0].kind)

        val meetings1 = batch.meetingsByApplication.getValue(UUID_APP_1)
        assertEquals(listOf(0, 1), meetings1.map { it.position })
        assertEquals(LocalDate.of(2026, 11, 25), meetings1[0].meetingDate)

        // Only app1 had prep_card == null
        assertEquals(setOf(UUID_APP_1), batch.applicationIdsWithoutPrepCard)
    }

    @Test
    fun `empty list validates cleanly`() {
        val result = validator.validate(emptyList())
        assertTrue(result is SyncPayloadValidationResult.Valid)
        val batch = (result as SyncPayloadValidationResult.Valid).batch
        assertTrue(batch.applications.isEmpty())
        assertTrue(batch.contacts.isEmpty())
        assertTrue(batch.numbers.isEmpty())
        assertTrue(batch.documentsByApplication.isEmpty())
        assertTrue(batch.meetingsByApplication.isEmpty())
        assertTrue(batch.applicationIdsWithoutPrepCard.isEmpty())
    }

    @Test
    fun `rejects demo, colon-bearing, blank, whitespace and non-UUID ids at every depth`() {
        val badIds = listOf(
            "demo:grad-1",
            "has:colon",
            "",
            "   ",
            "app-uuid-1",
            " $UUID_APP_1",
            "$UUID_APP_1 ",
            "11111111111141118111111111111111", // missing hyphens
            "11111111-1111-4111-8111-11111111111g", // non-hex
        )

        for (badId in badIds) {
            assertEquals(
                SyncPayloadValidationResult.Invalid(SyncValidationFailureReason.InvalidId),
                validator.validate(listOf(validApp(applicationId = badId))),
            )
            assertEquals(
                SyncPayloadValidationResult.Invalid(SyncValidationFailureReason.InvalidId),
                validator.validate(
                    listOf(validApp(contacts = listOf(validContact(contactId = badId)))),
                ),
            )
            assertEquals(
                SyncPayloadValidationResult.Invalid(SyncValidationFailureReason.InvalidId),
                validator.validate(
                    listOf(
                        validApp(
                            contacts = listOf(
                                validContact(phoneNumbers = listOf(validNumber(phoneNumberId = badId))),
                            ),
                        ),
                    ),
                ),
            )
            assertEquals(
                SyncPayloadValidationResult.Invalid(SyncValidationFailureReason.InvalidId),
                validator.validate(
                    listOf(validApp(documents = listOf(SyncLinkedDocumentDto(badId, "Title", "job_ad")))),
                ),
            )
            assertEquals(
                SyncPayloadValidationResult.Invalid(SyncValidationFailureReason.InvalidId),
                validator.validate(
                    listOf(validApp(meetings = listOf(SyncLinkedMeetingDto(badId, "Title", "2026-11-25")))),
                ),
            )
        }
    }

    @Test
    fun `rejects duplicate application, contact, number across response and duplicate links within app`() {
        // Duplicate applicationId (including case-insensitive match)
        assertEquals(
            SyncPayloadValidationResult.Invalid(SyncValidationFailureReason.DuplicateId),
            validator.validate(listOf(validApp(UUID_APP_1), validApp(UUID_APP_1.uppercase()))),
        )

        // Duplicate contactId across two apps
        assertEquals(
            SyncPayloadValidationResult.Invalid(SyncValidationFailureReason.DuplicateId),
            validator.validate(
                listOf(
                    validApp(UUID_APP_1, contacts = listOf(validContact(UUID_CONTACT_1))),
                    validApp(UUID_APP_2, contacts = listOf(validContact(UUID_CONTACT_1))),
                ),
            ),
        )

        // Duplicate phoneNumberId across contacts
        assertEquals(
            SyncPayloadValidationResult.Invalid(SyncValidationFailureReason.DuplicateId),
            validator.validate(
                listOf(
                    validApp(
                        UUID_APP_1,
                        contacts = listOf(
                            validContact(UUID_CONTACT_1, phoneNumbers = listOf(validNumber(UUID_NUM_1))),
                            validContact(UUID_CONTACT_2, phoneNumbers = listOf(validNumber(UUID_NUM_1))),
                        ),
                    ),
                ),
            ),
        )

        // Duplicate documentId within same app
        assertEquals(
            SyncPayloadValidationResult.Invalid(SyncValidationFailureReason.DuplicateId),
            validator.validate(
                listOf(
                    validApp(
                        UUID_APP_1,
                        documents = listOf(
                            SyncLinkedDocumentDto(UUID_DOC_1, "Doc A", "job_ad"),
                            SyncLinkedDocumentDto(UUID_DOC_1, "Doc B", "resume"),
                        ),
                    ),
                ),
            ),
        )

        // Duplicate meetingId within same app
        assertEquals(
            SyncPayloadValidationResult.Invalid(SyncValidationFailureReason.DuplicateId),
            validator.validate(
                listOf(
                    validApp(
                        UUID_APP_1,
                        meetings = listOf(
                            SyncLinkedMeetingDto(UUID_MTG_1, "M1", "2026-11-25"),
                            SyncLinkedMeetingDto(UUID_MTG_1, "M2", "2026-11-26"),
                        ),
                    ),
                ),
            ),
        )
    }

    @Test
    fun `rejects invalid timestamps and dates`() {
        val cases = listOf(
            validApp(createdAt = "not-a-timestamp"),
            validApp(createdAt = "2026-11-20T09:15:00"), // missing timezone offset
            validApp(createdAt = "+999999999-12-31T23:59:59Z"), // overflows Instant.toEpochMilli()
            validApp(updatedAt = "+999999999-12-31T23:59:59Z"),
            validApp(updatedAt = ""),
            validApp(appliedOn = "2026-02-30"),
            validApp(appliedOn = ""),
            validApp(closesOn = "20-11-2026"),
            validApp(nextStepDue = "bad"),
            validApp(meetings = listOf(SyncLinkedMeetingDto(UUID_MTG_1, "Screen", "bad-date"))),
        )
        for (dto in cases) {
            assertEquals(
                SyncPayloadValidationResult.Invalid(SyncValidationFailureReason.InvalidTimestampOrDate),
                validator.validate(listOf(dto)),
            )
        }
    }

    @Test
    fun `enforces 256 KiB UTF-8 byte cap per entity row while counting multi-byte characters accurately`() {
        val cap = SyncPayloadValidator.MAX_ROW_TEXT_UTF8_BYTES
        val fixedAppOverheadBytes = SyncPayloadValidatorTestHelper.baseAppUtf8Bytes()

        // Exactly at limit passes
        val fittingNotes = "a".repeat(cap - fixedAppOverheadBytes)
        assertTrue(validator.validate(listOf(validApp(notes = fittingNotes))) is SyncPayloadValidationResult.Valid)

        // 1 byte over fails on application
        val oversizedNotes = "a".repeat(cap - fixedAppOverheadBytes + 1)
        assertEquals(
            SyncPayloadValidationResult.Invalid(SyncValidationFailureReason.RowTooLarge),
            validator.validate(listOf(validApp(notes = oversizedNotes))),
        )

        // Multi-byte UTF-8 (2 bytes per char for 'é') exceeding byte cap even though char count < 256 KiB
        val twoByteOversized = "é".repeat(cap / 2 + 1)
        assertEquals(
            SyncPayloadValidationResult.Invalid(SyncValidationFailureReason.RowTooLarge),
            validator.validate(listOf(validApp(notes = twoByteOversized))),
        )

        // Oversized contact, phone number, document, meeting
        assertEquals(
            SyncPayloadValidationResult.Invalid(SyncValidationFailureReason.RowTooLarge),
            validator.validate(
                listOf(validApp(contacts = listOf(validContact(organisation = "x".repeat(cap + 1))))),
            ),
        )
        assertEquals(
            SyncPayloadValidationResult.Invalid(SyncValidationFailureReason.RowTooLarge),
            validator.validate(
                listOf(
                    validApp(
                        contacts = listOf(
                            validContact(phoneNumbers = listOf(validNumber(label = "x".repeat(cap + 1)))),
                        ),
                    ),
                ),
            ),
        )
        assertEquals(
            SyncPayloadValidationResult.Invalid(SyncValidationFailureReason.RowTooLarge),
            validator.validate(
                listOf(validApp(documents = listOf(SyncLinkedDocumentDto(UUID_DOC_1, "x".repeat(cap + 1), "job_ad")))),
            ),
        )
        assertEquals(
            SyncPayloadValidationResult.Invalid(SyncValidationFailureReason.RowTooLarge),
            validator.validate(
                listOf(validApp(meetings = listOf(SyncLinkedMeetingDto(UUID_MTG_1, "x".repeat(cap + 1), "2026-11-25")))),
            ),
        )

        // Failure enum carries zero payload strings
        for (reason in SyncValidationFailureReason.entries) {
            assertFalse(reason.toString().contains("x"))
        }
    }

    private fun validApp(
        applicationId: String = UUID_APP_1,
        roleTitle: String? = "Graduate Role",
        employer: String? = "Example Pty Ltd",
        appliedOn: String? = "2026-11-20",
        closesOn: String? = null,
        nextStepDue: String? = null,
        notes: String? = null,
        createdAt: String = "2026-11-20T09:15:00+11:00",
        updatedAt: String = "2026-11-20T09:15:00+11:00",
        contacts: List<SyncContactDto> = emptyList(),
        documents: List<SyncLinkedDocumentDto> = emptyList(),
        meetings: List<SyncLinkedMeetingDto> = emptyList(),
    ) = SyncApplicationDto(
        applicationId = applicationId,
        roleTitle = roleTitle,
        employer = employer,
        status = "Applied",
        appliedOn = appliedOn,
        closesOn = closesOn,
        nextStepDue = nextStepDue,
        notes = notes,
        createdAt = createdAt,
        updatedAt = updatedAt,
        contacts = contacts,
        documents = documents,
        meetings = meetings,
        prepCard = null,
    )

    private fun validContact(
        contactId: String = UUID_CONTACT_1,
        organisation: String? = null,
        phoneNumbers: List<SyncPhoneNumberDto> = emptyList(),
    ) = SyncContactDto(
        contactId = contactId,
        name = "Pat Placeholder",
        organisation = organisation,
        phoneNumbers = phoneNumbers,
    )

    private fun validNumber(
        phoneNumberId: String = UUID_NUM_1,
        label: String? = "mobile",
    ) = SyncPhoneNumberDto(
        phoneNumberId = phoneNumberId,
        e164 = TestData.MOBILE_1,
        label = label,
    )

    private object SyncPayloadValidatorTestHelper {
        fun baseAppUtf8Bytes(): Int {
            return UUID_APP_1.toByteArray().size +
                "Graduate Role".toByteArray().size +
                "Example Pty Ltd".toByteArray().size +
                ApplicationStatus.APPLIED.storedValue.toByteArray().size
        }
    }

    private companion object {
        const val UUID_APP_1 = "11111111-1111-4111-8111-111111111101"
        const val UUID_APP_2 = "11111111-1111-4111-8111-111111111102"
        const val UUID_CONTACT_1 = "22222222-2222-4222-8222-222222222201"
        const val UUID_CONTACT_2 = "22222222-2222-4222-8222-222222222202"
        const val UUID_NUM_1 = "33333333-3333-4333-8333-333333333301"
        const val UUID_NUM_2 = "33333333-3333-4333-8333-333333333302"
        const val UUID_NUM_3 = "33333333-3333-4333-8333-333333333303"
        const val UUID_DOC_1 = "44444444-4444-4444-8444-444444444401"
        const val UUID_DOC_2 = "44444444-4444-4444-8444-444444444402"
        const val UUID_MTG_1 = "55555555-5555-4555-8555-555555555501"
        const val UUID_MTG_2 = "55555555-5555-4555-8555-555555555502"
    }
}
