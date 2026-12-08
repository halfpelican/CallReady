package au.com.callready.data.remote

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.JsonElement

/**
 * Sync application DTO matching `GET /api/sync` in `backend/docs/api-contract.md` lines 3203-3249.
 *
 * Blank text fields are transmitted as `null`, never `""`, including fields required on web forms
 * if an out-of-band server write left them empty.
 */
@Serializable
data class SyncApplicationDto(
    @SerialName("application_id")
    val applicationId: String,
    @SerialName("role_title")
    val roleTitle: String? = null,
    val employer: String? = null,
    @SerialName("role_type")
    val roleType: String? = null,
    val source: String? = null,
    @SerialName("source_url")
    val sourceUrl: String? = null,
    val status: String? = null,
    @SerialName("applied_on")
    val appliedOn: String? = null,
    @SerialName("closes_on")
    val closesOn: String? = null,
    @SerialName("next_step")
    val nextStep: String? = null,
    @SerialName("next_step_due")
    val nextStepDue: String? = null,
    @SerialName("resume_version_label")
    val resumeVersionLabel: String? = null,
    val notes: String? = null,
    @SerialName("created_at")
    val createdAt: String,
    @SerialName("updated_at")
    val updatedAt: String,
    val contacts: List<SyncContactDto>,
    val documents: List<SyncLinkedDocumentDto>,
    val meetings: List<SyncLinkedMeetingDto>,
    @SerialName("prep_card")
    val prepCard: JsonElement? = null,
) {
    override fun toString(): String = "SyncApplicationDto(applicationId=$applicationId)"
}

/** Contact nested in [SyncApplicationDto]. */
@Serializable
data class SyncContactDto(
    @SerialName("contact_id")
    val contactId: String,
    val name: String? = null,
    val organisation: String? = null,
    val role: String? = null,
    val email: String? = null,
    @SerialName("phone_numbers")
    val phoneNumbers: List<SyncPhoneNumberDto>,
) {
    override fun toString(): String = "SyncContactDto(contactId=$contactId)"
}

/** E.164 phone number nested in [SyncContactDto]. */
@Serializable
data class SyncPhoneNumberDto(
    @SerialName("phone_number_id")
    val phoneNumberId: String,
    val e164: String? = null,
    val label: String? = null,
) {
    override fun toString(): String = "SyncPhoneNumberDto(phoneNumberId=$phoneNumberId)"
}

/** Linked document title nested in [SyncApplicationDto]. */
@Serializable
data class SyncLinkedDocumentDto(
    @SerialName("document_id")
    val documentId: String,
    val title: String? = null,
    val kind: String? = null,
) {
    override fun toString(): String = "SyncLinkedDocumentDto(documentId=$documentId)"
}

/** Linked meeting title nested in [SyncApplicationDto]. */
@Serializable
data class SyncLinkedMeetingDto(
    @SerialName("meeting_id")
    val meetingId: String,
    val title: String? = null,
    @SerialName("meeting_date")
    val meetingDate: String,
) {
    override fun toString(): String = "SyncLinkedMeetingDto(meetingId=$meetingId)"
}
