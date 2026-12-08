package au.com.callready.data.local.dao

import android.database.sqlite.SQLiteConstraintException
import androidx.test.ext.junit.runners.AndroidJUnit4
import app.cash.turbine.test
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
class PrepCardDaoTest {

    @get:Rule
    val db = InMemoryDatabaseRule()

    private val dao get() = db.database.prepCardDao()

    private suspend fun newApplication(): String =
        TestData.application().also { db.database.applicationDao().insert(it) }.id

    @Test
    fun `a prep card reads back identically, with the JSON text untouched`() = runTest {
        val card = TestData.prepCard(newApplication())

        dao.upsert(card)

        assertEquals(card, dao.getForApplication(card.applicationId))
    }

    @Test
    fun `upsert regenerating a card replaces it in place`() = runTest {
        val applicationId = newApplication()
        dao.upsert(TestData.prepCard(applicationId))
        val regenerated = TestData.prepCard(applicationId).copy(
            json = """{"summary":"Synthetic summary, regenerated."}""",
            model = "demo-model-2",
            generatedAt = Instant.parse("2026-11-07T03:00:00Z"),
        )

        dao.upsert(regenerated)

        assertEquals(regenerated, dao.getForApplication(applicationId))
    }

    @Test
    fun `observe emits null, then the card, then null after the sync deletes it`() = runTest {
        val applicationId = newApplication()

        dao.observeForApplication(applicationId).test {
            assertNull(awaitItem())

            val card = TestData.prepCard(applicationId)
            dao.upsert(card)
            assertEquals(card, awaitItem())

            assertEquals(1, dao.deleteForApplication(applicationId))
            assertNull(awaitItem())
            cancelAndIgnoreRemainingEvents()
        }
    }

    @Test
    fun `deleteForApplication removes that application's card only`() = runTest {
        val doomed = newApplication().also { dao.upsert(TestData.prepCard(it)) }
        val kept = newApplication().also { dao.upsert(TestData.prepCard(it)) }

        dao.deleteForApplication(doomed)

        assertNull(dao.getForApplication(doomed))
        assertEquals(TestData.prepCard(kept), dao.getForApplication(kept))
    }

    @Test
    fun `a card for an application that is not cached is rejected`() = runTest {
        val error = runCatching { dao.upsert(TestData.prepCard(applicationId = "application-not-cached")) }.exceptionOrNull()

        assertTrue("expected a foreign key failure but got $error", error is SQLiteConstraintException)
    }
}
