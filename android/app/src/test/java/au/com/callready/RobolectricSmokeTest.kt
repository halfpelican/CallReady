package au.com.callready

import android.content.Context
import android.os.Build
import androidx.test.core.app.ApplicationProvider
import androidx.test.ext.junit.runners.AndroidJUnit4
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith

/**
 * Proves Robolectric runs in this build (JDK, SDK level, merged manifest and resources),
 * so later JVM tests that need an Android Context (Room DAOs in S1-2) can rely on it.
 */
@RunWith(AndroidJUnit4::class)
class RobolectricSmokeTest {

    @Test
    fun `application context is the Hilt application from the manifest`() {
        val context = ApplicationProvider.getApplicationContext<Context>()

        assertTrue(
            "expected CallReadyApplication but got ${context.javaClass.name}",
            context is CallReadyApplication,
        )
        assertEquals("au.com.callready", context.packageName)
        assertEquals("CallReady", context.getString(R.string.app_name))
    }

    @Test
    fun `robolectric runs against the app targetSdk`() {
        val context = ApplicationProvider.getApplicationContext<Context>()

        assertEquals(context.applicationInfo.targetSdkVersion, Build.VERSION.SDK_INT)
    }
}
