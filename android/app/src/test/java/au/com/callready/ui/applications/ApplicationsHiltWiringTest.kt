package au.com.callready.ui.applications

import android.os.Looper
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.ViewModelProvider
import androidx.test.core.app.ActivityScenario
import androidx.test.ext.junit.runners.AndroidJUnit4
import au.com.callready.MainActivity
import au.com.callready.ui.auth.AuthUiState
import au.com.callready.ui.auth.AuthViewModel
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.Shadows.shadowOf

/**
 * Runtime check of Hilt bindings for [ApplicationsListViewModel] and [ApplicationDetailViewModel]:
 * verifies [au.com.callready.data.applications.ApplicationRepository] and
 * [au.com.callready.data.auth.AuthRepository] connect through [MainActivity] and stay gated while
 * signed out.
 */
@RunWith(AndroidJUnit4::class)
class ApplicationsHiltWiringTest {

    @Test
    fun `MainActivity resolves ApplicationsListViewModel and ApplicationDetailViewModel via Hilt`() {
        ActivityScenario.launch(MainActivity::class.java).use { scenario ->
            assertEquals(Lifecycle.State.RESUMED, scenario.state)

            var authVm: AuthViewModel? = null
            var listVm: ApplicationsListViewModel? = null
            var detailVm: ApplicationDetailViewModel? = null
            val deadlineNanos = System.nanoTime() + 5_000_000_000L
            while (System.nanoTime() < deadlineNanos) {
                shadowOf(Looper.getMainLooper()).idle()
                scenario.onActivity { activity ->
                    val provider = ViewModelProvider(activity)
                    authVm = provider[AuthViewModel::class.java]
                    listVm = provider[ApplicationsListViewModel::class.java]
                    detailVm = provider[ApplicationDetailViewModel::class.java]
                }
                if (authVm?.uiState?.value !is AuthUiState.Loading) {
                    break
                }
                Thread.sleep(10)
            }

            assertTrue(authVm?.uiState?.value is AuthUiState.SignedOut)

            val listState = listVm?.uiState?.value
            assertNotNull(listState)
            assertTrue(listState!!.isLoading)
            assertTrue(listState.applications.isEmpty())
            assertEquals(ApplicationFilter.All, listState.selectedFilter)

            assertEquals(ApplicationDetailUiState.Loading, detailVm?.uiState?.value)
        }
    }
}
