package au.com.callready

import android.os.Looper
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.ViewModelProvider
import androidx.test.core.app.ActivityScenario
import androidx.test.ext.junit.runners.AndroidJUnit4
import au.com.callready.ui.hello.HelloUiState
import au.com.callready.ui.hello.HelloViewModel
import org.junit.Assert.assertEquals
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.Shadows.shadowOf

/**
 * Runtime check of the Hilt wiring: the manifest Application, the @AndroidEntryPoint
 * activity, Hilt's ViewModel factory and the repository binding all connect, and the
 * hello screen's state flows from the real repository.
 */
@RunWith(AndroidJUnit4::class)
class MainActivityTest {

    @Test
    fun `MainActivity launches and Hilt supplies a HelloViewModel that reaches Ready`() {
        ActivityScenario.launch(MainActivity::class.java).use { scenario ->
            assertEquals(Lifecycle.State.RESUMED, scenario.state)

            // Let the composition subscribe to the ViewModel and the flow emit.
            shadowOf(Looper.getMainLooper()).idle()

            scenario.onActivity { activity ->
                // Same owner and key as hiltViewModel() in HelloRoute, so this is that instance.
                val viewModel = ViewModelProvider(activity)[HelloViewModel::class.java]
                assertEquals(
                    HelloUiState.Ready(versionName = BuildConfig.VERSION_NAME),
                    viewModel.uiState.value,
                )
            }
        }
    }
}
