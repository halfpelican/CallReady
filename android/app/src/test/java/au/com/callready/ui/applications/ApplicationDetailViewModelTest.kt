package au.com.callready.ui.applications

import app.cash.turbine.test
import au.com.callready.data.applications.ApplicationDetail
import au.com.callready.data.applications.ApplicationRepository
import au.com.callready.data.auth.AuthRepository
import au.com.callready.data.auth.AuthState
import au.com.callready.data.auth.SignInResult
import au.com.callready.data.auth.SignOutReason
import au.com.callready.data.local.entity.ApplicationEntity
import au.com.callready.testing.MainDispatcherRule
import au.com.callready.testing.TestData
import java.time.Instant
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.channels.BufferOverflow
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.MutableSharedFlow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.flowOf
import kotlinx.coroutines.test.advanceUntilIdle
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Rule
import org.junit.Test

@OptIn(ExperimentalCoroutinesApi::class)
class ApplicationDetailViewModelTest {

    @get:Rule
    val mainDispatcherRule = MainDispatcherRule()

    private class FakeDetailRepository : ApplicationRepository {
        private val detailFlows = mutableMapOf<String, MutableSharedFlow<ApplicationDetail?>>()

        fun flowFor(id: String): MutableSharedFlow<ApplicationDetail?> =
            detailFlows.getOrPut(id) {
                MutableSharedFlow(
                    replay = 1,
                    onBufferOverflow = BufferOverflow.DROP_OLDEST,
                )
            }

        suspend fun setDetail(id: String, detail: ApplicationDetail?) {
            flowFor(id).emit(detail)
        }

        override fun observeAllApplications(): Flow<List<ApplicationEntity>> = flowOf(emptyList())
        override fun observeLastSyncedAt(): Flow<Instant?> = flowOf(null)
        override fun observeApplicationDetail(applicationId: String): Flow<ApplicationDetail?> =
            flowFor(applicationId)
    }

    private class FakeAuthRepository(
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

    private fun detailFor(id: String, roleTitle: String): ApplicationDetail = ApplicationDetail(
        application = TestData.application(id = id, roleTitle = roleTitle),
        contacts = emptyList(),
        linkedDocuments = emptyList(),
        linkedMeetings = emptyList(),
    )

    @Test
    fun `loadApplication emits Loading then Loaded, switching IDs emits Loading before new detail`() = runTest {
        val repo = FakeDetailRepository()
        val authRepo = FakeAuthRepository()
        val detail1 = detailFor("app-1", "Role One")
        val detail2 = detailFor("app-2", "Role Two")
        repo.setDetail("app-1", detail1)

        val vm = ApplicationDetailViewModel(repo, authRepo)

        vm.uiState.test {
            assertEquals(ApplicationDetailUiState.Loading, awaitItem())

            vm.loadApplication("app-1")
            advanceUntilIdle()
            assertEquals(ApplicationDetailUiState.Loaded(detail1), awaitItem())

            // Reloading the same ID does not flicker back to Loading.
            vm.loadApplication("app-1")
            advanceUntilIdle()
            expectNoEvents()

            // Switching IDs emits Loading before the second application's emission arrives.
            vm.loadApplication("app-2")
            advanceUntilIdle()
            assertEquals(ApplicationDetailUiState.Loading, awaitItem())

            repo.setDetail("app-2", detail2)
            advanceUntilIdle()
            assertEquals(ApplicationDetailUiState.Loaded(detail2), awaitItem())

            cancelAndIgnoreRemainingEvents()
        }
    }

    @Test
    fun `missing ID and reactive deletion emit NotFound, and clearSelection returns to Loading`() = runTest {
        val repo = FakeDetailRepository()
        val authRepo = FakeAuthRepository()
        val detail1 = detailFor("app-1", "Role One")
        repo.setDetail("missing-id", null)
        repo.setDetail("app-1", detail1)

        val vm = ApplicationDetailViewModel(repo, authRepo)

        vm.uiState.test {
            assertEquals(ApplicationDetailUiState.Loading, awaitItem())

            vm.loadApplication("missing-id")
            advanceUntilIdle()
            assertEquals(ApplicationDetailUiState.NotFound, awaitItem())

            vm.loadApplication("app-1")
            advanceUntilIdle()
            assertEquals(ApplicationDetailUiState.Loading, awaitItem())
            assertEquals(ApplicationDetailUiState.Loaded(detail1), awaitItem())

            // Reactive deletion while open.
            repo.setDetail("app-1", null)
            advanceUntilIdle()
            assertEquals(ApplicationDetailUiState.NotFound, awaitItem())

            vm.clearSelection()
            advanceUntilIdle()
            assertEquals(ApplicationDetailUiState.Loading, awaitItem())

            cancelAndIgnoreRemainingEvents()
        }
    }

    @Test
    fun `background TokenRejected, UnreadableToken, and SignedOutByUser evict Loaded detail with no collector`() = runTest {
        val sensitiveDetail = ApplicationDetail(
            application = TestData.applicationWithEveryField().copy(id = "app-secret", isDemo = false),
            contacts = emptyList(),
            linkedDocuments = emptyList(),
            linkedMeetings = emptyList(),
        )

        for (reason in SignOutReason.entries) {
            val repo = FakeDetailRepository()
            repo.setDetail("app-secret", sensitiveDetail)
            val authRepo = FakeAuthRepository(AuthState.SignedIn("dev-1", "Pixel 8"))
            val vm = ApplicationDetailViewModel(repo, authRepo)

            // No UI collector attached: SharingStarted.Eagerly observes authState & loads detail.
            vm.loadApplication("app-secret")
            advanceUntilIdle()
            assertEquals(ApplicationDetailUiState.Loaded(sensitiveDetail), vm.uiState.value)

            // Transition to SignedOut with zero active UI collectors.
            authRepo.setAuthState(AuthState.SignedOut(reason))
            advanceUntilIdle()
            assertEquals(ApplicationDetailUiState.Loading, vm.uiState.value)

            // Re-signing in must not resurrect the prior session's detail.
            authRepo.setAuthState(AuthState.SignedIn("dev-2", "Pixel 9"))
            advanceUntilIdle()
            assertEquals(ApplicationDetailUiState.Loading, vm.uiState.value)
        }
    }

    @Test
    fun `same-session SignedIn update keeps loaded detail without resetting`() = runTest {
        val repo = FakeDetailRepository()
        val detail1 = detailFor("app-1", "Role One")
        repo.setDetail("app-1", detail1)
        val authRepo = FakeAuthRepository(AuthState.SignedIn("dev-1", "Pixel 8"))
        val vm = ApplicationDetailViewModel(repo, authRepo)

        vm.loadApplication("app-1")
        advanceUntilIdle()
        assertEquals(ApplicationDetailUiState.Loaded(detail1), vm.uiState.value)

        authRepo.setAuthState(AuthState.SignedIn("dev-1", "Pixel 8 Pro"))
        advanceUntilIdle()
        assertEquals(ApplicationDetailUiState.Loaded(detail1), vm.uiState.value)
    }
}
