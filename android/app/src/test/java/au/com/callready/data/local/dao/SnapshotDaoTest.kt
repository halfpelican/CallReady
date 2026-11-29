package au.com.callready.data.local.dao

import android.database.sqlite.SQLiteConstraintException
import androidx.test.ext.junit.runners.AndroidJUnit4
import app.cash.turbine.test
import au.com.callready.data.local.entity.SnapshotEntity
import au.com.callready.testing.InMemoryDatabaseRule
import au.com.callready.testing.TestData
import java.time.Instant
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class SnapshotDaoTest {

    @get:Rule
    val db = InMemoryDatabaseRule()

    private val dao get() = db.database.snapshotDao()

    private suspend fun newApplication(): Long = db.database.applicationDao().insert(TestData.application())

    @Test
    fun `a snapshot with every field set reads back identically`() = runTest {
        val snapshot = TestData.snapshot(newApplication())

        dao.upsert(snapshot)

        assertEquals(snapshot, dao.getForApplication(snapshot.applicationId))
    }

    @Test
    fun `a snapshot without resume or cover letter files reads back with nulls`() = runTest {
        val snapshot = SnapshotEntity(
            applicationId = newApplication(),
            adText = "Synthetic ad text.",
            capturedAt = Instant.parse("2026-11-04T01:30:00Z"),
        )

        dao.upsert(snapshot)
        val readBack = dao.getForApplication(snapshot.applicationId)!!

        assertNull(readBack.resumePath)
        assertNull(readBack.coverLetterPath)
        assertEquals(snapshot, readBack)
    }

    @Test
    fun `upsert replaces the application's snapshot in place, keeping one row`() = runTest {
        val applicationId = newApplication()
        dao.upsert(TestData.snapshot(applicationId))
        val replacement = TestData.snapshot(applicationId).copy(
            adText = "Synthetic ad text, second capture.",
            coverLetterPath = null,
            capturedAt = Instant.parse("2026-11-06T04:00:00Z"),
        )

        dao.upsert(replacement)

        assertEquals(replacement, dao.getForApplication(applicationId))
    }

    @Test
    fun `observe emits null, then the snapshot, then null after delete`() = runTest {
        val applicationId = newApplication()

        dao.observeForApplication(applicationId).test {
            assertNull(awaitItem())

            val snapshot = TestData.snapshot(applicationId)
            dao.upsert(snapshot)
            assertEquals(snapshot, awaitItem())

            assertEquals(1, dao.delete(snapshot))
            assertNull(awaitItem())
            cancelAndIgnoreRemainingEvents()
        }
    }

    @Test
    fun `a snapshot for an application that does not exist is rejected`() = runTest {
        val error = runCatching { dao.upsert(TestData.snapshot(applicationId = 999)) }.exceptionOrNull()

        assertTrue("expected a foreign key failure but got $error", error is SQLiteConstraintException)
        assertNull(dao.getForApplication(999))
    }
}
