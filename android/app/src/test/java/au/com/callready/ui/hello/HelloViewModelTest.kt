package au.com.callready.ui.hello

import app.cash.turbine.test
import au.com.callready.BuildConfig
import au.com.callready.data.appinfo.AppInfo
import au.com.callready.data.appinfo.AppInfoRepository
import au.com.callready.data.appinfo.BuildConfigAppInfoRepository
import au.com.callready.testing.MainDispatcherRule
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.MutableSharedFlow
import kotlinx.coroutines.test.runCurrent
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Rule
import org.junit.Test

class HelloViewModelTest {

    @get:Rule
    val mainDispatcherRule = MainDispatcherRule()

    /** Test double: the test decides when (and whether) app info arrives. */
    private class FakeAppInfoRepository : AppInfoRepository {
        private val flow = MutableSharedFlow<AppInfo>(replay = 1)
        override fun appInfo(): Flow<AppInfo> = flow
        suspend fun emit(info: AppInfo) = flow.emit(info)
    }

    @OptIn(ExperimentalCoroutinesApi::class)
    @Test
    fun `state is Loading before the repository emits`() = runTest {
        val viewModel = HelloViewModel(FakeAppInfoRepository())

        viewModel.uiState.test {
            assertEquals(HelloUiState.Loading, awaitItem())
            // Run the queued stateIn upstream so it is really collecting the repository;
            // expectNoEvents() does not suspend, so without this it would prove nothing.
            runCurrent()
            expectNoEvents()
        }
    }

    @Test
    fun `state moves from Loading to Ready when the repository emits`() = runTest {
        val repository = FakeAppInfoRepository()
        val viewModel = HelloViewModel(repository)

        viewModel.uiState.test {
            assertEquals(HelloUiState.Loading, awaitItem())

            repository.emit(AppInfo(versionName = "9.9-test"))

            assertEquals(HelloUiState.Ready(versionName = "9.9-test"), awaitItem())
        }
    }

    @Test
    fun `with the real repository the state shows the BuildConfig version`() = runTest {
        val viewModel = HelloViewModel(BuildConfigAppInfoRepository())

        viewModel.uiState.test {
            assertEquals(HelloUiState.Loading, awaitItem())
            assertEquals(HelloUiState.Ready(versionName = BuildConfig.VERSION_NAME), awaitItem())
        }
    }
}
