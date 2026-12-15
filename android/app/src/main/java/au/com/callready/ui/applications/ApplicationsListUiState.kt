package au.com.callready.ui.applications

import au.com.callready.data.local.entity.ApplicationEntity
import java.time.Instant

/** Why the applications list currently has nothing to show. */
enum class ApplicationsEmptyReason {
    NEVER_SYNCED,
    SYNCED_EMPTY,
    NO_FILTER_MATCH,
}

/** UI state for the read-only applications list screen (CR-01). */
data class ApplicationsListUiState(
    val isLoading: Boolean = true,
    val selectedFilter: ApplicationFilter = ApplicationFilter.All,
    val applications: List<ApplicationEntity> = emptyList(),
    val totalCachedCount: Int = 0,
    val liveCount: Int = 0,
    val lastSyncedAt: Instant? = null,
    val emptyReason: ApplicationsEmptyReason? = null,
) {
    override fun toString(): String =
        "ApplicationsListUiState(isLoading=$isLoading, selectedFilter=$selectedFilter, " +
            "visibleCount=${applications.size}, totalCachedCount=$totalCachedCount, " +
            "liveCount=$liveCount, hasLastSynced=${lastSyncedAt != null}, emptyReason=$emptyReason)"
}
