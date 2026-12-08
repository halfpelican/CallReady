package au.com.callready.di

import android.content.Context
import android.database.sqlite.SQLiteConstraintException
import androidx.test.core.app.ApplicationProvider
import androidx.test.ext.junit.runners.AndroidJUnit4
import au.com.callready.data.local.CallReadyDatabase
import au.com.callready.data.local.RoomReadTransactionRunner
import au.com.callready.data.local.RoomWriteTransactionRunner
import au.com.callready.testing.TestData
import dagger.hilt.android.EntryPointAccessors
import kotlinx.coroutines.test.runTest
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertSame
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith

/**
 * Resolves the database bindings from the real application Hilt graph (the CallReadyApplication
 * that Robolectric starts from the manifest), not from a test double. This proves DatabaseModule
 * is installed and that the production builder (file-backed, framework driver) opens a working
 * database with foreign keys on.
 */
@RunWith(AndroidJUnit4::class)
class DatabaseModuleTest {

    private val context: Context = ApplicationProvider.getApplicationContext()
    private val entryPoint = EntryPointAccessors.fromApplication(context, DatabaseEntryPoint::class.java)
    private var database: CallReadyDatabase? = null

    @After
    fun closeDatabase() {
        database?.close()
    }

    @Test
    fun `the database, every DAO and the read transactions resolve as singletons from the app graph`() {
        val db = entryPoint.database().also { database = it }

        assertSame(db, entryPoint.database())
        assertSame(db.applicationDao(), entryPoint.applicationDao())
        assertSame(db.contactDao(), entryPoint.contactDao())
        assertSame(db.phoneNumberDao(), entryPoint.phoneNumberDao())
        assertSame(db.prepCardDao(), entryPoint.prepCardDao())
        assertSame(db.linkedDocumentDao(), entryPoint.linkedDocumentDao())
        assertSame(db.linkedMeetingDao(), entryPoint.linkedMeetingDao())
        assertSame(db.callLogDao(), entryPoint.callLogDao())
        assertSame(db.syncStateDao(), entryPoint.syncStateDao())
        assertTrue(entryPoint.readTransactionRunner() is RoomReadTransactionRunner)
        assertSame(entryPoint.readTransactionRunner(), entryPoint.readTransactionRunner())
        assertTrue(entryPoint.writeTransactionRunner() is RoomWriteTransactionRunner)
        assertSame(entryPoint.writeTransactionRunner(), entryPoint.writeTransactionRunner())
    }

    @Test
    fun `the production database opens, answers the call-path queries and enforces foreign keys`() = runTest {
        database = entryPoint.database()

        assertEquals(0, entryPoint.applicationDao().countLive())
        assertEquals(emptyList<Any>(), entryPoint.contactDao().findByE164(TestData.MOBILE_1))
        assertNull("a new install has never synced", entryPoint.syncStateDao().get())

        val error = runCatching { entryPoint.contactDao().insert(TestData.contact(applicationId = "application-not-cached")) }
            .exceptionOrNull()
        assertTrue("expected a foreign key failure but got $error", error is SQLiteConstraintException)
    }

    @Test
    fun `the production database runs a read transaction`() = runTest {
        database = entryPoint.database()

        val count = entryPoint.readTransactionRunner().inReadTransaction { entryPoint.applicationDao().countLive() }

        assertEquals(0, count)
    }

    @Test
    fun `the production database runs a write transaction`() = runTest {
        database = entryPoint.database()

        val deleted = entryPoint.writeTransactionRunner().inWriteTransaction {
            entryPoint.syncStateDao().clear()
        }

        assertEquals(0, deleted)
    }
}
