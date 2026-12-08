package au.com.callready.testing

import android.content.Context
import androidx.room3.useReaderConnection
import androidx.test.core.app.ApplicationProvider
import au.com.callready.data.demo.AssetDemoDataSource
import au.com.callready.data.demo.DemoDataReader
import au.com.callready.data.demo.DemoDataSource
import au.com.callready.data.demo.DemoDataSummary
import au.com.callready.data.demo.RoomDemoDataRepository
import au.com.callready.data.local.CallReadyDatabase
import au.com.callready.data.local.entity.ApplicationStatus
import au.com.callready.data.phone.PhoneNumberNormaliser
import java.io.File
import java.time.Clock
import java.time.Instant
import java.time.ZoneId
import java.util.concurrent.CopyOnWriteArrayList
import kotlinx.coroutines.CoroutineDispatcher
import kotlinx.coroutines.test.StandardTestDispatcher
import kotlinx.coroutines.test.TestScope

/** Helpers for the demo-data tests (S1-5, S4-1). */
object DemoDataTesting {

    val MELBOURNE: ZoneId = ZoneId.of("Australia/Melbourne")

    /** 12:00 on 10 March 2030 in Melbourne (daylight saving time, UTC+11). */
    val FIXED_CLOCK: Clock = Clock.fixed(Instant.parse("2030-03-10T01:00:00Z"), MELBOURNE)

    /**
     * What the bundled set inserts, by table, every table of the database included. Update
     * together with demo-data/demo-set.json. Nothing from demo mode enters the outbox (call_log),
     * and a load never writes the sync state or linked titles.
     */
    val EXPECTED_ROWS: Map<String, Long> = mapOf(
        "application" to 9,
        "contact" to 7,
        "phone_number" to 6,
        "prep_card" to 2,
        "linked_document" to 0,
        "linked_meeting" to 0,
        "call_log" to 0,
        "sync_state" to 0,
    )

    val EXPECTED_SUMMARY = DemoDataSummary(
        applications = 9,
        contacts = 7,
        phoneNumbers = 6,
        prepCards = 2,
    )

    /** Live demo applications: Interview, Contacted and two Applied. */
    const val EXPECTED_LIVE_COUNT = 4

    /** An ACMA fiction number that the demo set never saves (the README's "unknown caller"). */
    const val UNSAVED_DEMO_NUMBER = "0491 570 006"

    /** Every table of the database. DatabaseSchemaTest holds this equal to the real schema. */
    val TABLES: List<String> = EXPECTED_ROWS.keys.toList()

    /** The real bundled assets (Robolectric serves the merged debug assets). */
    fun assetDemoDataSource(): AssetDemoDataSource =
        AssetDemoDataSource(ApplicationProvider.getApplicationContext<Context>())

    fun reader(
        source: DemoDataSource = assetDemoDataSource(),
        clock: Clock = FIXED_CLOCK,
        normaliser: PhoneNumberNormaliser = libPhoneNumberNormaliser(),
    ): DemoDataReader = DemoDataReader(source, normaliser, clock)

    fun TestScope.repository(
        database: CallReadyDatabase,
        source: DemoDataSource = assetDemoDataSource(),
        clock: Clock = FIXED_CLOCK,
        dispatcher: CoroutineDispatcher = StandardTestDispatcher(testScheduler),
    ): RoomDemoDataRepository = RoomDemoDataRepository(database, reader(source, clock), dispatcher)

    /**
     * The repo's raw demo-data/ directory. Gradle passes it as `callready.demoDataDir`; when a test
     * runs some other way, it is found by walking up from the working directory.
     */
    fun rawDemoDataDirectory(): File {
        System.getProperty("callready.demoDataDir")?.let { return File(it) }
        var dir: File? = File(System.getProperty("user.dir") ?: ".").absoluteFile
        while (dir != null) {
            val candidate = File(dir, "demo-data")
            if (File(candidate, DemoDataReader.MANIFEST).isFile) return candidate
            dir = dir.parentFile
        }
        error("demo-data/ not found: run the tests through Gradle, or from inside the repository")
    }

    /** Raw files that the build bundles: every .json and .txt under demo-data/, by relative path. */
    fun rawBundledFiles(): Map<String, File> {
        val root = rawDemoDataDirectory()
        return root.walkTopDown()
            .filter { it.isFile && it.extension in setOf("json", "txt") }
            .associateBy { it.relativeTo(root).invariantSeparatorsPath }
    }
}

/** Serves the real files except the ones in [overrides] (path to replacement bytes). */
class OverridingDemoDataSource(
    private val real: DemoDataSource,
    private val overrides: Map<String, ByteArray>,
) : DemoDataSource {
    override fun read(path: String): ByteArray = overrides[path] ?: real.read(path)
}

/** Records the thread that read each file. */
class RecordingDemoDataSource(private val real: DemoDataSource) : DemoDataSource {
    val threads = CopyOnWriteArrayList<String>()
    override fun read(path: String): ByteArray {
        threads += Thread.currentThread().name
        return real.read(path)
    }
}

/** Records the thread of each normalise call. */
class RecordingNormaliser(private val real: PhoneNumberNormaliser) : PhoneNumberNormaliser {
    val threads = CopyOnWriteArrayList<String>()
    override fun normalise(raw: String?): String? {
        threads += Thread.currentThread().name
        return real.normalise(raw)
    }
}

/** Row count of every table. */
suspend fun CallReadyDatabase.rowCounts(): Map<String, Long> = useReaderConnection { connection ->
    DemoDataTesting.TABLES.associateWith { table ->
        connection.usePrepared("SELECT COUNT(*) FROM $table") { it.step(); it.getLong(0) }
    }
}

/** Single-column query results as text (null for SQL NULL). */
suspend fun CallReadyDatabase.textColumn(sql: String): List<String?> = useReaderConnection { connection ->
    connection.usePrepared(sql) { statement ->
        buildList { while (statement.step()) add(if (statement.isNull(0)) null else statement.getText(0)) }
    }
}

/** A single number from a query such as `SELECT COUNT(*) ...`. */
suspend fun CallReadyDatabase.longValue(sql: String): Long = useReaderConnection { connection ->
    connection.usePrepared(sql) { it.step(); it.getLong(0) }
}

/**
 * Every row of every table, every column as text, in rowid order. Two equal dumps mean the
 * database content is identical, ids included.
 */
suspend fun CallReadyDatabase.dump(): Map<String, List<List<String?>>> = useReaderConnection { connection ->
    DemoDataTesting.TABLES.associateWith { table ->
        connection.usePrepared("SELECT * FROM $table ORDER BY rowid") { statement ->
            buildList {
                while (statement.step()) {
                    add((0 until statement.getColumnCount()).map { i -> if (statement.isNull(i)) null else statement.getText(i) })
                }
            }
        }
    }
}

/** Ids of the synced (non-demo) rows inserted by [insertSyncedGraph]. */
data class SyncedGraph(
    val applicationId: String,
    val contactId: String,
    val phoneNumberId: String,
    val callLogId: String,
    val unlinkedCallLogId: String,
)

/**
 * What a sync and the after-call form would leave: a synced live application with a contact, a
 * phone number, a prep card, a linked document and a linked meeting; an outbox note naming that
 * application and one naming none; and the sync-state row. Its number is one the demo set does
 * not use.
 */
suspend fun CallReadyDatabase.insertSyncedGraph(): SyncedGraph {
    val application = TestData.application(roleTitle = "Synced Role (test)", status = ApplicationStatus.INTERVIEW)
    applicationDao().upsertAll(listOf(application))
    val contact = TestData.contact(application.id, name = "Synced Contact (test)")
    contactDao().upsertAll(listOf(contact))
    val number = TestData.phoneNumber(contact.id, TestData.MOBILE_5)
    phoneNumberDao().upsertAll(listOf(number))
    prepCardDao().upsert(TestData.prepCard(application.id))
    linkedDocumentDao().insertAll(listOf(TestData.linkedDocument(application.id)))
    linkedMeetingDao().insertAll(listOf(TestData.linkedMeeting(application.id)))
    val note = TestData.callLog(application.id, e164 = TestData.MOBILE_5)
    callLogDao().insert(note)
    val unlinkedNote = TestData.callLog(e164 = null)
    callLogDao().insert(unlinkedNote)
    syncStateDao().upsert(TestData.syncState())
    return SyncedGraph(application.id, contact.id, number.id, note.id, unlinkedNote.id)
}
