package au.com.callready.testing

import android.content.Context
import androidx.room3.Room
import androidx.sqlite.driver.AndroidSQLiteDriver
import androidx.test.core.app.ApplicationProvider
import au.com.callready.data.local.CallReadyDatabase
import org.junit.rules.ExternalResource

/**
 * A fresh in-memory [CallReadyDatabase] per test, closed afterwards. Requires Robolectric
 * (`@RunWith(AndroidJUnit4::class)`), because [AndroidSQLiteDriver] uses the Android SQLite API.
 *
 * Same driver as production, so foreign keys, converters and SQL behave as on the phone. Queries
 * run on Room's default background dispatcher; `runTest` simply waits for them.
 */
class InMemoryDatabaseRule : ExternalResource() {

    lateinit var database: CallReadyDatabase
        private set

    override fun before() {
        val context = ApplicationProvider.getApplicationContext<Context>()
        database = Room.inMemoryDatabaseBuilder<CallReadyDatabase>(context)
            .setDriver(AndroidSQLiteDriver())
            .build()
    }

    override fun after() {
        database.close()
    }
}
