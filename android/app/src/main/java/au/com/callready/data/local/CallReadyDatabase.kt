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
import au.com.callready.data.local.dao.MatchScoreDao
import au.com.callready.data.local.dao.PhoneNumberDao
import au.com.callready.data.local.dao.PrepCardDao
import au.com.callready.data.local.dao.SnapshotDao
import au.com.callready.data.local.entity.ApplicationEntity
import au.com.callready.data.local.entity.CallLogEntity
import au.com.callready.data.local.entity.ContactEntity
import au.com.callready.data.local.entity.MatchScoreEntity
import au.com.callready.data.local.entity.PhoneNumberEntity
import au.com.callready.data.local.entity.PrepCardEntity
import au.com.callready.data.local.entity.SnapshotEntity

/**
 * The on-phone source of truth (SPEC section 3 "Data", section 6). Room 3 (`androidx.room3`).
 *
 * The exported schema for each version is written to `android/app/schemas/` and committed, so
 * migrations can be written and tested from v0.1 on (P-5). Until then the database is built with
 * destructive migration (see DatabaseModule).
 *
 * Room's built-in enum converter (which stores `name()`) is switched off, so every enum column
 * must go through [EnumConverters] and its stable stored value.
 */
@Database(
    entities = [
        ApplicationEntity::class,
        SnapshotEntity::class,
        ContactEntity::class,
        PhoneNumberEntity::class,
        PrepCardEntity::class,
        CallLogEntity::class,
        MatchScoreEntity::class,
    ],
    version = 1,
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
    abstract fun snapshotDao(): SnapshotDao
    abstract fun contactDao(): ContactDao
    abstract fun phoneNumberDao(): PhoneNumberDao
    abstract fun prepCardDao(): PrepCardDao
    abstract fun callLogDao(): CallLogDao
    abstract fun matchScoreDao(): MatchScoreDao

    companion object {
        /** File name in the app's databases directory. `*.db` is git-ignored. */
        const val FILE_NAME: String = "callready.db"
    }
}
