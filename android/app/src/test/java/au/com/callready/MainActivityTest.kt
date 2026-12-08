package au.com.callready

import android.os.Looper
import android.view.WindowManager
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.ViewModelProvider
import androidx.test.core.app.ActivityScenario
import androidx.test.ext.junit.runners.AndroidJUnit4
import au.com.callready.ui.auth.AuthUiState
import au.com.callready.ui.auth.AuthViewModel
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.Shadows.shadowOf

/**
 * Runtime check of the Hilt wiring: the manifest Application, the @AndroidEntryPoint activity,
 * Hilt's ViewModel factory and repository bindings all connect, and [AuthViewModel] transitions
 * from Loading to SignedOut on a fresh install without touching AndroidKeyStore.
 */
@RunWith(AndroidJUnit4::class)
class MainActivityTest {

    @Test
    fun `MainActivity launches and Hilt supplies an AuthViewModel that reaches SignedOut with FLAG_SECURE`() {
        ActivityScenario.launch(MainActivity::class.java).use { scenario ->
            assertEquals(Lifecycle.State.RESUMED, scenario.state)

            var viewModel: AuthViewModel? = null
            var windowFlags = 0
            val deadlineNanos = System.nanoTime() + 5_000_000_000L
            while (System.nanoTime() < deadlineNanos) {
                shadowOf(Looper.getMainLooper()).idle()
                scenario.onActivity { activity ->
                    val vm = ViewModelProvider(activity)[AuthViewModel::class.java]
                    viewModel = vm
                    windowFlags = activity.window.attributes.flags
                }
                if (viewModel?.uiState?.value !is AuthUiState.Loading) {
                    break
                }
                Thread.sleep(10)
            }

            val finalState = viewModel?.uiState?.value
            assertTrue("Expected AuthUiState.SignedOut but got $finalState", finalState is AuthUiState.SignedOut)
            assertTrue(
                "SignInScreen must apply FLAG_SECURE while composed",
                (windowFlags and WindowManager.LayoutParams.FLAG_SECURE) != 0,
            )
        }
    }
}
