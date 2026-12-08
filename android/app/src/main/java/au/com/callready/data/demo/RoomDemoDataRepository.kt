package au.com.callready.data.demo

import androidx.room3.withWriteTransaction
import au.com.callready.data.local.CallReadyDatabase
import au.com.callready.di.IoDispatcher
import javax.inject.Inject
import kotlinx.coroutines.CoroutineDispatcher
import kotlinx.coroutines.withContext

/**
 * [DemoDataRepository] over the Room database.
 *
 * [load] works in two phases:
 *
 * 1. Read and check the whole set with [DemoDataReader] on [ioDispatcher] (file reads and
 *    libphonenumber must stay off the main thread). A broken set throws here, before any write.
 * 2. One write transaction: [deleteDemoApplications][au.com.callready.data.local.dao.ApplicationDao.deleteDemoApplications]
 *    first, then every application, contact, number and prep card, parents before children
 *    (foreign keys are enforced). If any insert fails, SQLite rolls the whole transaction back,
 *    including the delete, so the database is exactly as it was. Concurrent loads queue on Room's
 *    single writer, and each one deletes before it inserts, so there is never more than one copy.
 *
 * The rows arrive with their final demo ids, so plain inserts serve, and a demo id that somehow
 * met an existing row would fail the load instead of replacing it. The prep card has only an
 * upsert, which cannot meet an existing row here because its application was inserted a moment
 * earlier in the same transaction. Nothing uses REPLACE.
 *
 * Only these tables are written. The snapshot, match-score and call-log sections are checked by
 * the reader and never stored: nothing from demo mode enters the outbox (C-12).
 */
class RoomDemoDataRepository @Inject constructor(
    private val database: CallReadyDatabase,
    private val reader: DemoDataReader,
    @param:IoDispatcher private val ioDispatcher: CoroutineDispatcher,
) : DemoDataRepository {

    override suspend fun load(): DemoDataSummary = withContext(ioDispatcher) {
        val set = reader.read()
        database.withWriteTransaction {
            database.applicationDao().deleteDemoApplications()
            set.applications.forEach { insert(it) }
        }
        set.summary()
    }

    override suspend fun clear() = withContext(ioDispatcher) {
        database.applicationDao().deleteDemoApplications()
        Unit
    }

    /** Inserts one application, then its children. Must run in the transaction. */
    private suspend fun insert(demo: DemoApplication) {
        database.applicationDao().insert(demo.application)
        demo.prepCard?.let { database.prepCardDao().upsert(it) }
        for (contact in demo.contacts) {
            database.contactDao().insert(contact.contact)
            if (contact.phoneNumbers.isNotEmpty()) {
                database.phoneNumberDao().insertAll(contact.phoneNumbers)
            }
        }
    }
}
