package au.com.callready.data.local.model

import androidx.room3.Embedded
import au.com.callready.data.local.entity.ApplicationEntity
import au.com.callready.data.local.entity.ContactEntity

/**
 * One row of the incoming-call lookup: a contact whose phone number matched, together with the
 * application that contact belongs to (including its status).
 *
 * Both halves come from a single JOIN query. The contact's columns are aliased with the
 * [CONTACT_PREFIX] so that `contact.id` and `application.id` do not collide in the result set.
 */
data class ContactWithApplication(
    @Embedded(prefix = CONTACT_PREFIX)
    val contact: ContactEntity,
    @Embedded
    val application: ApplicationEntity,
) {
    companion object {
        const val CONTACT_PREFIX: String = "contact_"
    }
}
