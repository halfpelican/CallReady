package au.com.callready.ui.auth

import androidx.test.ext.junit.runners.AndroidJUnit4
import app.cash.turbine.test
import au.com.callready.BuildConfig
import au.com.callready.data.appinfo.AppInfo
import au.com.callready.data.appinfo.AppInfoRepository
import au.com.callready.data.auth.AuthRepository
import au.com.callready.data.auth.AuthState
import au.com.callready.data.auth.SignInResult
import au.com.callready.data.auth.SignOutReason
import au.com.callready.testing.MainDispatcherRule
import java.time.Instant
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.flowOf
import kotlinx.coroutines.test.advanceUntilIdle
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith

@OptIn(ExperimentalCoroutinesApi::class)
@RunWith(AndroidJUnit4::class)
class AuthViewModelTest {

    @get:Rule
    val mainDispatcherRule = MainDispatcherRule()

    private class FakeAuthRepository(
        private val initialAfterRefresh: AuthState = AuthState.SignedOut(null),
    ) : AuthRepository {
        private val _authState = MutableStateFlow<AuthState>(AuthState.Loading)
        override val authState: StateFlow<AuthState> = _authState

        val unsentNoteCount = MutableStateFlow(0)
        val lastSyncedAt = MutableStateFlow<Instant?>(null)

        var nextSignInResult: SignInResult = SignInResult.Success("dev-1", "Pixel 8")
        var lastEmail: String? = null
        var lastPassword: String? = null
        var lastDeviceName: String? = null
        var signOutCalls = 0

        override fun observeUnsentNoteCount(): Flow<Int> = unsentNoteCount

        override fun observeLastSyncedAt(): Flow<Instant?> = lastSyncedAt

        override suspend fun refreshFromStorage() {
            _authState.value = initialAfterRefresh
        }

        override suspend fun signIn(email: String, password: String, deviceName: String): SignInResult {
            lastEmail = email
            lastPassword = password
            lastDeviceName = deviceName
            val result = nextSignInResult
            if (result is SignInResult.Success) {
                _authState.value = AuthState.SignedIn(result.deviceId, result.deviceName)
            }
            return result
        }

        override suspend fun signOut() {
            signOutCalls++
            _authState.value = AuthState.SignedOut(SignOutReason.SignedOutByUser)
        }

        override fun onTokenRejected(rejectedToken: String) {
            _authState.value = AuthState.SignedOut(SignOutReason.TokenRejected)
        }
    }

    private class FakeDeviceNameProvider(private val label: String = "Pixel 8") : DeviceNameProvider {
        override fun defaultDeviceName(): String = label
    }

    @Test
    fun `initial load emits Loading then SignedOut with unconfigured server notice and unsent note count`() = runTest {
        val repo = FakeAuthRepository(AuthState.SignedOut(null)).apply {
            unsentNoteCount.value = 2
        }
        val vm = createViewModel(
            authRepository = repo,
            backendBaseUrl = "https://backend.invalid/",
        )

        vm.uiState.test {
            assertEquals(AuthUiState.Loading, awaitItem())
            advanceUntilIdle()
            val state = awaitItem() as AuthUiState.SignedOut
            assertTrue(state.isServerUnconfigured)
            assertEquals("Pixel 8", state.deviceName)
            assertEquals(2, state.unsentNoteCount)
            assertEquals(BuildConfig.VERSION_NAME, state.appVersionName)
        }
    }

    @Test
    fun `passwordState is cleared immediately after signIn success and failure, and onCleared`() = runTest {
        val repo = FakeAuthRepository(AuthState.SignedOut(null)).apply {
            nextSignInResult = SignInResult.InvalidCredentials
        }
        val vm = createViewModel(authRepository = repo)

        vm.uiState.test {
            awaitItem() // Loading
            advanceUntilIdle()
            awaitItem() // SignedOut

            vm.onEmailChanged("applicant@example.com")
            vm.passwordState.edit { append("SyntheticSecret1!") }
            vm.submitSignIn()
            advanceUntilIdle()

            // Expect state updates through submitting=true to error=InvalidCredentials.
            val latest = expectMostRecentItem() as AuthUiState.SignedOut
            assertEquals(SignInUiError.InvalidCredentials, latest.error)
            assertEquals("", vm.passwordState.text.toString())
            assertEquals("SyntheticSecret1!", repo.lastPassword)

            // Now succeed and confirm password is cleared again.
            repo.nextSignInResult = SignInResult.Success("dev-1", "Pixel 8")
            vm.passwordState.edit { append("SyntheticSecret2!") }
            vm.submitSignIn()
            advanceUntilIdle()

            val signedIn = expectMostRecentItem() as AuthUiState.SignedIn
            assertEquals("Pixel 8", signedIn.deviceName)
            assertEquals("", vm.passwordState.text.toString())
        }

        // Verify onCleared clears passwordState too.
        vm.passwordState.edit { append("UnsavedPassword") }
        val onClearedMethod = AuthViewModel::class.java.getDeclaredMethod("onCleared")
        onClearedMethod.isAccessible = true
        onClearedMethod.invoke(vm)
        assertEquals("", vm.passwordState.text.toString())
    }

    @Test
    fun `error mapping covers all SignInResult failure variants`() = runTest {
        val cases = listOf(
            SignInResult.ValidationError(
                emailErrors = listOf("Bad email"),
                passwordErrors = listOf("Bad pass"),
                deviceNameErrors = listOf("Bad device"),
                generalError = "Bad form",
            ) to SignInUiError.Validation("Bad email", "Bad pass", "Bad device", "Bad form"),
            SignInResult.InvalidCredentials to SignInUiError.InvalidCredentials,
            SignInResult.AccountLocked(120) to SignInUiError.AccountLocked(120),
            SignInResult.TooManyDevices to SignInUiError.TooManyDevices,
            SignInResult.RateLimited(60) to SignInUiError.RateLimited(60),
            SignInResult.RedirectNotAllowed to SignInUiError.RedirectNotAllowed,
            SignInResult.TlsError to SignInUiError.TlsError,
            SignInResult.NetworkError to SignInUiError.NetworkError,
            SignInResult.StorageError to SignInUiError.StorageError,
            SignInResult.ServerNotConfigured to SignInUiError.ServerNotConfigured,
            SignInResult.UnexpectedServerError(500) to SignInUiError.UnexpectedServer(500),
        )

        for ((result, expectedError) in cases) {
            val repo = FakeAuthRepository(AuthState.SignedOut(null)).apply {
                nextSignInResult = result
            }
            val vm = createViewModel(authRepository = repo)
            vm.uiState.test {
                awaitItem()
                advanceUntilIdle()
                awaitItem()

                vm.submitSignIn()
                advanceUntilIdle()

                val latest = expectMostRecentItem() as AuthUiState.SignedOut
                assertEquals(expectedError, latest.error)
                cancelAndIgnoreRemainingEvents()
            }
        }
    }

    @Test
    fun `signed-in state tracks last sync, unsent note count and sign-out confirmation dialog`() = runTest {
        val syncedAt = Instant.parse("2026-12-08T08:30:00Z")
        val repo = FakeAuthRepository(AuthState.SignedIn("dev-1", "Pixel 8")).apply {
            unsentNoteCount.value = 1
            lastSyncedAt.value = syncedAt
        }
        val vm = createViewModel(authRepository = repo)

        vm.uiState.test {
            awaitItem() // Loading
            advanceUntilIdle()
            val signedIn = awaitItem() as AuthUiState.SignedIn
            assertEquals(syncedAt, signedIn.lastSyncedAt)
            assertEquals(1, signedIn.unsentNoteCount)
            assertFalse(signedIn.showSignOutConfirmation)

            vm.requestSignOutConfirmation()
            val withDialog = awaitItem() as AuthUiState.SignedIn
            assertTrue(withDialog.showSignOutConfirmation)

            vm.dismissSignOutConfirmation()
            val dismissed = awaitItem() as AuthUiState.SignedIn
            assertFalse(dismissed.showSignOutConfirmation)

            vm.requestSignOutConfirmation()
            awaitItem()
            vm.confirmSignOut()
            advanceUntilIdle()

            val signedOut = expectMostRecentItem() as AuthUiState.SignedOut
            assertEquals(SignOutReason.SignedOutByUser, signedOut.reason)
            assertEquals(1, repo.signOutCalls)
        }
    }

    @Test
    fun `device name sanitization strips disallowed Unicode categories and caps at 100 chars`() {
        assertEquals("Android phone", DefaultDeviceNameProvider.sanitizeDeviceName(null))
        assertEquals("Android phone", DefaultDeviceNameProvider.sanitizeDeviceName("   \u0000\n\t\u200D\u2028\u2029\uE000\u0378 "))
        assertEquals(
            "Pixel 8 Pro",
            DefaultDeviceNameProvider.sanitizeDeviceName(" \u0000Pixel\u200D 8\u2028 Pro\uE000\uD800 "),
        )

        val overlong = "A".repeat(120)
        assertEquals(100, DefaultDeviceNameProvider.sanitizeDeviceName(overlong).length)

        // 99 'A's + a surrogate pair (2 UTF-16 chars) should drop the split trailing high surrogate.
        val splitPair = "A".repeat(99) + "\uD83D\uDE00"
        val sanitized = DefaultDeviceNameProvider.sanitizeDeviceName(splitPair)
        assertEquals(99, sanitized.length)
        assertFalse(Character.isHighSurrogate(sanitized.last()))
    }

    private fun createViewModel(
        authRepository: AuthRepository,
        backendBaseUrl: String = "https://example.com/",
    ): AuthViewModel = AuthViewModel(
        authRepository = authRepository,
        appInfoRepository = object : AppInfoRepository {
            override fun appInfo() = flowOf(AppInfo(BuildConfig.VERSION_NAME))
        },
        deviceNameProvider = FakeDeviceNameProvider(),
        backendBaseUrl = backendBaseUrl,
    )
}
