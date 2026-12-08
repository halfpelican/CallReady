package au.com.callready.data.local

import androidx.room3.BuiltInColumnTypeConverters
import androidx.room3.ColumnTypeConverters
import androidx.room3.Database
import androidx.room3.RoomDatabase
import au.com.callready.data.local.converter.EnumConverters
import au.com.callready.data.local.converter.StringListConverter
import au.com.callready.data.local.converter.TimeConverters
import au.com.callready.data.local.dao.ApplicationDao
import au.com.callready.data.local.dao.CallLogDao
import au.com.callready.data.local.dao.ContactDao
import au.com.callready.data.local.dao.LinkedDocumentDao
import au.com.callready.data.local.dao.LinkedMeetingDao
import au.com.callready.data.local.dao.PhoneNumberDao
import au.com.callready.data.local.dao.PrepCardDao
import au.com.callready.data.local.dao.SyncStateDao
import au.com.callready.data.local.entity.ApplicationEntity
import au.com.callready.data.local.entity.CallLogEntity
import au.com.callready.data.local.entity.ContactEntity
import au.com.callready.data.local.entity.LinkedDocumentEntity
import au.com.callready.data.local.entity.LinkedMeetingEntity
import au.com.callready.data.local.entity.PhoneNumberEntity
import au.com.callready.data.local.entity.PrepCardEntity
import au.com.callready.data.local.entity.SyncStateEntity

/**
 * The phone's database: a read cache of the server plus an outbox (SPEC section 7; C-12). Room 3
 * (`androidx.room3`).
 *
 * - The cache: `application`, `contact`, `phone_number`, `prep_card`, `linked_document` and
 *   `linked_meeting`, keyed by the server's ids as text (demo rows by `demo:` ids). The server is
 *   the source of truth; only the sync, sign-out and the demo loader write these tables.
 * - The outbox: `call_log`, after-call notes not yet accepted by the server.
 * - `sync_state`: when the last sync succeeded.
 *
 * Version 2 is S4-1's schema. Version 1 (S1-2) had local numeric ids and the Snapshot and
 * MatchScore tables, which C-12 removed. The exported schema for each version is written to
 * `android/app/schemas/` and committed. There is no migration from 1 to 2: the database is built
 * with destructive migration (see DatabaseModule), which C-12 accepts while nothing real is on any
 * phone. S6-4b protects the outbox from that before the after-call form is used on the real phone.
 *
 * Room's built-in enum converter (which stores `name()`) is switched off, so every enum column
 * must go through [EnumConverters] and its stable stored value.
 */
@Database(
    entities = [
        ApplicationEntity::class,
        ContactEntity::class,
        PhoneNumberEntity::class,
        PrepCardEntity::class,
        LinkedDocumentEntity::class,
        LinkedMeetingEntity::class,
        CallLogEntity::class,
        SyncStateEntity::class,
    ],
    version = 2,
    exportSchema = true,
)
@ColumnTypeConverters(
    TimeConverters::class,
    EnumConverters::class,
    StringListConverter::class,
    builtInColumnTypeConverters = BuiltInColumnTypeConverters(
        enums = BuiltInColumnTypeConverters.State.DISABLED,
    ),
)
abstract class CallReadyDatabase : RoomDatabase() {
    abstract fun applicationDao(): ApplicationDao
    abstract fun contactDao(): ContactDao
    abstract fun phoneNumberDao(): PhoneNumberDao
    abstract fun prepCardDao(): PrepCardDao
    abstract fun linkedDocumentDao(): LinkedDocumentDao
    abstract fun linkedMeetingDao(): LinkedMeetingDao
    abstract fun callLogDao(): CallLogDao
    abstract fun syncStateDao(): SyncStateDao

    companion object {
        /** File name in the app's databases directory. `*.db` is git-ignored. */
        const val FILE_NAME: String = "callready.db"
    }
}
