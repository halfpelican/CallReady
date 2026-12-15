package au.com.callready.ui.applications

import au.com.callready.data.local.entity.ApplicationEntity
import au.com.callready.data.local.entity.ApplicationStatus

/** Filter options for the read-only applications list (CR-01, C-12). */
sealed interface ApplicationFilter {
    data object All : ApplicationFilter
    data object Live : ApplicationFilter
    data class ByStatus(val status: ApplicationStatus) : ApplicationFilter

    fun matches(application: ApplicationEntity): Boolean = when (this) {
        All -> true
        // Unknown (null) statuses are never live per C-12 (S4-1 ruling).
        Live -> application.status?.isLive == true
        is ByStatus -> application.status == status
    }
}
