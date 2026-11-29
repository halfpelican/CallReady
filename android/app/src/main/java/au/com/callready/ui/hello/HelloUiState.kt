package au.com.callready.ui.hello

/** Everything the hello screen needs to draw itself. */
sealed interface HelloUiState {
    data object Loading : HelloUiState
    data class Ready(val versionName: String) : HelloUiState
}
