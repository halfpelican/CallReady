package au.com.callready.di

import android.content.Context
import androidx.test.core.app.ApplicationProvider
import androidx.test.ext.junit.runners.AndroidJUnit4
import au.com.callready.data.demo.RoomDemoDataRepository
import au.com.callready.data.local.CallReadyDatabase
import au.com.callready.testing.DemoDataTesting.EXPECTED_LIVE_COUNT
import au.com.callready.testing.DemoDataTesting.EXPECTED_SUMMARY
import dagger.hilt.android.EntryPointAccessors
import java.time.Clock
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.test.runTest
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith

/**
 * Resolves the demo repository from the real application Hilt graph (as CallerMatchingModuleTest
 * does for the matcher) and runs it against the production database builder and the real assets.
 */
@RunWith(AndroidJUnit4::class)
class DemoDataModuleTest {

    private val context: Context = ApplicationProvider.getApplicationContext()
    private val entryPoint = EntryPointAccessors.fromApplication(context, DemoDataEntryPoint::class.java)
    private val databaseEntryPoint = EntryPointAccessors.fromApplication(context, DatabaseEntryPoint::class.java)
    private var database: CallReadyDatabase? = null

    @After
    fun closeDatabase() {
        database?.close()
    }

    @Test
    fun `the app graph provides the Room-backed repository and the device clock`() {
        assertTrue(entryPoint.demoDataRepository() is RoomDemoDataRepository)
        assertEquals(Clock.systemDefaultZone().zone, TimeModule.provideClock().zone)
    }

    @Test
    fun `nothing is loaded at app start, and the production repository loads and clears the bundled set`() = runTest {
        database = databaseEntryPoint.database()
        val applicationDao = databaseEntryPoint.applicationDao()
        // The app has started (Robolectric created CallReadyApplication); demo mode is not switched on by anything.
        assertEquals(emptyList<Any>(), applicationDao.observeAll().first())
        val repository = entryPoint.demoDataRepository()

        assertEquals(EXPECTED_SUMMARY, repository.load())
        assertEquals(EXPECTED_LIVE_COUNT, applicationDao.countLive())

        repository.clear()
        assertEquals(emptyList<Any>(), applicationDao.observeAll().first())
    }
}
