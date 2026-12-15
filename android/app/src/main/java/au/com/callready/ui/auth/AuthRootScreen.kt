package au.com.callready.ui.auth

import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.text.input.TextFieldState
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Scaffold
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.saveable.rememberSaveableStateHolder
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.hilt.lifecycle.viewmodel.compose.hiltViewModel
import androidx.lifecycle.compose.collectAsStateWithLifecycle

private const val SIGNED_IN_SAVEABLE_KEY = "signed_in_shell"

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
    AuthRootScreen(
        uiState = uiState,
        passwordState = passwordState,
        onEmailChanged = onEmailChanged,
        onDeviceNameChanged = onDeviceNameChanged,
        onSignIn = onSignIn,
        signedInContent = { signedInState, contentModifier ->
            SignedInShell(
                uiState = signedInState,
                onSyncNow = onSyncNow,
                onRequestSignOut = onRequestSignOut,
                onDismissSignOutConfirmation = onDismissSignOutConfirmation,
                onConfirmSignOut = onConfirmSignOut,
                modifier = contentModifier,
            )
        },
        modifier = modifier,
    )
}

/** Slot-injectable authentication switcher for Robolectric shell and sign-out testing. */
@Composable
fun AuthRootScreen(
    uiState: AuthUiState,
    passwordState: TextFieldState,
    onEmailChanged: (String) -> Unit,
    onDeviceNameChanged: (String) -> Unit,
    onSignIn: () -> Unit,
    signedInContent: @Composable (AuthUiState.SignedIn, Modifier) -> Unit,
    modifier: Modifier = Modifier,
) {
    val saveableStateHolder = rememberSaveableStateHolder()
    LaunchedEffect(uiState is AuthUiState.SignedOut) {
        if (uiState is AuthUiState.SignedOut) {
            saveableStateHolder.removeState(SIGNED_IN_SAVEABLE_KEY)
        }
    }

    when (uiState) {
        AuthUiState.Loading -> Scaffold(modifier = modifier.fillMaxSize()) { innerPadding ->
            Box(
                modifier = Modifier
                    .fillMaxSize()
                    .padding(innerPadding),
                contentAlignment = Alignment.Center,
            ) {
                CircularProgressIndicator()
            }
        }
        is AuthUiState.SignedOut -> Scaffold(modifier = modifier.fillMaxSize()) { innerPadding ->
            SignInScreen(
                uiState = uiState,
                passwordState = passwordState,
                onEmailChanged = onEmailChanged,
                onDeviceNameChanged = onDeviceNameChanged,
                onSignIn = onSignIn,
                modifier = Modifier.padding(innerPadding),
            )
        }
        is AuthUiState.SignedIn -> saveableStateHolder.SaveableStateProvider(SIGNED_IN_SAVEABLE_KEY) {
            signedInContent(uiState, modifier)
        }
    }
}
