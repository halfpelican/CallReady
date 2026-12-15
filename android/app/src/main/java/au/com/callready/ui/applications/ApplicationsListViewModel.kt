package au.com.callready.ui.applications

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import au.com.callready.data.applications.ApplicationRepository
import au.com.callready.data.auth.AuthRepository
import au.com.callready.data.auth.AuthState
import dagger.hilt.android.lifecycle.HiltViewModel
import javax.inject.Inject
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.flatMapLatest
import kotlinx.coroutines.flow.flowOf
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.flow.onStart
import kotlinx.coroutines.flow.stateIn

/** ViewModel for the read-only applications list screen (CR-01, C-12). */
@HiltViewModel
class ApplicationsListViewModel @Inject constructor(
    private val applicationRepository: ApplicationRepository,
    authRepository: AuthRepository,
) : ViewModel() {

    private val selectedFilter = MutableStateFlow<ApplicationFilter>(ApplicationFilter.All)

    @OptIn(ExperimentalCoroutinesApi::class)
    val uiState: StateFlow<ApplicationsListUiState> = authRepository.authState
        .map { (it as? AuthState.SignedIn)?.deviceId }
        .distinctUntilChanged()
        .flatMapLatest { signedInDeviceId ->
            selectedFilter.value = ApplicationFilter.All
            if (signedInDeviceId == null) {
                flowOf(ApplicationsListUiState(isLoading = true))
            } else {
                combine(
                    applicationRepository.observeAllApplications(),
                    applicationRepository.observeLastSyncedAt(),
                    selectedFilter,
                ) { allApplications, lastSyncedAt, filter ->
                    // Preserve DAO order (MOST_RECENT_FIRST) without client-side re-sorting.
                    val filtered = allApplications.filter { filter.matches(it) }
                    val emptyReason = when {
                        filtered.isNotEmpty() -> null
                        allApplications.isEmpty() && lastSyncedAt == null -> ApplicationsEmptyReason.NEVER_SYNCED
                        allApplications.isEmpty() -> ApplicationsEmptyReason.SYNCED_EMPTY
                        else -> ApplicationsEmptyReason.NO_FILTER_MATCH
                    }
                    ApplicationsListUiState(
                        isLoading = false,
                        selectedFilter = filter,
                        applications = filtered,
                        totalCachedCount = allApplications.size,
                        liveCount = allApplications.count { it.status?.isLive == true },
                        lastSyncedAt = lastSyncedAt,
                        emptyReason = emptyReason,
                    )
                }.onStart { emit(ApplicationsListUiState(isLoading = true)) }
            }
        }
        .stateIn(
            scope = viewModelScope,
            started = SharingStarted.Eagerly,
            initialValue = ApplicationsListUiState(isLoading = true),
        )

    fun selectFilter(filter: ApplicationFilter) {
        selectedFilter.value = filter
    }

    /** Switches directly to live applications (used by Stage 5 alert deep links). */
    fun showLiveApplications() {
        selectedFilter.value = ApplicationFilter.Live
    }
}
