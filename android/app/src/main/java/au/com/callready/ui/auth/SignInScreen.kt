package au.com.callready.ui.auth

import android.app.Activity
import android.content.Context
import android.content.ContextWrapper
import android.view.WindowManager
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.text.input.TextFieldState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.SecureTextField
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.ui.Modifier
import androidx.compose.ui.autofill.ContentType
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.pluralStringResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.contentType
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.tooling.preview.Preview
import androidx.compose.ui.unit.dp
import au.com.callready.R
import au.com.callready.data.auth.SignOutReason
import au.com.callready.ui.theme.CallReadyTheme

/**
 * Device sign-in screen (CR-06, SPEC section 8, C-24).
 *
 * Sets `FLAG_SECURE` on the hosting Activity window while composed so screenshots and non-secure
 * displays cannot capture the sign-in screen, and clears it as soon as the screen leaves.
 */
@Composable
fun SignInScreen(
    uiState: AuthUiState.SignedOut,
    passwordState: TextFieldState,
    onEmailChanged: (String) -> Unit,
    onDeviceNameChanged: (String) -> Unit,
    onSignIn: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val context = LocalContext.current
    DisposableEffect(context) {
        val window = context.findActivity()?.window
        window?.addFlags(WindowManager.LayoutParams.FLAG_SECURE)
        onDispose {
            window?.clearFlags(WindowManager.LayoutParams.FLAG_SECURE)
        }
    }

    val validationError = uiState.error as? SignInUiError.Validation
    val bannerErrorMessage = signInBannerErrorText(uiState.error)
    val canSubmit = !uiState.isSubmitting &&
        !uiState.isServerUnconfigured &&
        uiState.email.isNotBlank() &&
        passwordState.text.isNotEmpty() &&
        uiState.deviceName.isNotBlank()

    Column(
        modifier = modifier
            .fillMaxSize()
            .verticalScroll(rememberScrollState())
            .padding(24.dp),
        verticalArrangement = Arrangement.spacedBy(16.dp),
    ) {
        Text(
            text = stringResource(R.string.app_name),
            style = MaterialTheme.typography.headlineMedium,
        )
        Text(
            text = stringResource(R.string.auth_sign_in_title),
            style = MaterialTheme.typography.titleMedium,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )

        uiState.reason?.let { reason ->
            InfoBannerCard(
                text = when (reason) {
                    SignOutReason.TokenRejected -> stringResource(R.string.auth_reason_token_rejected)
                    SignOutReason.UnreadableToken -> stringResource(R.string.auth_reason_unreadable_token)
                    SignOutReason.SignedOutByUser -> stringResource(R.string.auth_reason_signed_out_by_user)
                },
                isWarning = reason != SignOutReason.SignedOutByUser,
            )
        }

        if (uiState.unsentNoteCount > 0) {
            InfoBannerCard(
                text = pluralStringResource(
                    R.plurals.auth_unsent_notes_banner,
                    uiState.unsentNoteCount,
                    uiState.unsentNoteCount,
                ),
                isWarning = false,
            )
        }

        Card(
            modifier = Modifier.fillMaxWidth(),
            colors = CardDefaults.cardColors(
                containerColor = if (uiState.isServerUnconfigured) {
                    MaterialTheme.colorScheme.errorContainer
                } else {
                    MaterialTheme.colorScheme.surfaceVariant
                },
            ),
        ) {
            Column(
                modifier = Modifier.padding(16.dp),
                verticalArrangement = Arrangement.spacedBy(4.dp),
            ) {
                Text(
                    text = stringResource(R.string.auth_server_label),
                    style = MaterialTheme.typography.labelMedium,
                )
                Text(
                    text = uiState.backendBaseUrl,
                    style = MaterialTheme.typography.bodyMedium,
                )
                if (uiState.isServerUnconfigured) {
                    Text(
                        text = stringResource(R.string.auth_server_unconfigured_notice),
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onErrorContainer,
                    )
                }
            }
        }

        if (bannerErrorMessage != null) {
            Card(
                modifier = Modifier.fillMaxWidth(),
                colors = CardDefaults.cardColors(
                    containerColor = MaterialTheme.colorScheme.errorContainer,
                ),
            ) {
                Text(
                    text = bannerErrorMessage,
                    modifier = Modifier.padding(16.dp),
                    style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.onErrorContainer,
                )
            }
        }

        OutlinedTextField(
            value = uiState.email,
            onValueChange = onEmailChanged,
            modifier = Modifier
                .fillMaxWidth()
                .semantics {
                    contentType = ContentType.EmailAddress + ContentType.Username
                },
            enabled = !uiState.isSubmitting,
            label = { Text(stringResource(R.string.auth_email_label)) },
            singleLine = true,
            isError = validationError?.emailError != null,
            supportingText = validationError?.emailError?.let { msg -> { Text(msg) } },
            keyboardOptions = KeyboardOptions(
                keyboardType = KeyboardType.Email,
                autoCorrectEnabled = false,
                imeAction = ImeAction.Next,
            ),
        )

        SecureTextField(
            state = passwordState,
            modifier = Modifier
                .fillMaxWidth()
                .semantics {
                    contentType = ContentType.Password
                },
            enabled = !uiState.isSubmitting,
            label = { Text(stringResource(R.string.auth_password_label)) },
            isError = validationError?.passwordError != null,
            supportingText = validationError?.passwordError?.let { msg -> { Text(msg) } },
            keyboardOptions = KeyboardOptions(
                autoCorrectEnabled = false,
                keyboardType = KeyboardType.Password,
                imeAction = ImeAction.Next,
            ),
        )

        OutlinedTextField(
            value = uiState.deviceName,
            onValueChange = onDeviceNameChanged,
            modifier = Modifier.fillMaxWidth(),
            enabled = !uiState.isSubmitting,
            label = { Text(stringResource(R.string.auth_device_name_label)) },
            singleLine = true,
            isError = validationError?.deviceNameError != null,
            supportingText = validationError?.deviceNameError?.let { msg -> { Text(msg) } },
            keyboardOptions = KeyboardOptions(imeAction = ImeAction.Done),
            keyboardActions = KeyboardActions(onDone = { if (canSubmit) onSignIn() }),
        )

        Button(
            onClick = onSignIn,
            modifier = Modifier.fillMaxWidth(),
            enabled = canSubmit,
        ) {
            if (uiState.isSubmitting) {
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    CircularProgressIndicator(
                        modifier = Modifier.size(18.dp),
                        strokeWidth = 2.dp,
                    )
                    Text(stringResource(R.string.auth_signing_in))
                }
            } else {
                Text(stringResource(R.string.auth_sign_in_button))
            }
        }

        Card(
            modifier = Modifier.fillMaxWidth(),
            colors = CardDefaults.cardColors(
                containerColor = MaterialTheme.colorScheme.surfaceContainerLow,
            ),
        ) {
            Column(
                modifier = Modifier.padding(16.dp),
                verticalArrangement = Arrangement.spacedBy(6.dp),
            ) {
                Text(
                    text = stringResource(R.string.auth_privacy_heading),
                    style = MaterialTheme.typography.labelLarge,
                )
                Text(
                    text = stringResource(R.string.auth_privacy_notice),
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
        }

        Spacer(Modifier.height(4.dp))
        Text(
            text = stringResource(R.string.auth_app_version, uiState.appVersionName),
            style = MaterialTheme.typography.labelMedium,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
    }
}

@Composable
private fun InfoBannerCard(
    text: String,
    isWarning: Boolean,
) {
    Card(
        modifier = Modifier.fillMaxWidth(),
        colors = CardDefaults.cardColors(
            containerColor = if (isWarning) {
                MaterialTheme.colorScheme.secondaryContainer
            } else {
                MaterialTheme.colorScheme.surfaceContainerHigh
            },
        ),
    ) {
        Text(
            text = text,
            modifier = Modifier.padding(16.dp),
            style = MaterialTheme.typography.bodyMedium,
            color = if (isWarning) {
                MaterialTheme.colorScheme.onSecondaryContainer
            } else {
                MaterialTheme.colorScheme.onSurface
            },
        )
    }
}

@Composable
private fun signInBannerErrorText(error: SignInUiError?): String? = when (error) {
    null -> null
    is SignInUiError.Validation -> error.generalError
    SignInUiError.InvalidCredentials -> stringResource(R.string.auth_error_invalid_credentials)
    is SignInUiError.AccountLocked -> if (error.retryAfterSeconds != null && error.retryAfterSeconds > 0) {
        pluralStringResource(
            R.plurals.auth_error_account_locked_with_retry,
            error.retryAfterSeconds,
            error.retryAfterSeconds,
        )
    } else {
        stringResource(R.string.auth_error_account_locked)
    }
    SignInUiError.TooManyDevices -> stringResource(R.string.auth_error_too_many_devices)
    is SignInUiError.RateLimited -> if (error.retryAfterSeconds != null && error.retryAfterSeconds > 0L) {
        val clampedSeconds = error.retryAfterSeconds.coerceAtMost(Int.MAX_VALUE.toLong()).toInt()
        pluralStringResource(
            R.plurals.auth_error_rate_limited_with_retry,
            clampedSeconds,
            error.retryAfterSeconds,
        )
    } else {
        stringResource(R.string.auth_error_rate_limited)
    }
    SignInUiError.RedirectNotAllowed -> stringResource(R.string.auth_error_redirect_not_allowed)
    SignInUiError.TlsError -> stringResource(R.string.auth_error_tls)
    SignInUiError.NetworkError -> stringResource(R.string.auth_error_network)
    SignInUiError.StorageError -> stringResource(R.string.auth_error_storage)
    SignInUiError.ServerNotConfigured -> stringResource(R.string.auth_error_server_not_configured)
    is SignInUiError.UnexpectedServer -> stringResource(
        R.string.auth_error_unexpected_server,
        error.statusCode,
    )
}

private tailrec fun Context.findActivity(): Activity? = when (this) {
    is Activity -> this
    is ContextWrapper -> baseContext.findActivity()
    else -> null
}

@Preview(showBackground = true)
@Composable
private fun SignInScreenPreview() {
    CallReadyTheme {
        SignInScreen(
            uiState = AuthUiState.SignedOut(
                reason = SignOutReason.TokenRejected,
                backendBaseUrl = "https://example.com/",
                isServerUnconfigured = false,
                email = "applicant@example.com",
                deviceName = "Pixel 8",
                isSubmitting = false,
                error = null,
                unsentNoteCount = 2,
                appVersionName = "1.0",
            ),
            passwordState = TextFieldState(),
            onEmailChanged = {},
            onDeviceNameChanged = {},
            onSignIn = {},
        )
    }
}
