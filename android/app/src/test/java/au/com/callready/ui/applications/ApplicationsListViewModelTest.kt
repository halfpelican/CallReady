package au.com.callready.ui.applications

import app.cash.turbine.test
import au.com.callready.data.applications.ApplicationDetail
import au.com.callready.data.applications.ApplicationRepository
import au.com.callready.data.auth.AuthRepository
import au.com.callready.data.auth.AuthState
import au.com.callready.data.auth.SignInResult
import au.com.callready.data.auth.SignOutReason
import au.com.callready.data.local.entity.ApplicationEntity
import au.com.callready.data.local.entity.ApplicationStatus
import au.com.callready.testing.MainDispatcherRule
import au.com.callready.testing.TestData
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
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test

@OptIn(ExperimentalCoroutinesApi::class)
class ApplicationsListViewModelTest {

    @get:Rule
    val mainDispatcherRule = MainDispatcherRule()

    private class FakeApplicationRepository : ApplicationRepository {
        val applications = MutableStateFlow<List<ApplicationEntity>>(emptyList())
        val lastSyncedAt = MutableStateFlow<Instant?>(null)

        override fun observeAllApplications(): Flow<List<ApplicationEntity>> = applications
        override fun observeLastSyncedAt(): Flow<Instant?> = lastSyncedAt
        override fun observeApplicationDetail(applicationId: String): Flow<ApplicationDetail?> = flowOf(null)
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

    @Test
    fun `empty repository transitions Loading to NEVER_SYNCED then SYNCED_EMPTY when synced`() = runTest {
        val repo = FakeApplicationRepository()
        val authRepo = FakeAuthRepository()
        val vm = ApplicationsListViewModel(repo, authRepo)

        vm.uiState.test {
            assertTrue(awaitItem().isLoading)
            advanceUntilIdle()

            val neverSynced = awaitItem()
            assertEquals(false, neverSynced.isLoading)
            assertEquals(ApplicationsEmptyReason.NEVER_SYNCED, neverSynced.emptyReason)
            assertEquals(0, neverSynced.totalCachedCount)
            assertEquals(0, neverSynced.liveCount)
            assertNull(neverSynced.lastSyncedAt)

            val syncTime = Instant.parse("2026-12-08T08:30:00Z")
            repo.lastSyncedAt.value = syncTime
            val syncedEmpty = awaitItem()
            assertEquals(ApplicationsEmptyReason.SYNCED_EMPTY, syncedEmpty.emptyReason)
            assertEquals(syncTime, syncedEmpty.lastSyncedAt)

            cancelAndIgnoreRemainingEvents()
        }
    }

    @Test
    fun `cached applications stay visible even when lastSyncedAt is null`() = runTest {
        val repo = FakeApplicationRepository().apply {
            applications.value = listOf(
                TestData.application(id = "demo-1", isDemo = true, status = ApplicationStatus.APPLIED),
            )
            lastSyncedAt.value = null
        }
        val authRepo = FakeAuthRepository()
        val vm = ApplicationsListViewModel(repo, authRepo)

        vm.uiState.test {
            assertTrue(awaitItem().isLoading)
            advanceUntilIdle()

            val state = awaitItem()
            assertNull(state.emptyReason)
            assertEquals(listOf("demo-1"), state.applications.map { it.id })
            assertNull(state.lastSyncedAt)

            cancelAndIgnoreRemainingEvents()
        }
    }

    @Test
    fun `filters All, Live, every ApplicationStatus, showLiveApplications, and preserves repository order`() = runTest {
        val byStatusApps = ApplicationStatus.entries.mapIndexed { index, status ->
            TestData.application(
                id = "app-$index-${status.storedValue}",
                roleTitle = "Role ${status.storedValue}",
                status = status,
            )
        }
        val unknownStatusApp = TestData.application(
            id = "app-unknown-status",
            roleTitle = "Role Unknown",
            status = null,
        )
        // Intentionally preserve reverse/arbitrary DAO order to verify no client re-sorting.
        val allInOrder = listOf(unknownStatusApp) + byStatusApps.reversed()

        val repo = FakeApplicationRepository().apply {
            applications.value = allInOrder
            lastSyncedAt.value = Instant.parse("2026-12-08T08:30:00Z")
        }
        val authRepo = FakeAuthRepository()
        val vm = ApplicationsListViewModel(repo, authRepo)

        vm.uiState.test {
            assertTrue(awaitItem().isLoading)
            advanceUntilIdle()

            val allState = awaitItem()
            assertEquals(ApplicationFilter.All, allState.selectedFilter)
            assertEquals(allInOrder.map { it.id }, allState.applications.map { it.id })
            assertEquals(9, allState.totalCachedCount)
            assertEquals(3, allState.liveCount)
            assertNull(allState.emptyReason)

            vm.showLiveApplications()
            val liveState = awaitItem()
            assertEquals(ApplicationFilter.Live, liveState.selectedFilter)
            val expectedLiveIds = allInOrder.filter { it.status?.isLive == true }.map { it.id }
            assertEquals(expectedLiveIds, liveState.applications.map { it.id })
            assertTrue("app-unknown-status" !in liveState.applications.map { it.id })

            for (status in ApplicationStatus.entries) {
                vm.selectFilter(ApplicationFilter.ByStatus(status))
                val filtered = awaitItem()
                assertEquals(listOf("app-${status.ordinal}-${status.storedValue}"), filtered.applications.map { it.id })
                assertNull(filtered.emptyReason)
            }

            // Now remove OFFER from repository while OFFER filter is selected -> NO_FILTER_MATCH.
            vm.selectFilter(ApplicationFilter.ByStatus(ApplicationStatus.OFFER))
            advanceUntilIdle()
            assertEquals(1, awaitItem().applications.size)

            repo.applications.value = allInOrder.filter { it.status != ApplicationStatus.OFFER }
            advanceUntilIdle()
            val noMatch = awaitItem()
            assertTrue(noMatch.applications.isEmpty())
            assertEquals(8, noMatch.totalCachedCount)
            assertEquals(ApplicationsEmptyReason.NO_FILTER_MATCH, noMatch.emptyReason)

            cancelAndIgnoreRemainingEvents()
        }
    }

    @Test
    fun `background sign-out, TokenRejected, and UnreadableToken drop apps and reset filter with no collector`() = runTest {
        val offerApp = TestData.application(id = "app-offer", roleTitle = "Offer Role", status = ApplicationStatus.OFFER)
        val appliedApp = TestData.application(id = "app-applied", roleTitle = "Applied Role", status = ApplicationStatus.APPLIED)

        for (reason in SignOutReason.entries) {
            val repo = FakeApplicationRepository().apply {
                applications.value = listOf(offerApp, appliedApp)
                lastSyncedAt.value = Instant.parse("2026-12-08T08:30:00Z")
            }
            val authRepo = FakeAuthRepository(AuthState.SignedIn("dev-1", "Pixel 8"))
            val vm = ApplicationsListViewModel(repo, authRepo)
            advanceUntilIdle()

            // No UI collector attached: select a non-default filter and confirm filtered state.
            vm.selectFilter(ApplicationFilter.ByStatus(ApplicationStatus.OFFER))
            advanceUntilIdle()
            assertEquals(ApplicationFilter.ByStatus(ApplicationStatus.OFFER), vm.uiState.value.selectedFilter)
            assertEquals(listOf("app-offer"), vm.uiState.value.applications.map { it.id })

            // Transition to SignedOut with no active UI collector.
            authRepo.setAuthState(AuthState.SignedOut(reason))
            advanceUntilIdle()
            assertEquals(ApplicationsListUiState(isLoading = true), vm.uiState.value)
            assertTrue(vm.uiState.value.applications.isEmpty())
            assertEquals(ApplicationFilter.All, vm.uiState.value.selectedFilter)

            // Re-signing in starts cleanly on ApplicationFilter.All and never flashes prior-session filtered state.
            authRepo.setAuthState(AuthState.SignedIn("dev-2", "Pixel 9"))
            advanceUntilIdle()
            assertFalse(vm.uiState.value.isLoading)
            assertEquals(ApplicationFilter.All, vm.uiState.value.selectedFilter)
            assertEquals(listOf("app-offer", "app-applied"), vm.uiState.value.applications.map { it.id })
        }
    }

    @Test
    fun `selectedFilter stays preserved across same-session SignedIn updates and stays gated while signed out`() = runTest {
        val repo = FakeApplicationRepository().apply {
            applications.value = listOf(
                TestData.application(id = "app-live", status = ApplicationStatus.APPLIED),
                TestData.application(id = "app-draft", status = ApplicationStatus.DRAFT, appliedOn = null),
            )
            lastSyncedAt.value = Instant.parse("2026-12-08T08:30:00Z")
        }
        val authRepo = FakeAuthRepository(AuthState.Loading)
        val vm = ApplicationsListViewModel(repo, authRepo)
        advanceUntilIdle()

        // Never exposes cached applications while Loading or SignedOut.
        assertEquals(ApplicationsListUiState(isLoading = true), vm.uiState.value)
        authRepo.setAuthState(AuthState.SignedOut(null))
        advanceUntilIdle()
        assertEquals(ApplicationsListUiState(isLoading = true), vm.uiState.value)

        // Sign in and choose Live filter.
        authRepo.setAuthState(AuthState.SignedIn("dev-1", "Pixel 8"))
        advanceUntilIdle()
        vm.showLiveApplications()
        advanceUntilIdle()
        assertEquals(ApplicationFilter.Live, vm.uiState.value.selectedFilter)
        assertEquals(listOf("app-live"), vm.uiState.value.applications.map { it.id })

        // Same-session SignedIn update (e.g. deviceName update) preserves selectedFilter.
        authRepo.setAuthState(AuthState.SignedIn("dev-1", "Pixel 8 Pro"))
        advanceUntilIdle()
        assertEquals(ApplicationFilter.Live, vm.uiState.value.selectedFilter)
        assertEquals(listOf("app-live"), vm.uiState.value.applications.map { it.id })
    }
}
