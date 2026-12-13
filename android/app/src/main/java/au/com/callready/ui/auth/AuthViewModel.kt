package au.com.callready.ui.auth

import androidx.compose.foundation.text.input.TextFieldState
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import au.com.callready.data.appinfo.AppInfoRepository
import au.com.callready.data.auth.AuthRepository
import au.com.callready.data.auth.AuthState
import au.com.callready.data.auth.DefaultAuthRepository
import au.com.callready.data.auth.SignInResult
import au.com.callready.data.sync.SyncCoordinator
import au.com.callready.di.BackendBaseUrl
import dagger.hilt.android.lifecycle.HiltViewModel
import java.net.URI
import javax.inject.Inject
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.stateIn
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch

/**
 * ViewModel for device sign-in and signed-in session controls (CR-06, S4-2).
 *
 * [passwordState] lives on the ViewModel rather than `rememberTextFieldState()` so the password is
 * never written to `savedInstanceState` (C-24 finding 7), and it is cleared after every sign-in
 * attempt and in [onCleared].
 */
@HiltViewModel
class AuthViewModel @Inject constructor(
    private val authRepository: AuthRepository,
    private val syncCoordinator: SyncCoordinator,
    appInfoRepository: AppInfoRepository,
    private val deviceNameProvider: DeviceNameProvider,
    @param:BackendBaseUrl private val backendBaseUrl: String,
) : ViewModel() {

    private data class FormState(
        val email: String = "",
        val deviceName: String,
        val isSubmitting: Boolean = false,
        val error: SignInUiError? = null,
        val isSigningOut: Boolean = false,
        val showSignOutConfirmation: Boolean = false,
    )

    val passwordState: TextFieldState = TextFieldState()

    private val formState = MutableStateFlow(
        FormState(deviceName = deviceNameProvider.defaultDeviceName()),
    )

    private val isServerUnconfigured: Boolean = runCatching {
        URI(backendBaseUrl).host.equals(DefaultAuthRepository.UNCONFIGURED_HOST, ignoreCase = true)
    }.getOrDefault(false)

    private val sessionFacts = combine(
        authRepository.authState,
        authRepository.observeUnsentNoteCount(),
        authRepository.observeLastSyncedAt(),
    ) { auth, unsentNotes, lastSyncedAt ->
        Triple(auth, unsentNotes, lastSyncedAt)
    }

    val uiState: StateFlow<AuthUiState> = combine(
        sessionFacts,
        appInfoRepository.appInfo(),
        formState,
        syncCoordinator.syncUiStatus,
    ) { (auth, unsentNotes, lastSyncedAt), appInfo, form, syncStatus ->
        when (auth) {
            AuthState.Loading -> AuthUiState.Loading
            is AuthState.SignedOut -> AuthUiState.SignedOut(
                reason = auth.reason,
                backendBaseUrl = backendBaseUrl,
                isServerUnconfigured = isServerUnconfigured,
                email = form.email,
                deviceName = form.deviceName,
                isSubmitting = form.isSubmitting,
                error = form.error,
                unsentNoteCount = unsentNotes,
                appVersionName = appInfo.versionName,
            )
            is AuthState.SignedIn -> AuthUiState.SignedIn(
                deviceName = auth.deviceName,
                backendBaseUrl = backendBaseUrl,
                lastSyncedAt = lastSyncedAt,
                unsentNoteCount = unsentNotes,
                appVersionName = appInfo.versionName,
                isSigningOut = form.isSigningOut,
                showSignOutConfirmation = form.showSignOutConfirmation,
                syncStatus = syncStatus,
            )
        }
    }.stateIn(
        scope = viewModelScope,
        started = SharingStarted.WhileSubscribed(stopTimeoutMillis = 5_000),
        initialValue = AuthUiState.Loading,
    )

    init {
        viewModelScope.launch {
            authRepository.refreshFromStorage()
        }
    }

    fun onEmailChanged(email: String) {
        formState.update { it.copy(email = email, error = null) }
    }

    fun onDeviceNameChanged(deviceName: String) {
        formState.update { it.copy(deviceName = deviceName, error = null) }
    }

    fun submitSignIn() {
        val snapshot = formState.value
        if (snapshot.isSubmitting) return

        viewModelScope.launch {
            formState.update { it.copy(isSubmitting = true, error = null) }
            try {
                val password = passwordState.text.toString()
                val result = authRepository.signIn(
                    email = snapshot.email,
                    password = password,
                    deviceName = snapshot.deviceName,
                )
                formState.update {
                    it.copy(
                        isSubmitting = false,
                        error = mapSignInResultToError(result),
                    )
                }
                if (result is SignInResult.Success) {
                    viewModelScope.launch {
                        syncCoordinator.onSignedIn()
                    }
                }
            } finally {
                clearPassword()
            }
        }
    }

    fun syncNow() {
        viewModelScope.launch {
            syncCoordinator.requestManualSync()
        }
    }

    fun requestSignOutConfirmation() {
        formState.update { it.copy(showSignOutConfirmation = true) }
    }

    fun dismissSignOutConfirmation() {
        formState.update { it.copy(showSignOutConfirmation = false) }
    }

    fun confirmSignOut() {
        if (formState.value.isSigningOut) return
        viewModelScope.launch {
            formState.update { it.copy(showSignOutConfirmation = false, isSigningOut = true) }
            try {
                authRepository.signOut()
            } finally {
                formState.update {
                    it.copy(
                        email = "",
                        deviceName = deviceNameProvider.defaultDeviceName(),
                        isSigningOut = false,
                        error = null,
                    )
                }
            }
        }
    }

    private fun mapSignInResultToError(result: SignInResult): SignInUiError? = when (result) {
        is SignInResult.Success -> null
        is SignInResult.ValidationError -> SignInUiError.Validation(
            emailError = result.emailErrors.firstOrNull(),
            passwordError = result.passwordErrors.firstOrNull(),
            deviceNameError = result.deviceNameErrors.firstOrNull(),
            generalError = result.generalError,
        )
        SignInResult.InvalidCredentials -> SignInUiError.InvalidCredentials
        is SignInResult.AccountLocked -> SignInUiError.AccountLocked(result.retryAfterSeconds)
        SignInResult.TooManyDevices -> SignInUiError.TooManyDevices
        is SignInResult.RateLimited -> SignInUiError.RateLimited(result.retryAfterSeconds)
        SignInResult.RedirectNotAllowed -> SignInUiError.RedirectNotAllowed
        SignInResult.TlsError -> SignInUiError.TlsError
        SignInResult.NetworkError -> SignInUiError.NetworkError
        SignInResult.StorageError -> SignInUiError.StorageError
        SignInResult.ServerNotConfigured -> SignInUiError.ServerNotConfigured
        is SignInResult.UnexpectedServerError -> SignInUiError.UnexpectedServer(result.statusCode)
    }

    private fun clearPassword() {
        passwordState.edit { replace(0, length, "") }
    }

    override fun onCleared() {
        clearPassword()
    }
}
