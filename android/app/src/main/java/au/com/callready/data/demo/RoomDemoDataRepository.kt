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
 * 2. One write transaction: [deleteAllDemoData][au.com.callready.data.local.dao.ApplicationDao.deleteAllDemoData]
 *    first, then every row, parents before children (foreign keys are enforced). If any insert
 *    fails, SQLite rolls the whole transaction back, including the delete, so the database is
 *    exactly as it was. Concurrent loads queue on Room's single writer connection, and each one
 *    deletes before it inserts, so there is never more than one copy of the set.
 *
 * Plain inserts for the tables with generated ids; the one-per-application tables (snapshot, prep
 * card, match score) only have upserts, which cannot meet an existing row here because their
 * application was inserted a moment earlier in the same transaction. Nothing uses REPLACE.
 *
 * [clear] calls only `deleteAllDemoData()`, never its two halves, so demo call logs are deleted
 * while they can still be told apart from real ones.
 */
class RoomDemoDataRepository @Inject constructor(
    private val database: CallReadyDatabase,
    private val reader: DemoDataReader,
    @param:IoDispatcher private val ioDispatcher: CoroutineDispatcher,
) : DemoDataRepository {

    override suspend fun load(): DemoDataSummary = withContext(ioDispatcher) {
        val set = reader.read()
        database.withWriteTransaction {
            database.applicationDao().deleteAllDemoData()
            set.applications.forEach { insert(it) }
        }
        set.summary()
    }

    override suspend fun clear() = withContext(ioDispatcher) {
        database.applicationDao().deleteAllDemoData()
    }

    /** Inserts one application, then its children with the generated ids. Must run in the transaction. */
    private suspend fun insert(demo: DemoApplication) {
        val applicationId = database.applicationDao().insert(demo.application)
        demo.snapshot?.let { database.snapshotDao().upsert(it.copy(applicationId = applicationId)) }
        demo.prepCard?.let { database.prepCardDao().upsert(it.copy(applicationId = applicationId)) }
        demo.matchScore?.let { database.matchScoreDao().upsert(it.copy(applicationId = applicationId)) }
        for (contact in demo.contacts) {
            val contactId = database.contactDao().insert(contact.contact.copy(applicationId = applicationId))
            if (contact.phoneNumbers.isNotEmpty()) {
                database.phoneNumberDao().insertAll(contact.phoneNumbers.map { it.copy(contactId = contactId) })
            }
        }
        for (callLog in demo.callLogs) {
            database.callLogDao().insert(callLog.copy(applicationId = applicationId))
        }
    }
}
