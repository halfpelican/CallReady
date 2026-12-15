package au.com.callready.ui.applications

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import au.com.callready.data.applications.ApplicationDetail
import au.com.callready.data.applications.ApplicationRepository
import au.com.callready.data.auth.AuthRepository
import au.com.callready.data.auth.AuthState
import dagger.hilt.android.lifecycle.HiltViewModel
import javax.inject.Inject
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.flatMapLatest
import kotlinx.coroutines.flow.flowOf
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.flow.onStart
import kotlinx.coroutines.flow.stateIn

/** ViewModel for the read-only application detail screen (CR-01). */
@HiltViewModel
class ApplicationDetailViewModel @Inject constructor(
    private val applicationRepository: ApplicationRepository,
    authRepository: AuthRepository,
) : ViewModel() {

    private val selectedId = MutableStateFlow<String?>(null)

    @OptIn(ExperimentalCoroutinesApi::class)
    val uiState: StateFlow<ApplicationDetailUiState> = authRepository.authState
        .map { (it as? AuthState.SignedIn)?.deviceId }
        .distinctUntilChanged()
        .flatMapLatest { signedInDeviceId ->
            if (signedInDeviceId == null) {
                selectedId.value = null
                flowOf(ApplicationDetailUiState.Loading)
            } else {
                selectedId.flatMapLatest { id ->
                    if (id == null) {
                        flowOf(ApplicationDetailUiState.Loading)
                    } else {
                        applicationRepository.observeApplicationDetail(id)
                            .map<ApplicationDetail?, ApplicationDetailUiState> { detail ->
                                if (detail == null) {
                                    ApplicationDetailUiState.NotFound
                                } else {
                                    ApplicationDetailUiState.Loaded(detail)
                                }
                            }
                            .onStart { emit(ApplicationDetailUiState.Loading) }
                    }
                }
            }
        }
        .stateIn(
            scope = viewModelScope,
            started = SharingStarted.Eagerly,
            initialValue = ApplicationDetailUiState.Loading,
        )

    fun loadApplication(applicationId: String) {
        selectedId.value = applicationId
    }

    fun clearSelection() {
        selectedId.value = null
    }
}
