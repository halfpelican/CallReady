package au.com.callready.ui.auth

import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.text.input.TextFieldState
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.hilt.lifecycle.viewmodel.compose.hiltViewModel
import androidx.lifecycle.compose.collectAsStateWithLifecycle

/** Stateful authentication root: obtains [AuthViewModel] from Hilt and routes by auth state. */
@Composable
fun AuthRootRoute(
    modifier: Modifier = Modifier,
    viewModel: AuthViewModel = hiltViewModel(),
) {
    val uiState by viewModel.uiState.collectAsStateWithLifecycle()
    AuthRootScreen(
        uiState = uiState,
        passwordState = viewModel.passwordState,
        onEmailChanged = viewModel::onEmailChanged,
        onDeviceNameChanged = viewModel::onDeviceNameChanged,
        onSignIn = viewModel::submitSignIn,
        onSyncNow = viewModel::syncNow,
        onRequestSignOut = viewModel::requestSignOutConfirmation,
        onDismissSignOutConfirmation = viewModel::dismissSignOutConfirmation,
        onConfirmSignOut = viewModel::confirmSignOut,
        modifier = modifier,
    )
}

/** Stateless authentication switcher: previewable and testable without Hilt. */
@Composable
fun AuthRootScreen(
    uiState: AuthUiState,
    passwordState: TextFieldState,
    onEmailChanged: (String) -> Unit,
    onDeviceNameChanged: (String) -> Unit,
    onSignIn: () -> Unit,
    onSyncNow: () -> Unit,
    onRequestSignOut: () -> Unit,
    onDismissSignOutConfirmation: () -> Unit,
    onConfirmSignOut: () -> Unit,
    modifier: Modifier = Modifier,
) {
    when (uiState) {
        AuthUiState.Loading -> Box(
            modifier = modifier.fillMaxSize(),
            contentAlignment = Alignment.Center,
        ) {
            CircularProgressIndicator()
        }
        is AuthUiState.SignedOut -> SignInScreen(
            uiState = uiState,
            passwordState = passwordState,
            onEmailChanged = onEmailChanged,
            onDeviceNameChanged = onDeviceNameChanged,
            onSignIn = onSignIn,
            modifier = modifier,
        )
        is AuthUiState.SignedIn -> SignedInScreen(
            uiState = uiState,
            onSyncNow = onSyncNow,
            onRequestSignOut = onRequestSignOut,
            onDismissSignOutConfirmation = onDismissSignOutConfirmation,
            onConfirmSignOut = onConfirmSignOut,
            modifier = modifier,
        )
    }
}
