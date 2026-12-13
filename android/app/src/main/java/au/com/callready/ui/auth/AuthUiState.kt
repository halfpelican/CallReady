package au.com.callready.ui.auth

import au.com.callready.data.auth.SignOutReason
import au.com.callready.data.sync.SyncUiStatus
import java.time.Instant

/** Contract-accurate error state shown on the sign-in screen. */
sealed interface SignInUiError {
    data class Validation(
        val emailError: String? = null,
        val passwordError: String? = null,
        val deviceNameError: String? = null,
        val generalError: String? = null,
    ) : SignInUiError

    data object InvalidCredentials : SignInUiError
    data class AccountLocked(val retryAfterSeconds: Int?) : SignInUiError
    data object TooManyDevices : SignInUiError
    data class RateLimited(val retryAfterSeconds: Long?) : SignInUiError
    data object RedirectNotAllowed : SignInUiError
    data object TlsError : SignInUiError
    data object NetworkError : SignInUiError
    data object StorageError : SignInUiError
    data object ServerNotConfigured : SignInUiError
    data class UnexpectedServer(val statusCode: Int) : SignInUiError
}

/** Everything the sign-in and signed-in screens need to draw. Never carries raw tokens or passwords. */
sealed interface AuthUiState {
    data object Loading : AuthUiState

    data class SignedOut(
        val reason: SignOutReason?,
        val backendBaseUrl: String,
        val isServerUnconfigured: Boolean,
        val email: String,
        val deviceName: String,
        val isSubmitting: Boolean,
        val error: SignInUiError?,
        val unsentNoteCount: Int,
        val appVersionName: String,
    ) : AuthUiState

    data class SignedIn(
        val deviceName: String,
        val backendBaseUrl: String,
        val lastSyncedAt: Instant?,
        val unsentNoteCount: Int,
        val appVersionName: String,
        val isSigningOut: Boolean,
        val showSignOutConfirmation: Boolean,
        val syncStatus: SyncUiStatus = SyncUiStatus.Idle,
    ) : AuthUiState
}
