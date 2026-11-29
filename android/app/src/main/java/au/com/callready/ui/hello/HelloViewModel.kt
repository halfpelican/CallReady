package au.com.callready.ui.hello

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import au.com.callready.data.appinfo.AppInfoRepository
import dagger.hilt.android.lifecycle.HiltViewModel
import javax.inject.Inject
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.flow.stateIn

@HiltViewModel
class HelloViewModel @Inject constructor(
    appInfoRepository: AppInfoRepository,
) : ViewModel() {

    /**
     * Starts as [HelloUiState.Loading], then follows the repository. Collection stops
     * 5 s after the last subscriber leaves, so a rotation does not restart the upstream.
     */
    val uiState: StateFlow<HelloUiState> = appInfoRepository.appInfo()
        .map<_, HelloUiState> { info -> HelloUiState.Ready(versionName = info.versionName) }
        .stateIn(
            scope = viewModelScope,
            started = SharingStarted.WhileSubscribed(stopTimeoutMillis = 5_000),
            initialValue = HelloUiState.Loading,
        )
}
