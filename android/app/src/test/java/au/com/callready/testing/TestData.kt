package au.com.callready.testing

import au.com.callready.data.local.entity.ApplicationEntity
import au.com.callready.data.local.entity.ApplicationSource
import au.com.callready.data.local.entity.ApplicationStatus
import au.com.callready.data.local.entity.CallLogEntity
import au.com.callready.data.local.entity.CallType
import au.com.callready.data.local.entity.ContactEntity
import au.com.callready.data.local.entity.MatchScoreEntity
import au.com.callready.data.local.entity.PhoneNumberEntity
import au.com.callready.data.local.entity.PrepCardEntity
import au.com.callready.data.local.entity.SnapshotEntity
import java.time.Instant
import java.time.LocalDate

/**
 * Synthetic test data only. Names are obviously fake, employers are "Example ... Pty Ltd", emails
 * are at example.com, and every phone number is an ACMA number reserved for fiction, in E.164.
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

    fun application(
        roleTitle: String = "Demo Graduate Analyst",
        employer: String = "Example Health Pty Ltd",
        status: ApplicationStatus = ApplicationStatus.APPLIED,
        appliedOn: LocalDate? = LocalDate.of(2026, 11, 4),
        isDemo: Boolean = false,
    ): ApplicationEntity = ApplicationEntity(
        roleTitle = roleTitle,
        employer = employer,
        status = status,
        appliedOn = appliedOn,
        isDemo = isDemo,
    )

    /** An application with every column set to a non-null, non-default value. */
    fun applicationWithEveryField(): ApplicationEntity = ApplicationEntity(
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
        isDemo = true,
    )

    fun contact(
        applicationId: Long,
        name: String = "Demo Recruiter",
    ): ContactEntity = ContactEntity(applicationId = applicationId, name = name)

    fun phoneNumber(
        contactId: Long,
        e164: String = MOBILE_1,
        label: String? = "mobile",
    ): PhoneNumberEntity = PhoneNumberEntity(contactId = contactId, e164 = e164, label = label)

    fun snapshot(applicationId: Long): SnapshotEntity = SnapshotEntity(
        applicationId = applicationId,
        adText = "Synthetic job ad text for a demo role.",
        resumePath = "snapshots/$applicationId/resume.txt",
        coverLetterPath = "snapshots/$applicationId/cover-letter.txt",
        capturedAt = Instant.parse("2026-11-04T01:30:00Z"),
    )

    fun prepCard(applicationId: Long): PrepCardEntity = PrepCardEntity(
        applicationId = applicationId,
        json = """{"summary":"Synthetic summary.","keyRequirements":["SQL"]}""",
        model = "demo-model-1",
        generatedAt = Instant.parse("2026-11-05T02:00:00Z"),
    )

    fun matchScore(applicationId: Long): MatchScoreEntity = MatchScoreEntity(
        applicationId = applicationId,
        score = 72,
        matchedSkills = listOf("SQL", "Python"),
        missingSkills = listOf("FHIR"),
        method = "tfidf-v1",
        computedAt = Instant.parse("2026-11-05T02:05:00Z"),
    )

    fun callLog(
        applicationId: Long?,
        e164: String? = MOBILE_1,
        startedAt: Instant = Instant.parse("2026-11-10T23:15:00Z"),
        callType: CallType = CallType.SCREEN,
    ): CallLogEntity = CallLogEntity(
        applicationId = applicationId,
        e164 = e164,
        startedAt = startedAt,
        callType = callType,
    )
}
