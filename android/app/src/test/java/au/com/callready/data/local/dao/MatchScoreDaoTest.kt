package au.com.callready.data.local.dao

import android.database.sqlite.SQLiteConstraintException
import androidx.test.ext.junit.runners.AndroidJUnit4
import app.cash.turbine.test
import au.com.callready.data.local.entity.MatchScoreEntity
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
class MatchScoreDaoTest {

    @get:Rule
    val db = InMemoryDatabaseRule()

    private val dao get() = db.database.matchScoreDao()

    private suspend fun newApplication(): Long = db.database.applicationDao().insert(TestData.application())

    @Test
    fun `a match score with skill lists reads back identically`() = runTest {
        val score = TestData.matchScore(newApplication())

        dao.upsert(score)

        assertEquals(score, dao.getForApplication(score.applicationId))
    }

    @Test
    fun `empty skill lists read back as empty lists, not null`() = runTest {
        val score = MatchScoreEntity(
            applicationId = newApplication(),
            score = 0,
            matchedSkills = emptyList(),
            missingSkills = emptyList(),
            method = "tfidf-v1",
            computedAt = Instant.parse("2026-11-05T02:05:00Z"),
        )

        dao.upsert(score)
        val readBack = dao.getForApplication(score.applicationId)!!

        assertEquals(emptyList<String>(), readBack.matchedSkills)
        assertEquals(emptyList<String>(), readBack.missingSkills)
    }

    @Test
    fun `upsert rescoring replaces the score in place`() = runTest {
        val applicationId = newApplication()
        dao.upsert(TestData.matchScore(applicationId))
        val rescored = TestData.matchScore(applicationId).copy(
            score = 85,
            matchedSkills = listOf("SQL", "Python", "FHIR"),
            missingSkills = emptyList(),
            method = "embeddings-v2",
            computedAt = Instant.parse("2026-11-08T05:00:00Z"),
        )

        dao.upsert(rescored)

        assertEquals(rescored, dao.getForApplication(applicationId))
    }

    @Test
    fun `observe emits null, then the score, then null after delete`() = runTest {
        val applicationId = newApplication()

        dao.observeForApplication(applicationId).test {
            assertNull(awaitItem())

            val score = TestData.matchScore(applicationId)
            dao.upsert(score)
            assertEquals(score, awaitItem())

            assertEquals(1, dao.delete(score))
            assertNull(awaitItem())
            cancelAndIgnoreRemainingEvents()
        }
    }

    @Test
    fun `a score for an application that does not exist is rejected`() = runTest {
        val error = runCatching { dao.upsert(TestData.matchScore(applicationId = 999)) }.exceptionOrNull()

        assertTrue("expected a foreign key failure but got $error", error is SQLiteConstraintException)
    }
}
