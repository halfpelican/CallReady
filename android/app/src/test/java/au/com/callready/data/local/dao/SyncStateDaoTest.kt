package au.com.callready.data.local.dao

import androidx.test.ext.junit.runners.AndroidJUnit4
import app.cash.turbine.test
import au.com.callready.data.local.entity.SyncStateEntity
import au.com.callready.testing.InMemoryDatabaseRule
import au.com.callready.testing.TestData
import au.com.callready.testing.longValue
import java.time.Instant
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith

/** C-12, "Sync state": "never synced" must differ from "synced, no applications". */
@RunWith(AndroidJUnit4::class)
class SyncStateDaoTest {

    @get:Rule
    val db = InMemoryDatabaseRule()

    private val dao get() = db.database.syncStateDao()

    @Test
    fun `a new database has never synced`() = runTest {
        assertNull(dao.get())
    }

    @Test
    fun `synced with no applications is told apart from never synced`() = runTest {
        val neverSynced = dao.get()

        dao.upsert(TestData.syncState(Instant.parse("2026-12-01T08:30:00Z")))

        assertNull(neverSynced)
        assertEquals(Instant.parse("2026-12-01T08:30:00Z"), dao.get()!!.lastSucceededAt)
        assertEquals(emptyList<String>(), db.database.applicationDao().syncedIds())
    }

    @Test
    fun `each successful sync replaces the one row`() = runTest {
        dao.upsert(TestData.syncState(Instant.parse("2026-12-01T08:30:00Z")))
        dao.upsert(TestData.syncState(Instant.parse("2026-12-01T09:45:00Z")))

        assertEquals(SyncStateEntity(Instant.parse("2026-12-01T09:45:00Z")), dao.get())
        assertEquals(1, db.database.longValue("SELECT COUNT(*) FROM sync_state"))
        assertEquals(SyncStateEntity.ONLY_ROW, dao.get()!!.id)
    }

    @Test
    fun `clear goes back to never synced`() = runTest {
        dao.upsert(TestData.syncState())

        assertEquals(1, dao.clear())

        assertNull(dao.get())
    }

    @Test
    fun `observe emits never synced, then each success, then never synced after clear`() = runTest {
        dao.observe().test {
            assertNull(awaitItem())

            dao.upsert(TestData.syncState(Instant.parse("2026-12-01T08:30:00Z")))
            assertNotNull(awaitItem())

            dao.upsert(TestData.syncState(Instant.parse("2026-12-01T09:45:00Z")))
            assertEquals(Instant.parse("2026-12-01T09:45:00Z"), awaitItem()!!.lastSucceededAt)

            dao.clear()
            assertNull(awaitItem())
            cancelAndIgnoreRemainingEvents()
        }
    }
}
