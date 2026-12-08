package au.com.callready.testing

import au.com.callready.data.demo.DemoIds
import au.com.callready.data.local.entity.ApplicationEntity
import au.com.callready.data.local.entity.ApplicationSource
import au.com.callready.data.local.entity.ApplicationStatus
import au.com.callready.data.local.entity.CallLogEntity
import au.com.callready.data.local.entity.CallType
import au.com.callready.data.local.entity.ContactEntity
import au.com.callready.data.local.entity.DocumentKind
import au.com.callready.data.local.entity.LinkedDocumentEntity
import au.com.callready.data.local.entity.LinkedMeetingEntity
import au.com.callready.data.local.entity.PhoneNumberEntity
import au.com.callready.data.local.entity.PrepCardEntity
import au.com.callready.data.local.entity.SyncStateEntity
import java.time.Instant
import java.time.LocalDate
import java.util.concurrent.atomic.AtomicInteger

/**
 * Synthetic test data only. Names are obviously fake, employers are "Example ... Pty Ltd", emails
 * are at example.com, and every phone number is an ACMA number reserved for fiction, in E.164.
 *
 * Ids stand in for the server's: text with no colon, so never a demo id (demo rows get `demo:`
 * ids). Each row made here without an explicit id gets a fresh one, and each application without
 * an explicit creation time is created one second after the one made before it, so "made later"
 * means "newer", as the server's creation time would say. Tests that depend on an order set the
 * ids and times they rely on.
 */
object TestData {

    // ACMA fictional mobile numbers (individually reserved).
    const val MOBILE_1 = "+61491570006"
    const val MOBILE_2 = "+61491570156"
    const val MOBILE_3 = "+61491570157"
    const val MOBILE_4 = "+61491570158"
    const val MOBILE_5 = "+61491570159"

    // ACMA fictional (02) 5550 block, used here only within +61255500100..+61255500199.
    const val LANDLINE_1 = "+61255500100"
    const val LANDLINE_2 = "+61255500101"

    /** A fiction number that no test saves, for lookup misses. */
    const val UNSAVED_NUMBER = "+61255500199"

    /** Every default creation time is after this. */
    val CREATED_FROM: Instant = Instant.parse("2026-11-01T00:00:00Z")

    private val sequence = AtomicInteger()

    /** A fresh id such as `contact-12`. */
    fun newId(kind: String): String = "$kind-${sequence.incrementAndGet()}"

    /** A creation time one second after the last one handed out. */
    fun nextCreatedAt(): Instant = CREATED_FROM.plusSeconds(sequence.incrementAndGet().toLong())

    fun application(
        roleTitle: String = "Demo Graduate Analyst",
        employer: String = "Example Health Pty Ltd",
        status: ApplicationStatus? = ApplicationStatus.APPLIED,
        appliedOn: LocalDate? = LocalDate.of(2026, 11, 4),
        isDemo: Boolean = false,
        id: String = if (isDemo) DemoIds.application(newId("test")) else newId("application"),
        createdAt: Instant = nextCreatedAt(),
    ): ApplicationEntity = ApplicationEntity(
        id = id,
        roleTitle = roleTitle,
        employer = employer,
        status = status,
        appliedOn = appliedOn,
        createdAt = createdAt,
        updatedAt = createdAt,
        isDemo = isDemo,
    )

    /** An application with every column set to a non-null, non-default value. */
    fun applicationWithEveryField(): ApplicationEntity = ApplicationEntity(
        id = "application-every-field",
        roleTitle = "Demo Digital Health Intern",
        employer = "Example University Pty Ltd",
        roleType = "Internship",
        source = ApplicationSource.LINKEDIN,
        sourceUrl = "https://jobs.example.com/listing/1234",
        status = ApplicationStatus.INTERVIEW,
        appliedOn = LocalDate.of(2026, 11, 4),
        closesOn = LocalDate.of(2026, 12, 1),
        nextStep = "Panel interview",
        nextStepDue = LocalDate.of(2026, 12, 8),
        resumeVersionLabel = "resume-v3-health",
        notes = "Synthetic note: mention the demo project.",
        createdAt = Instant.parse("2026-11-04T01:30:00.123Z"),
        updatedAt = Instant.parse("2026-11-06T22:10:05.456Z"),
        isDemo = true,
    )

    fun contact(
        applicationId: String,
        name: String = "Demo Recruiter",
        id: String = newId("contact"),
    ): ContactEntity = ContactEntity(id = id, applicationId = applicationId, name = name)

    fun phoneNumber(
        contactId: String,
        e164: String = MOBILE_1,
        label: String? = "mobile",
        id: String = newId("number"),
    ): PhoneNumberEntity = PhoneNumberEntity(id = id, contactId = contactId, e164 = e164, label = label)

    fun prepCard(applicationId: String): PrepCardEntity = PrepCardEntity(
        applicationId = applicationId,
        json = """{"summary":"Synthetic summary.","keyRequirements":["SQL"]}""",
        model = "demo-model-1",
        generatedAt = Instant.parse("2026-11-05T02:00:00Z"),
    )

    fun linkedDocument(
        applicationId: String,
        position: Int = 0,
        kind: DocumentKind = DocumentKind.JOB_AD,
        title: String = "Synthetic job ad",
        documentId: String = newId("document"),
    ): LinkedDocumentEntity = LinkedDocumentEntity(
        applicationId = applicationId,
        documentId = documentId,
        title = title,
        kind = kind,
        position = position,
    )

    fun linkedMeeting(
        applicationId: String,
        position: Int = 0,
        title: String = "Synthetic phone screen",
        meetingDate: LocalDate = LocalDate.of(2026, 11, 25),
        meetingId: String = newId("meeting"),
    ): LinkedMeetingEntity = LinkedMeetingEntity(
        applicationId = applicationId,
        meetingId = meetingId,
        title = title,
        meetingDate = meetingDate,
        position = position,
    )

    /** An outbox note. Each call makes a new note with a new random id. */
    fun callLog(
        applicationId: String = CallLogEntity.NO_APPLICATION,
        e164: String? = MOBILE_1,
        startedAt: Instant = Instant.parse("2026-11-10T23:15:00Z"),
        callType: CallType = CallType.SCREEN,
    ): CallLogEntity = CallLogEntity(
        applicationId = applicationId,
        e164 = e164,
        startedAt = startedAt,
        callType = callType,
    )

    fun syncState(at: Instant = Instant.parse("2026-11-30T21:00:00Z")): SyncStateEntity =
        SyncStateEntity(lastSucceededAt = at)
}
