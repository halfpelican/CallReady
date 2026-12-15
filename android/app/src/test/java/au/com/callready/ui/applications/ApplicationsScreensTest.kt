package au.com.callready.ui.applications

import androidx.activity.ComponentActivity
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.compose.ui.semantics.SemanticsActions
import androidx.compose.ui.semantics.getOrNull
import androidx.compose.ui.test.SemanticsMatcher
import androidx.compose.ui.test.assert
import androidx.compose.ui.test.assertHasClickAction
import androidx.compose.ui.test.assertHasNoClickAction
import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.assertIsSelected
import androidx.compose.ui.test.getUnclippedBoundsInRoot
import androidx.compose.ui.test.hasText
import androidx.compose.ui.test.isSelectable
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import androidx.compose.ui.test.onAllNodesWithText
import androidx.compose.ui.test.onNodeWithContentDescription
import androidx.compose.ui.test.onNodeWithTag
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performScrollTo
import androidx.compose.ui.test.performScrollToKey
import androidx.compose.ui.unit.dp
import androidx.test.ext.junit.runners.AndroidJUnit4
import au.com.callready.data.applications.ApplicationDetail
import au.com.callready.data.applications.ApplicationRepository
import au.com.callready.data.auth.AuthRepository
import au.com.callready.data.auth.AuthState
import au.com.callready.data.auth.SignInResult
import au.com.callready.data.auth.SignOutReason
import au.com.callready.data.local.entity.ApplicationEntity
import au.com.callready.data.local.entity.ApplicationSource
import au.com.callready.data.local.entity.ApplicationStatus
import au.com.callready.data.local.entity.ContactEntity
import au.com.callready.data.local.entity.DocumentKind
import au.com.callready.data.local.entity.LinkedDocumentEntity
import au.com.callready.data.local.entity.LinkedMeetingEntity
import au.com.callready.data.local.entity.PhoneNumberEntity
import au.com.callready.data.local.model.ContactWithPhoneNumbers
import au.com.callready.testing.TestData
import au.com.callready.ui.theme.CallReadyTheme
import java.time.Instant
import java.time.LocalDate
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.flowOf
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.Shadows.shadowOf

@RunWith(AndroidJUnit4::class)
class ApplicationsScreensTest {

    @get:Rule
    val composeTestRule = createAndroidComposeRule<ComponentActivity>()

    private class FakeRouteApplicationRepository : ApplicationRepository {
        val applications = MutableStateFlow<List<ApplicationEntity>>(emptyList())
        val lastSyncedAt = MutableStateFlow<Instant?>(null)
        private val details = mutableMapOf<String, MutableStateFlow<ApplicationDetail?>>()

        fun detailFlow(id: String): MutableStateFlow<ApplicationDetail?> =
            details.getOrPut(id) { MutableStateFlow(null) }

        override fun observeAllApplications(): Flow<List<ApplicationEntity>> = applications
        override fun observeLastSyncedAt(): Flow<Instant?> = lastSyncedAt
        override fun observeApplicationDetail(applicationId: String): Flow<ApplicationDetail?> =
            detailFlow(applicationId)
    }

    private class FakeRouteAuthRepository(
        initialState: AuthState = AuthState.SignedIn("dev-1", "Pixel 8"),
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
    fun `list screen shows NEVER_SYNCED, SYNCED_EMPTY, and NO_FILTER_MATCH states with actions`() {
        var uiState by mutableStateOf(
            ApplicationsListUiState(
                isLoading = false,
                selectedFilter = ApplicationFilter.All,
                applications = emptyList(),
                totalCachedCount = 0,
                liveCount = 0,
                lastSyncedAt = null,
                emptyReason = ApplicationsEmptyReason.NEVER_SYNCED,
            ),
        )
        var openAccountCalls = 0
        val selectedFilters = mutableListOf<ApplicationFilter>()

        composeTestRule.setContent {
            CallReadyTheme {
                ApplicationsListScreen(
                    uiState = uiState,
                    onSelectFilter = { selectedFilters += it },
                    onOpenApplication = {},
                    onOpenAccount = { openAccountCalls++ },
                )
            }
        }

        composeTestRule.onAllNodesWithText("Never synced")[0].assertIsDisplayed()
        composeTestRule.onNodeWithText("Go to Account").performScrollTo().assertIsDisplayed().performClick()
        assertEquals(1, openAccountCalls)

        uiState = uiState.copy(
            lastSyncedAt = Instant.parse("2026-12-08T08:30:00Z"),
            emptyReason = ApplicationsEmptyReason.SYNCED_EMPTY,
        )
        composeTestRule.onNodeWithText("No applications yet").assertIsDisplayed()
        composeTestRule.onNodeWithText("Go to Account").assertDoesNotExist()

        uiState = uiState.copy(
            selectedFilter = ApplicationFilter.ByStatus(ApplicationStatus.OFFER),
            totalCachedCount = 2,
            emptyReason = ApplicationsEmptyReason.NO_FILTER_MATCH,
        )
        composeTestRule.onNodeWithText("No matching applications").assertIsDisplayed()
        composeTestRule.onNodeWithText("Show all").performScrollTo().assertIsDisplayed().performClick()
        assertEquals(listOf<ApplicationFilter>(ApplicationFilter.All), selectedFilters)
    }

    @Test
    fun `list screen renders applications, fallbacks, unknown status, filter chips and row click`() {
        val knownApp = TestData.application(
            id = "app-1",
            roleTitle = "Graduate Data Analyst",
            employer = "Example Health Pty Ltd",
            status = ApplicationStatus.INTERVIEW,
            appliedOn = LocalDate.of(2026, 11, 20),
        ).copy(
            roleType = "Graduate",
            nextStep = "Panel interview",
            nextStepDue = LocalDate.of(2026, 12, 5),
        )
        val unknownBlankApp = TestData.application(
            id = "app-2",
            roleTitle = "",
            employer = "   ",
            status = null,
            appliedOn = null,
        )

        val clickedApps = mutableListOf<String>()
        val selectedFilters = mutableListOf<ApplicationFilter>()

        composeTestRule.setContent {
            CallReadyTheme {
                ApplicationsListScreen(
                    uiState = ApplicationsListUiState(
                        isLoading = false,
                        selectedFilter = ApplicationFilter.All,
                        applications = listOf(knownApp, unknownBlankApp),
                        totalCachedCount = 2,
                        liveCount = 1,
                        lastSyncedAt = Instant.parse("2026-12-08T08:30:00Z"),
                        emptyReason = null,
                    ),
                    onSelectFilter = { selectedFilters += it },
                    onOpenApplication = { clickedApps += it },
                    onOpenAccount = {},
                )
            }
        }

        composeTestRule.onNodeWithTag("filter_chip_all").assertIsSelected()
        composeTestRule.onNodeWithText("Graduate Data Analyst").assertIsDisplayed()
        composeTestRule.onNodeWithText("Example Health Pty Ltd").assertIsDisplayed()
        composeTestRule.onNode(hasText("Interview") and isSelectable().not()).assertIsDisplayed()
        composeTestRule.onNodeWithText("Untitled role").assertIsDisplayed()
        composeTestRule.onNodeWithText("Unknown employer").assertIsDisplayed()
        composeTestRule.onNodeWithText("Unknown status").assertIsDisplayed()
        composeTestRule.onNodeWithText("null").assertDoesNotExist()

        composeTestRule.onNodeWithText("Graduate Data Analyst").performClick()
        assertEquals(listOf("app-1"), clickedApps)

        composeTestRule.onNodeWithTag("filter_chip_live").performClick()
        composeTestRule.onNodeWithTag("filter_chips_row").performScrollToKey("filter_chip_Closed")
        composeTestRule.onNodeWithTag("filter_chip_Closed").performClick()
        assertEquals(
            listOf<ApplicationFilter>(
                ApplicationFilter.Live,
                ApplicationFilter.ByStatus(ApplicationStatus.CLOSED),
            ),
            selectedFilters,
        )
    }

    @Test
    fun `detail screen renders all cached fields, contacts, docs, meetings and safe clickable sourceUrl`() {
        val app = ApplicationEntity(
            id = "app-full",
            roleTitle = "Graduate Data Analyst",
            employer = "Example Health Pty Ltd",
            roleType = "Graduate",
            source = ApplicationSource.UNI,
            sourceUrl = "https://jobs.example.com/listing/1234",
            status = ApplicationStatus.APPLIED,
            appliedOn = LocalDate.of(2026, 11, 20),
            closesOn = LocalDate.of(2026, 12, 10),
            nextStep = "Phone screen with recruiter",
            nextStepDue = LocalDate.of(2026, 12, 5),
            resumeVersionLabel = "Resume-v3",
            notes = "Synthetic note: mention SQL capstone.",
            createdAt = Instant.parse("2026-11-20T01:00:00Z"),
            updatedAt = Instant.parse("2026-11-21T01:00:00Z"),
        )
        val detail = ApplicationDetail(
            application = app,
            contacts = listOf(
                ContactWithPhoneNumbers(
                    contact = ContactEntity(
                        id = "c-1",
                        applicationId = app.id,
                        name = "Pat Placeholder",
                        organisation = "Example Talent Partners",
                        role = "Recruiter",
                        email = "pat.placeholder@example.com",
                    ),
                    phoneNumbers = listOf(
                        PhoneNumberEntity("n-1", "c-1", TestData.MOBILE_1, "mobile"),
                        PhoneNumberEntity("n-2", "c-1", TestData.LANDLINE_1, "office"),
                    ),
                ),
            ),
            linkedDocuments = listOf(
                LinkedDocumentEntity(app.id, "d-1", "Synthetic job ad", DocumentKind.JOB_AD, 0),
                LinkedDocumentEntity(app.id, "d-2", "Synthetic resume", DocumentKind.RESUME, 1),
                LinkedDocumentEntity(app.id, "d-3", "Synthetic cover letter", DocumentKind.COVER_LETTER, 2),
                LinkedDocumentEntity(app.id, "d-4", "Synthetic portfolio", DocumentKind.OTHER, 3),
            ),
            linkedMeetings = listOf(
                LinkedMeetingEntity(app.id, "m-1", "Synthetic intro call", LocalDate.of(2026, 11, 25), 0),
            ),
        )
        var backCalls = 0

        composeTestRule.setContent {
            CallReadyTheme {
                ApplicationDetailScreen(
                    uiState = ApplicationDetailUiState.Loaded(detail),
                    onBack = { backCalls++ },
                )
            }
        }

        composeTestRule.onNodeWithText("Graduate Data Analyst").assertIsDisplayed()
        composeTestRule.onNodeWithText("Example Health Pty Ltd").assertIsDisplayed()
        composeTestRule.onNodeWithText("Applied").assertIsDisplayed()
        composeTestRule.onNodeWithText("Graduate").assertIsDisplayed()

        composeTestRule.onNodeWithText("University").performScrollTo().assertIsDisplayed()
        composeTestRule.onNodeWithText("Phone screen with recruiter").performScrollTo().assertIsDisplayed()
        composeTestRule.onNodeWithText("Resume-v3").performScrollTo().assertIsDisplayed()
        composeTestRule.onNodeWithText("Synthetic note: mention SQL capstone.").performScrollTo().assertIsDisplayed()

        val linkNode = composeTestRule.onNodeWithText("https://jobs.example.com/listing/1234")
        linkNode.performScrollTo()
            .assertIsDisplayed()
            .assertHasClickAction()
            .assert(
                SemanticsMatcher("click label is Open link in browser") { node ->
                    node.config.getOrNull(SemanticsActions.OnClick)?.label == "Open link in browser"
                },
            )
        linkNode.performClick()
        val intent = shadowOf(composeTestRule.activity).nextStartedActivity
        assertEquals("https://jobs.example.com/listing/1234", intent.dataString)

        composeTestRule.onNodeWithText("Pat Placeholder").performScrollTo().assertIsDisplayed()
        composeTestRule.onNodeWithText("Organisation").performScrollTo().assertIsDisplayed()
        composeTestRule.onNodeWithText("Example Talent Partners").performScrollTo().assertIsDisplayed()
        composeTestRule.onNodeWithText("Recruiter").performScrollTo().assertIsDisplayed()
        composeTestRule.onNodeWithText("pat.placeholder@example.com").performScrollTo().assertIsDisplayed()
        composeTestRule.onNodeWithText(TestData.MOBILE_1).performScrollTo().assertIsDisplayed()
        composeTestRule.onNodeWithText(TestData.LANDLINE_1).performScrollTo().assertIsDisplayed()

        composeTestRule.onNodeWithText("Synthetic job ad").performScrollTo().assertIsDisplayed()
        composeTestRule.onNodeWithText("Job ad").performScrollTo().assertIsDisplayed()
        composeTestRule.onNodeWithText("Resume").performScrollTo().assertIsDisplayed()
        composeTestRule.onNodeWithText("Cover letter").performScrollTo().assertIsDisplayed()
        composeTestRule.onNodeWithText("Other").performScrollTo().assertIsDisplayed()
        composeTestRule.onNodeWithText("Synthetic intro call").performScrollTo().assertIsDisplayed()

        composeTestRule.onNodeWithContentDescription("Back").performClick()
        assertEquals(1, backCalls)
    }

    @Test
    fun `detail screen displays full E164 number with positive width alongside a 255-character label`() {
        val longLabel = "Switchboard reception desk ".padEnd(255, 'x')
        assertEquals(255, longLabel.length)
        val app = TestData.application(id = "app-long-label")
        val detail = ApplicationDetail(
            application = app,
            contacts = listOf(
                ContactWithPhoneNumbers(
                    contact = ContactEntity("c-long", app.id, name = "Pat Placeholder"),
                    phoneNumbers = listOf(
                        PhoneNumberEntity("n-long", "c-long", TestData.MOBILE_1, longLabel),
                    ),
                ),
            ),
            linkedDocuments = emptyList(),
            linkedMeetings = emptyList(),
        )

        composeTestRule.setContent {
            CallReadyTheme {
                ApplicationDetailScreen(
                    uiState = ApplicationDetailUiState.Loaded(detail),
                    onBack = {},
                )
            }
        }

        val numberBounds = composeTestRule.onNodeWithText(TestData.MOBILE_1)
            .performScrollTo()
            .assertIsDisplayed()
            .getUnclippedBoundsInRoot()
        assertTrue("Expected positive E.164 width", (numberBounds.right - numberBounds.left) > 0.dp)
        assertTrue("Expected positive E.164 height", (numberBounds.bottom - numberBounds.top) > 0.dp)

        composeTestRule.onNodeWithText(longLabel)
            .performScrollTo()
            .assertIsDisplayed()
    }

    @Test
    fun `detail screen shows snackbar when no browser handles safe link and keeps unsafe url non-clickable`() {
        val app = TestData.application(id = "app-unsafe-url").copy(
            sourceUrl = "ftp://files.example.com/job-ad.pdf",
        )
        var detailState by mutableStateOf<ApplicationDetailUiState>(
            ApplicationDetailUiState.Loaded(
                ApplicationDetail(
                    application = app,
                    contacts = emptyList(),
                    linkedDocuments = emptyList(),
                    linkedMeetings = emptyList(),
                ),
            ),
        )

        composeTestRule.setContent {
            CallReadyTheme {
                ApplicationDetailScreen(
                    uiState = detailState,
                    onBack = {},
                    onOpenExternalUrl = { false },
                )
            }
        }

        // Unsafe URL renders as selectable plain text, never clickable.
        composeTestRule.onNodeWithText("ftp://files.example.com/job-ad.pdf")
            .performScrollTo()
            .assertIsDisplayed()
            .assertHasNoClickAction()
        assertTrue(
            composeTestRule.onAllNodes(
                SemanticsMatcher("has external link click label") { node ->
                    node.config.getOrNull(SemanticsActions.OnClick)?.label == "Open link in browser"
                },
            ).fetchSemanticsNodes().isEmpty(),
        )

        // Safe URL triggers snackbar when browser launch returns false.
        detailState = ApplicationDetailUiState.Loaded(
            ApplicationDetail(
                application = app.copy(sourceUrl = "https://jobs.example.com/listing/99"),
                contacts = emptyList(),
                linkedDocuments = emptyList(),
                linkedMeetings = emptyList(),
            ),
        )
        composeTestRule.onNodeWithText("https://jobs.example.com/listing/99")
            .performScrollTo()
            .performClick()
        composeTestRule.onNodeWithText("No browser app is available to open this link.")
            .assertIsDisplayed()
    }

    @Test
    fun `detail screen omits null fields, never displays null, and renders empty section and NotFound states`() {
        val bareApp = ApplicationEntity(
            id = "app-bare",
            roleTitle = "",
            employer = "",
            status = null,
            createdAt = Instant.parse("2026-11-20T01:00:00Z"),
            updatedAt = Instant.parse("2026-11-20T01:00:00Z"),
        )
        var detailState by mutableStateOf<ApplicationDetailUiState>(
            ApplicationDetailUiState.Loaded(
                ApplicationDetail(
                    application = bareApp,
                    contacts = listOf(
                        ContactWithPhoneNumbers(
                            contact = ContactEntity("c-bare", bareApp.id, name = "  "),
                            phoneNumbers = emptyList(),
                        ),
                    ),
                    linkedDocuments = listOf(
                        LinkedDocumentEntity(bareApp.id, "d-bare", title = "", kind = DocumentKind.OTHER, position = 0),
                    ),
                    linkedMeetings = listOf(
                        LinkedMeetingEntity(bareApp.id, "m-bare", title = " ", meetingDate = LocalDate.of(2026, 11, 25), position = 0),
                    ),
                ),
            ),
        )
        var backCalls = 0

        composeTestRule.setContent {
            CallReadyTheme {
                ApplicationDetailScreen(
                    uiState = detailState,
                    onBack = { backCalls++ },
                )
            }
        }

        composeTestRule.onNodeWithText("Untitled role").assertIsDisplayed()
        composeTestRule.onNodeWithText("Unknown employer").assertIsDisplayed()
        composeTestRule.onNodeWithText("Unknown status").assertIsDisplayed()
        composeTestRule.onNodeWithText("No additional details").performScrollTo().assertIsDisplayed()
        composeTestRule.onNodeWithText("Notes").assertDoesNotExist()
        composeTestRule.onNodeWithText("Hiring Panel").performScrollTo().assertIsDisplayed()
        composeTestRule.onNodeWithText("Untitled document").performScrollTo().assertIsDisplayed()
        composeTestRule.onNodeWithText("Untitled call or meeting").performScrollTo().assertIsDisplayed()
        composeTestRule.onNodeWithText("null").assertDoesNotExist()

        // Empty contacts, docs, meetings
        detailState = ApplicationDetailUiState.Loaded(
            ApplicationDetail(
                application = bareApp,
                contacts = emptyList(),
                linkedDocuments = emptyList(),
                linkedMeetings = emptyList(),
            ),
        )
        composeTestRule.onNodeWithText("No contacts recorded").performScrollTo().assertIsDisplayed()
        composeTestRule.onNodeWithText("No linked documents").performScrollTo().assertIsDisplayed()
        composeTestRule.onNodeWithText("No linked calls or meetings").performScrollTo().assertIsDisplayed()

        // NotFound
        detailState = ApplicationDetailUiState.NotFound
        composeTestRule.onNodeWithText("Application not found").assertIsDisplayed()
        composeTestRule.onNodeWithText("Back to applications").assertIsDisplayed().performClick()
        assertEquals(1, backCalls)
        assertFalse(composeTestRule.onAllNodesWithText("null").fetchSemanticsNodes().isNotEmpty())
    }

    @Test
    fun `ApplicationsListRoute wired to ViewModel resets filter and hides apps across sign-out and re-sign-in`() {
        val offerApp = TestData.application(id = "app-offer", roleTitle = "Offer Role", status = ApplicationStatus.OFFER)
        val appliedApp = TestData.application(id = "app-applied", roleTitle = "Applied Role", status = ApplicationStatus.APPLIED)
        val appRepo = FakeRouteApplicationRepository().apply {
            applications.value = listOf(offerApp, appliedApp)
            lastSyncedAt.value = Instant.parse("2026-12-08T08:30:00Z")
        }
        val authRepo = FakeRouteAuthRepository(AuthState.SignedIn("dev-1", "Pixel 8"))
        val viewModel = ApplicationsListViewModel(appRepo, authRepo)

        composeTestRule.setContent {
            CallReadyTheme {
                ApplicationsListRoute(
                    onOpenApplication = {},
                    onOpenAccount = {},
                    viewModel = viewModel,
                )
            }
        }

        composeTestRule.onNodeWithText("Offer Role").assertIsDisplayed()
        composeTestRule.onNodeWithText("Applied Role").assertIsDisplayed()

        composeTestRule.onNodeWithTag("filter_chips_row").performScrollToKey("filter_chip_Offer")
        composeTestRule.onNodeWithTag("filter_chip_Offer").performClick()
        composeTestRule.onNodeWithText("Offer Role").assertIsDisplayed()
        composeTestRule.onNodeWithText("Applied Role").assertDoesNotExist()

        authRepo.setAuthState(AuthState.SignedOut(SignOutReason.TokenRejected))
        composeTestRule.waitForIdle()
        assertEquals(ApplicationsListUiState(isLoading = true), viewModel.uiState.value)
        composeTestRule.onNodeWithText("Offer Role").assertDoesNotExist()

        authRepo.setAuthState(AuthState.SignedIn("dev-2", "Pixel 9"))
        composeTestRule.waitForIdle()
        composeTestRule.onNodeWithTag("filter_chip_all").assertIsSelected()
        composeTestRule.onNodeWithText("Offer Role").assertIsDisplayed()
        composeTestRule.onNodeWithText("Applied Role").assertIsDisplayed()
    }

    @Test
    fun `ApplicationDetailRoute wired to ViewModel handles reactive NotFound, sign-out eviction, and disposal`() {
        val detail1 = ApplicationDetail(
            application = TestData.application(id = "app-1", roleTitle = "Detail Route Role"),
            contacts = emptyList(),
            linkedDocuments = emptyList(),
            linkedMeetings = emptyList(),
        )
        val appRepo = FakeRouteApplicationRepository().apply {
            detailFlow("app-1").value = detail1
        }
        val authRepo = FakeRouteAuthRepository(AuthState.SignedIn("dev-1", "Pixel 8"))
        val viewModel = ApplicationDetailViewModel(appRepo, authRepo)
        var showRoute by mutableStateOf(true)

        composeTestRule.setContent {
            CallReadyTheme {
                if (showRoute) {
                    ApplicationDetailRoute(
                        applicationId = "app-1",
                        onBack = { showRoute = false },
                        viewModel = viewModel,
                    )
                }
            }
        }

        composeTestRule.onNodeWithText("Detail Route Role").assertIsDisplayed()

        // Reactive deletion -> NotFound
        appRepo.detailFlow("app-1").value = null
        composeTestRule.waitForIdle()
        composeTestRule.onNodeWithText("Application not found").assertIsDisplayed()

        // Restored -> Loaded again
        appRepo.detailFlow("app-1").value = detail1
        composeTestRule.waitForIdle()
        composeTestRule.onNodeWithText("Detail Route Role").assertIsDisplayed()

        // Token rejection clears Loaded detail
        authRepo.setAuthState(AuthState.SignedOut(SignOutReason.TokenRejected))
        composeTestRule.waitForIdle()
        assertEquals(ApplicationDetailUiState.Loading, viewModel.uiState.value)

        // Re-sign-in without re-entering the route must not resurrect the evicted detail
        authRepo.setAuthState(AuthState.SignedIn("dev-1", "Pixel 8"))
        composeTestRule.waitForIdle()
        assertEquals(ApplicationDetailUiState.Loading, viewModel.uiState.value)

        // Re-entering ApplicationDetailRoute loads the detail; Back disposal clears selection
        showRoute = false
        composeTestRule.waitForIdle()
        showRoute = true
        composeTestRule.waitForIdle()
        composeTestRule.onNodeWithText("Detail Route Role").assertIsDisplayed()

        composeTestRule.onNodeWithContentDescription("Back").performClick()
        composeTestRule.waitForIdle()
        assertEquals(ApplicationDetailUiState.Loading, viewModel.uiState.value)
    }
}
