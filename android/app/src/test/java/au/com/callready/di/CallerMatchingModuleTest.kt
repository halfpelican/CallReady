package au.com.callready.di

import android.content.Context
import androidx.test.core.app.ApplicationProvider
import androidx.test.ext.junit.runners.AndroidJUnit4
import au.com.callready.data.caller.CallerMatch
import au.com.callready.data.caller.LocalCallerMatcher
import au.com.callready.data.local.CallReadyDatabase
import au.com.callready.testing.TestData
import dagger.hilt.android.EntryPointAccessors
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.test.runTest
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertSame
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith

/**
 * Resolves the caller matcher from the real application Hilt graph (as DatabaseModuleTest does
 * for the database), and runs it against the production database builder.
 */
@RunWith(AndroidJUnit4::class)
class CallerMatchingModuleTest {

    private val context: Context = ApplicationProvider.getApplicationContext()
    private val entryPoint = EntryPointAccessors.fromApplication(context, CallerMatchingEntryPoint::class.java)
    private val databaseEntryPoint = EntryPointAccessors.fromApplication(context, DatabaseEntryPoint::class.java)
    private var database: CallReadyDatabase? = null

    @After
    fun closeDatabase() {
        database?.close()
    }

    @Test
    fun `the app graph provides the Room-backed matcher on the IO dispatcher`() {
        assertTrue(entryPoint.callerMatcher() is LocalCallerMatcher)
        // The @IoDispatcher binding the matcher receives; Dispatchers.IO keeps libphonenumber off the main thread.
        assertSame(Dispatchers.IO, DispatchersModule.provideIoDispatcher())
    }

    @Test
    fun `the production matcher answers from the production database`() = runTest {
        database = databaseEntryPoint.database()
        val matcher = entryPoint.callerMatcher()
        assertEquals(CallerMatch.Silent, matcher.match(null))

        val application = TestData.application().also { databaseEntryPoint.applicationDao().insert(it) }
        val contact = TestData.contact(application.id).also { databaseEntryPoint.contactDao().insert(it) }
        databaseEntryPoint.phoneNumberDao().insertAll(listOf(TestData.phoneNumber(contact.id, TestData.LANDLINE_1)))

        // Written differently from the stored +61255500100, so this only matches if the graph's
        // matcher normalises with the real libphonenumber normaliser.
        val saved = matcher.match("+61 2 5550 0100")
        val unknown = matcher.match(TestData.UNSAVED_NUMBER)

        assertEquals(application.id, (saved as CallerMatch.SavedContact).application.id)
        assertEquals(CallerMatch.PossibleRecruiter(liveApplicationCount = 1, e164 = TestData.UNSAVED_NUMBER), unknown)
    }
}
