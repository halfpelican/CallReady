package au.com.callready.di

import android.content.Context
import androidx.room3.Room
import androidx.sqlite.driver.AndroidSQLiteDriver
import au.com.callready.data.local.CallReadyDatabase
import au.com.callready.data.local.ReadTransactionRunner
import au.com.callready.data.local.RoomReadTransactionRunner
import au.com.callready.data.local.RoomWriteTransactionRunner
import au.com.callready.data.local.WriteTransactionRunner
import au.com.callready.data.local.dao.ApplicationDao
import au.com.callready.data.local.dao.CallLogDao
import au.com.callready.data.local.dao.ContactDao
import au.com.callready.data.local.dao.LinkedDocumentDao
import au.com.callready.data.local.dao.LinkedMeetingDao
import au.com.callready.data.local.dao.PhoneNumberDao
import au.com.callready.data.local.dao.PrepCardDao
import au.com.callready.data.local.dao.SyncStateDao
import dagger.Module
import dagger.Provides
import dagger.hilt.InstallIn
import dagger.hilt.android.qualifiers.ApplicationContext
import dagger.hilt.components.SingletonComponent
import javax.inject.Singleton

/**
 * Local database graph: one [CallReadyDatabase] for the process, its DAOs, and the read
 * transactions the caller matcher runs its queries in.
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
            // A schema change wipes the database. Acceptable while nothing real is on any phone:
            // the cache is pulled again by the next sync (C-12). The outbox is the exception, and
            // S6-4b gives it a tested migration or turns this off before the after-call form is
            // used on the real phone. Every table gets real migrations once v0.1 is tagged.
            .fallbackToDestructiveMigration(dropAllTables = true)
            .build()

    @Provides
    @Singleton
    fun provideReadTransactionRunner(database: CallReadyDatabase): ReadTransactionRunner =
        RoomReadTransactionRunner(database)

    @Provides
    @Singleton
    fun provideWriteTransactionRunner(database: CallReadyDatabase): WriteTransactionRunner =
        RoomWriteTransactionRunner(database)

    @Provides
    @Singleton
    fun provideApplicationDao(database: CallReadyDatabase): ApplicationDao = database.applicationDao()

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
    fun provideLinkedDocumentDao(database: CallReadyDatabase): LinkedDocumentDao = database.linkedDocumentDao()

    @Provides
    @Singleton
    fun provideLinkedMeetingDao(database: CallReadyDatabase): LinkedMeetingDao = database.linkedMeetingDao()

    @Provides
    @Singleton
    fun provideCallLogDao(database: CallReadyDatabase): CallLogDao = database.callLogDao()

    @Provides
    @Singleton
    fun provideSyncStateDao(database: CallReadyDatabase): SyncStateDao = database.syncStateDao()
}
