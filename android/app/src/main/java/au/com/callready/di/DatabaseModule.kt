package au.com.callready.di

import android.content.Context
import androidx.room3.Room
import androidx.sqlite.driver.AndroidSQLiteDriver
import au.com.callready.data.local.CallReadyDatabase
import au.com.callready.data.local.dao.ApplicationDao
import au.com.callready.data.local.dao.CallLogDao
import au.com.callready.data.local.dao.ContactDao
import au.com.callready.data.local.dao.MatchScoreDao
import au.com.callready.data.local.dao.PhoneNumberDao
import au.com.callready.data.local.dao.PrepCardDao
import au.com.callready.data.local.dao.SnapshotDao
import dagger.Module
import dagger.Provides
import dagger.hilt.InstallIn
import dagger.hilt.android.qualifiers.ApplicationContext
import dagger.hilt.components.SingletonComponent
import javax.inject.Singleton

/**
 * Local database graph: one [CallReadyDatabase] for the process, and its DAOs.
 *
 * Building the database is cheap: Room opens the file on the first query, not here, and nothing
 * is built until something injects it. Application.onCreate does not touch it.
 */
@Module
@InstallIn(SingletonComponent::class)
object DatabaseModule {

    @Provides
    @Singleton
    fun provideDatabase(@ApplicationContext context: Context): CallReadyDatabase =
        Room.databaseBuilder<CallReadyDatabase>(context, CallReadyDatabase.FILE_NAME)
            .setDriver(AndroidSQLiteDriver())
            // Acceptable before v0.1 (CLAUDE.md): a schema change wipes local data. Replace with
            // real migrations once v0.1 is tagged (P-5).
            .fallbackToDestructiveMigration(dropAllTables = true)
            .build()

    @Provides
    @Singleton
    fun provideApplicationDao(database: CallReadyDatabase): ApplicationDao = database.applicationDao()

    @Provides
    @Singleton
    fun provideSnapshotDao(database: CallReadyDatabase): SnapshotDao = database.snapshotDao()

    @Provides
    @Singleton
    fun provideContactDao(database: CallReadyDatabase): ContactDao = database.contactDao()

    @Provides
    @Singleton
    fun providePhoneNumberDao(database: CallReadyDatabase): PhoneNumberDao = database.phoneNumberDao()

    @Provides
    @Singleton
    fun providePrepCardDao(database: CallReadyDatabase): PrepCardDao = database.prepCardDao()

    @Provides
    @Singleton
    fun provideCallLogDao(database: CallReadyDatabase): CallLogDao = database.callLogDao()

    @Provides
    @Singleton
    fun provideMatchScoreDao(database: CallReadyDatabase): MatchScoreDao = database.matchScoreDao()
}
