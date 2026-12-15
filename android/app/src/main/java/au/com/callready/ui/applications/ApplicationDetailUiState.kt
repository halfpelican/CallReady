package au.com.callready.ui.applications

import au.com.callready.data.applications.ApplicationDetail

/** UI state for the read-only application detail screen (CR-01). */
sealed interface ApplicationDetailUiState {
    data object Loading : ApplicationDetailUiState
    data object NotFound : ApplicationDetailUiState
    data class Loaded(val detail: ApplicationDetail) : ApplicationDetailUiState {
        override fun toString(): String = "Loaded(applicationId=${detail.application.id})"
    }
}
