package au.com.callready.data.applications

import au.com.callready.data.local.entity.ApplicationEntity
import au.com.callready.data.local.entity.LinkedDocumentEntity
import au.com.callready.data.local.entity.LinkedMeetingEntity
import au.com.callready.data.local.model.ContactWithPhoneNumbers

/**
 * Read-only detail view of a single cached application together with its contacts (and numbers),
 * linked document titles, and linked meeting titles/dates (CR-01, CR-02, C-12).
 */
data class ApplicationDetail(
    val application: ApplicationEntity,
    val contacts: List<ContactWithPhoneNumbers>,
    val linkedDocuments: List<LinkedDocumentEntity>,
    val linkedMeetings: List<LinkedMeetingEntity>,
) {
    override fun toString(): String = "ApplicationDetail(applicationId=${application.id})"
}
