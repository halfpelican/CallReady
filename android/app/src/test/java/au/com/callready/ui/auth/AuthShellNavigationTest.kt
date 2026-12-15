package au.com.callready.ui.auth

import android.view.WindowManager
import androidx.activity.ComponentActivity
import androidx.compose.foundation.text.input.TextFieldState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.compose.ui.semantics.SemanticsProperties
import androidx.compose.ui.test.SemanticsMatcher
import androidx.compose.ui.test.assert
import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.assertIsSelected
import androidx.compose.ui.test.hasAnyAncestor
import androidx.compose.ui.test.hasText
import androidx.compose.ui.test.isDialog
import androidx.compose.ui.test.junit4.StateRestorationTester
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import androidx.compose.ui.test.onAllNodesWithText
import androidx.compose.ui.test.onNodeWithContentDescription
import androidx.compose.ui.test.onNodeWithTag
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performScrollTo
import androidx.compose.ui.test.performScrollToKey
import androidx.test.ext.junit.runners.AndroidJUnit4
import au.com.callready.data.applications.ApplicationDetail
import au.com.callready.data.applications.RoomApplicationRepository
import au.com.callready.data.auth.AuthRepository
import au.com.callready.data.auth.AuthState
import au.com.callready.data.auth.SignInResult
import au.com.callready.data.auth.SignOutReason
import au.com.callready.data.local.entity.ApplicationStatus
import au.com.callready.data.local.entity.DocumentKind
import au.com.callready.data.sync.SyncUiStatus
import au.com.callready.testing.InMemoryDatabaseRule
import au.com.callready.testing.TestData
import au.com.callready.ui.applications.ApplicationDetailRoute
import au.com.callready.ui.applications.ApplicationDetailScreen
import au.com.callready.ui.applications.ApplicationDetailUiState
import au.com.callready.ui.applications.ApplicationDetailViewModel
import au.com.callready.ui.applications.ApplicationFilter
import au.com.callready.ui.applications.ApplicationsEmptyReason
import au.com.callready.ui.applications.ApplicationsListRoute
import au.com.callready.ui.applications.ApplicationsListScreen
import au.com.callready.ui.applications.ApplicationsListUiState
import au.com.callready.ui.applications.ApplicationsListViewModel
import au.com.callready.ui.theme.CallReadyTheme
import java.time.Instant
import java.time.LocalDate
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.flowOf
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class AuthShellNavigationTest {

    @get:Rule
    val db = InMemoryDatabaseRule()

    @get:Rule
    val composeTestRule = createAndroidComposeRule<ComponentActivity>()

    private class FakeShellAuthRepository(
        initialState: AuthState,
    ) : AuthRepository {
        private val _authState = MutableStateFlow(initialState)
        override val authState: StateFlow<AuthState> = _authState

        fun setAuthState(state: AuthState) {
            _authState.value = state
        }

        override fun observeUnsentNoteCount(): Flow<Int> = flowOf(0)
        override fun observeLastSyncedAt(): Flow<Instant?> = flowOf(null)
        override suspend fun refreshFromStorage() = Unit
        override suspend fun signIn(email: String, password: String, deviceName: String): SignInResult =
            SignInResult.InvalidCredentials
        override suspend fun signOut() {
            _authState.value = AuthState.SignedOut(SignOutReason.SignedOutByUser)
        }
        override fun onTokenRejected(rejectedToken: String) {
            _authState.value = AuthState.SignedOut(SignOutReason.TokenRejected)
        }
    }

    @Test
    fun `signed-in shell tabs, detail navigation, back handling, FLAG_SECURE, and sign-out reset work end-to-end`() {
        val sampleApp = TestData.application(
            id = "app-shell-1",
            roleTitle = "Graduate Software Intern",
            employer = "Example Cloud Pty Ltd",
            status = ApplicationStatus.APPLIED,
        )
        val sampleDetail = ApplicationDetail(
            application = sampleApp,
            contacts = emptyList(),
            linkedDocuments = emptyList(),
            linkedMeetings = emptyList(),
        )
        val syncedAt = Instant.parse("2026-12-08T08:30:00Z")

        var authState by mutableStateOf<AuthUiState>(
            AuthUiState.SignedOut(
                reason = null,
                backendBaseUrl = "https://backend.example.com/",
                isServerUnconfigured = false,
                email = "applicant@example.com",
                deviceName = "Pixel 8",
                isSubmitting = false,
                error = null,
                unsentNoteCount = 2,
                appVersionName = "1.0",
            ),
        )
        val passwordState = TextFieldState()
        var syncNowCalls = 0
        var signOutRequested = 0
        var signOutConfirmed = 0

        composeTestRule.setContent {
            CallReadyTheme {
                AuthRootScreen(
                    uiState = authState,
                    passwordState = passwordState,
                    onEmailChanged = {},
                    onDeviceNameChanged = {},
                    onSignIn = {},
                    signedInContent = { signedInState, modifier ->
                        SignedInShell(
                            uiState = signedInState,
                            applicationsContent = { onOpenApplication, onOpenAccount, contentModifier ->
                                ApplicationsListScreen(
                                    uiState = ApplicationsListUiState(
                                        isLoading = false,
                                        selectedFilter = ApplicationFilter.All,
                                        applications = listOf(sampleApp),
                                        totalCachedCount = 1,
                                        liveCount = 1,
                                        lastSyncedAt = signedInState.lastSyncedAt,
                                        emptyReason = null,
                                    ),
                                    onSelectFilter = {},
                                    onOpenApplication = onOpenApplication,
                                    onOpenAccount = onOpenAccount,
                                    modifier = contentModifier,
                                )
                            },
                            applicationDetailContent = { _, onBack, contentModifier ->
                                ApplicationDetailScreen(
                                    uiState = ApplicationDetailUiState.Loaded(sampleDetail),
                                    onBack = onBack,
                                    modifier = contentModifier,
                                )
                            },
                            accountContent = { contentModifier ->
                                SignedInScreen(
                                    uiState = signedInState,
                                    onSyncNow = { syncNowCalls++ },
                                    onRequestSignOut = {
                                        signOutRequested++
                                        authState = signedInState.copy(showSignOutConfirmation = true)
                                    },
                                    onDismissSignOutConfirmation = {
                                        authState = signedInState.copy(showSignOutConfirmation = false)
                                    },
                                    onConfirmSignOut = {
                                        signOutConfirmed++
                                        authState = AuthUiState.SignedOut(
                                            reason = null,
                                            backendBaseUrl = "https://backend.example.com/",
                                            isServerUnconfigured = false,
                                            email = "",
                                            deviceName = "Pixel 8",
                                            isSubmitting = false,
                                            error = null,
                                            unsentNoteCount = 2,
                                            appVersionName = "1.0",
                                        )
                                    },
                                    modifier = contentModifier,
                                )
                            },
                            modifier = modifier,
                        )
                    },
                )
            }
        }

        // 1. SignedOut sets FLAG_SECURE on Activity window.
        composeTestRule.onNodeWithText("Sign in to your CallReady server").assertIsDisplayed()
        assertTrue(hasFlagSecure())

        // 2. Signing in clears FLAG_SECURE and starts on Applications tab.
        val signedInBase = AuthUiState.SignedIn(
            deviceName = "Pixel 8",
            backendBaseUrl = "https://backend.example.com/",
            lastSyncedAt = syncedAt,
            unsentNoteCount = 3,
            appVersionName = "1.0",
            isSigningOut = false,
            showSignOutConfirmation = false,
            syncStatus = SyncUiStatus.Idle,
        )
        authState = signedInBase
        composeTestRule.waitForIdle()
        assertFalse(hasFlagSecure())
        composeTestRule.onNodeWithTag("nav_tab_applications").assertIsDisplayed().assertIsSelected()
        composeTestRule.onNodeWithTag("nav_tab_account")
            .assertIsDisplayed()
            .assert(SemanticsMatcher.expectValue(SemanticsProperties.StateDescription, "3 unsent call notes"))
        composeTestRule.onNodeWithText("3", useUnmergedTree = true).assertIsDisplayed()
        composeTestRule.onNodeWithText("Graduate Software Intern").assertIsDisplayed()

        // 3. Switching to Account tab shows all existing S4-2 / S4-3 controls and keeps state across sync updates.
        composeTestRule.onNodeWithTag("nav_tab_account").performClick()
        composeTestRule.onNodeWithTag("nav_tab_account").assertIsSelected()
        composeTestRule.onNodeWithText("Device signed in").assertIsDisplayed()
        composeTestRule.onNodeWithText("Pixel 8").performScrollTo().assertIsDisplayed()
        composeTestRule.onNodeWithText("https://backend.example.com/").performScrollTo().assertIsDisplayed()
        composeTestRule.onNodeWithText("Last sync").performScrollTo().assertIsDisplayed()
        composeTestRule.onNodeWithText("3 unsent call notes are waiting to sync.").performScrollTo().assertIsDisplayed()
        composeTestRule.onNodeWithText("Sync now").performScrollTo().assertIsDisplayed().performClick()
        assertEquals(1, syncNowCalls)
        composeTestRule.onNodeWithText("Version 1.0").performScrollTo().assertIsDisplayed()

        // Sync status update does not leave Account tab.
        authState = signedInBase.copy(syncStatus = SyncUiStatus.Syncing)
        composeTestRule.waitForIdle()
        composeTestRule.onNodeWithTag("nav_tab_account").assertIsSelected()
        composeTestRule.onNodeWithText("Syncing…").performScrollTo().assertIsDisplayed()

        // 4. Back from Account returns to Applications tab.
        composeTestRule.runOnUiThread {
            composeTestRule.activity.onBackPressedDispatcher.onBackPressed()
        }
        composeTestRule.waitForIdle()
        composeTestRule.onNodeWithTag("nav_tab_applications").assertIsSelected()
        composeTestRule.onNodeWithText("Graduate Software Intern").assertIsDisplayed()

        // 5. Tapping a row opens Detail and hides bottom NavigationBar; Back returns to list.
        composeTestRule.onNodeWithText("Graduate Software Intern").performClick()
        composeTestRule.onNodeWithTag("nav_tab_applications").assertDoesNotExist()
        composeTestRule.onNodeWithTag("nav_tab_account").assertDoesNotExist()
        composeTestRule.onNodeWithContentDescription("Back").assertIsDisplayed()

        composeTestRule.runOnUiThread {
            composeTestRule.activity.onBackPressedDispatcher.onBackPressed()
        }
        composeTestRule.waitForIdle()
        composeTestRule.onNodeWithTag("nav_tab_applications").assertIsDisplayed().assertIsSelected()

        // 6. Open Detail again, then sign out -> clears Detail/tab selection & restores SignInScreen + FLAG_SECURE.
        composeTestRule.onNodeWithText("Graduate Software Intern").performClick()
        composeTestRule.onNodeWithTag("nav_tab_applications").assertDoesNotExist()

        authState = AuthUiState.SignedOut(
            reason = SignOutReason.TokenRejected,
            backendBaseUrl = "https://backend.example.com/",
            isServerUnconfigured = false,
            email = "",
            deviceName = "Pixel 8",
            isSubmitting = false,
            error = null,
            unsentNoteCount = 0,
            appVersionName = "1.0",
        )
        composeTestRule.waitForIdle()
        assertTrue(hasFlagSecure())

        // Re-signing in starts cleanly on Applications list (not stale Detail or Account tab).
        authState = signedInBase.copy(unsentNoteCount = 0)
        composeTestRule.waitForIdle()
        assertFalse(hasFlagSecure())
        composeTestRule.onNodeWithTag("nav_tab_applications").assertIsDisplayed().assertIsSelected()
        composeTestRule.onNodeWithTag("nav_tab_account")
            .assertIsDisplayed()
            .assert(SemanticsMatcher.keyNotDefined(SemanticsProperties.StateDescription))
        composeTestRule.onNodeWithText("Graduate Software Intern").assertIsDisplayed()

        // 7. Verify sign-out confirmation dialog from Account tab.
        composeTestRule.onNodeWithTag("nav_tab_account").performClick()
        composeTestRule.onNodeWithText("Sign out").performScrollTo().performClick()
        assertEquals(1, signOutRequested)
        composeTestRule.onNodeWithText("Sign out?").assertIsDisplayed()
        composeTestRule.onNode(hasText("Sign out") and hasAnyAncestor(isDialog())).performClick()
        assertEquals(1, signOutConfirmed)
        composeTestRule.onNodeWithText("Sign in to your CallReady server").assertIsDisplayed()
        assertTrue(hasFlagSecure())
    }

    @Test
    fun `AuthRootScreen SaveableStateHolder preserves tab on SignedIn restore and discards state on SignedOut`() {
        val restorationTester = StateRestorationTester(composeTestRule)
        val signedIn = AuthUiState.SignedIn(
            deviceName = "Pixel 8",
            backendBaseUrl = "https://backend.example.com/",
            lastSyncedAt = null,
            unsentNoteCount = 0,
            appVersionName = "1.0",
            isSigningOut = false,
            showSignOutConfirmation = false,
        )
        var authState by mutableStateOf<AuthUiState>(signedIn)
        val passwordState = TextFieldState()

        restorationTester.setContent {
            CallReadyTheme {
                AuthRootScreen(
                    uiState = authState,
                    passwordState = passwordState,
                    onEmailChanged = {},
                    onDeviceNameChanged = {},
                    onSignIn = {},
                    signedInContent = { signedInState, modifier ->
                        SignedInShell(
                            uiState = signedInState,
                            applicationsContent = { _, _, contentModifier ->
                                ApplicationsListScreen(
                                    uiState = ApplicationsListUiState(
                                        isLoading = false,
                                        emptyReason = ApplicationsEmptyReason.NEVER_SYNCED,
                                    ),
                                    onSelectFilter = {},
                                    onOpenApplication = {},
                                    onOpenAccount = {},
                                    modifier = contentModifier,
                                )
                            },
                            applicationDetailContent = { _, _, _ -> },
                            accountContent = { contentModifier ->
                                SignedInScreen(
                                    uiState = signedInState,
                                    onSyncNow = {},
                                    onRequestSignOut = {},
                                    onDismissSignOutConfirmation = {},
                                    onConfirmSignOut = {},
                                    modifier = contentModifier,
                                )
                            },
                            modifier = modifier,
                        )
                    },
                )
            }
        }

        // Switch to Account tab and verify state restoration preserves it while still SignedIn.
        composeTestRule.onNodeWithTag("nav_tab_account").performClick()
        composeTestRule.onNodeWithTag("nav_tab_account").assertIsSelected()

        restorationTester.emulateSavedInstanceStateRestore()
        composeTestRule.onNodeWithTag("nav_tab_account").assertIsSelected()

        // Simulate Loading -> UnreadableToken -> SignedIn: SaveableStateHolder.removeState clears saved tab.
        authState = AuthUiState.Loading
        composeTestRule.waitForIdle()
        authState = AuthUiState.SignedOut(
            reason = SignOutReason.UnreadableToken,
            backendBaseUrl = "https://backend.example.com/",
            isServerUnconfigured = false,
            email = "",
            deviceName = "Pixel 8",
            isSubmitting = false,
            error = null,
            unsentNoteCount = 0,
            appVersionName = "1.0",
        )
        composeTestRule.waitForIdle()

        authState = signedIn
        composeTestRule.waitForIdle()
        composeTestRule.onNodeWithTag("nav_tab_applications").assertIsSelected()
    }

    @Test
    fun `SignedInShell with real Routes, ViewModels, and RoomApplicationRepository resets across sign-out and re-sign-in`() = runTest {
        val appliedApp = TestData.application(
            id = "room-app-1",
            roleTitle = "Room Applied Analyst",
            employer = "Example Gov Pty Ltd",
            status = ApplicationStatus.APPLIED,
            appliedOn = LocalDate.of(2026, 11, 20),
        )
        val interviewApp = TestData.application(
            id = "room-app-2",
            roleTitle = "Room Interview Intern",
            employer = "Example Health Pty Ltd",
            status = ApplicationStatus.INTERVIEW,
            appliedOn = LocalDate.of(2026, 11, 25),
        )
        val contact = TestData.contact(interviewApp.id, name = "Pat Room")
        val phone = TestData.phoneNumber(contact.id, TestData.MOBILE_1, label = "mobile")
        val doc = TestData.linkedDocument(interviewApp.id, position = 0, kind = DocumentKind.JOB_AD, title = "Room Job Ad")
        val meeting = TestData.linkedMeeting(interviewApp.id, position = 0, title = "Room Screen Call")

        db.database.applicationDao().insert(appliedApp)
        db.database.applicationDao().insert(interviewApp)
        db.database.contactDao().insert(contact)
        db.database.phoneNumberDao().insertAll(listOf(phone))
        db.database.linkedDocumentDao().insertAll(listOf(doc))
        db.database.linkedMeetingDao().insertAll(listOf(meeting))
        db.database.syncStateDao().upsert(TestData.syncState(Instant.parse("2026-12-08T08:30:00Z")))

        val appRepo = RoomApplicationRepository(
            applicationDao = db.database.applicationDao(),
            contactDao = db.database.contactDao(),
            linkedDocumentDao = db.database.linkedDocumentDao(),
            linkedMeetingDao = db.database.linkedMeetingDao(),
            syncStateDao = db.database.syncStateDao(),
        )
        val fakeAuthRepo = FakeShellAuthRepository(AuthState.SignedIn("dev-1", "Pixel 8"))
        val listVm = ApplicationsListViewModel(appRepo, fakeAuthRepo)
        val detailVm = ApplicationDetailViewModel(appRepo, fakeAuthRepo)

        val signedInUi = AuthUiState.SignedIn(
            deviceName = "Pixel 8",
            backendBaseUrl = "https://backend.example.com/",
            lastSyncedAt = Instant.parse("2026-12-08T08:30:00Z"),
            unsentNoteCount = 0,
            appVersionName = "1.0",
            isSigningOut = false,
            showSignOutConfirmation = false,
        )
        var authUiState by mutableStateOf<AuthUiState>(signedInUi)
        val passwordState = TextFieldState()

        composeTestRule.setContent {
            CallReadyTheme {
                AuthRootScreen(
                    uiState = authUiState,
                    passwordState = passwordState,
                    onEmailChanged = {},
                    onDeviceNameChanged = {},
                    onSignIn = {},
                    signedInContent = { signedInState, modifier ->
                        SignedInShell(
                            uiState = signedInState,
                            applicationsContent = { onOpenApplication, onOpenAccount, contentModifier ->
                                ApplicationsListRoute(
                                    onOpenApplication = onOpenApplication,
                                    onOpenAccount = onOpenAccount,
                                    modifier = contentModifier,
                                    viewModel = listVm,
                                )
                            },
                            applicationDetailContent = { applicationId, onBack, contentModifier ->
                                ApplicationDetailRoute(
                                    applicationId = applicationId,
                                    onBack = onBack,
                                    modifier = contentModifier,
                                    viewModel = detailVm,
                                )
                            },
                            accountContent = { contentModifier ->
                                SignedInScreen(
                                    uiState = signedInState,
                                    onSyncNow = {},
                                    onRequestSignOut = {},
                                    onDismissSignOutConfirmation = {},
                                    onConfirmSignOut = {},
                                    modifier = contentModifier,
                                )
                            },
                            modifier = modifier,
                        )
                    },
                )
            }
        }

        // Wait for Room emissions on Applications tab.
        composeTestRule.waitUntil(timeoutMillis = 5_000L) {
            composeTestRule.onAllNodesWithText("Room Interview Intern").fetchSemanticsNodes().isNotEmpty()
        }
        composeTestRule.onNodeWithText("Room Applied Analyst").assertIsDisplayed()

        // Filter to Interview and open Detail.
        composeTestRule.onNodeWithTag("filter_chips_row").performScrollToKey("filter_chip_Interview")
        composeTestRule.onNodeWithTag("filter_chip_Interview").performClick()
        composeTestRule.onNodeWithText("Room Interview Intern").assertIsDisplayed()
        composeTestRule.onNodeWithText("Room Applied Analyst").assertDoesNotExist()

        composeTestRule.onNodeWithText("Room Interview Intern").performClick()
        composeTestRule.waitUntil(timeoutMillis = 5_000L) {
            composeTestRule.onAllNodesWithText("Room Job Ad").fetchSemanticsNodes().isNotEmpty()
        }
        composeTestRule.onNodeWithText("Pat Room").performScrollTo().assertIsDisplayed()
        composeTestRule.onNodeWithTag("nav_tab_applications").assertDoesNotExist()

        // Token rejection evicts both ViewModels and drops SignedInShell.
        fakeAuthRepo.onTokenRejected("synthetic-rejected")
        authUiState = AuthUiState.SignedOut(
            reason = SignOutReason.TokenRejected,
            backendBaseUrl = "https://backend.example.com/",
            isServerUnconfigured = false,
            email = "",
            deviceName = "Pixel 8",
            isSubmitting = false,
            error = null,
            unsentNoteCount = 0,
            appVersionName = "1.0",
        )
        composeTestRule.waitForIdle()
        assertTrue(listVm.uiState.value.isLoading)
        assertTrue(listVm.uiState.value.applications.isEmpty())
        assertEquals(ApplicationFilter.All, listVm.uiState.value.selectedFilter)
        assertEquals(ApplicationDetailUiState.Loading, detailVm.uiState.value)
        assertTrue(hasFlagSecure())

        // Re-signing in returns cleanly to Applications list with All filter and bottom bar.
        fakeAuthRepo.setAuthState(AuthState.SignedIn("dev-2", "Pixel 9"))
        authUiState = signedInUi.copy(deviceName = "Pixel 9")
        composeTestRule.waitUntil(timeoutMillis = 5_000L) {
            composeTestRule.onAllNodesWithText("Room Applied Analyst").fetchSemanticsNodes().isNotEmpty()
        }
        composeTestRule.onNodeWithTag("nav_tab_applications").assertIsDisplayed().assertIsSelected()
        composeTestRule.onNodeWithTag("filter_chip_all").assertIsSelected()
        composeTestRule.onNodeWithText("Room Interview Intern").assertIsDisplayed()
    }

    private fun hasFlagSecure(): Boolean =
        (composeTestRule.activity.window.attributes.flags and WindowManager.LayoutParams.FLAG_SECURE) != 0
}
