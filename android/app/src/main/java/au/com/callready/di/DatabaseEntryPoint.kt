package au.com.callready.di

import au.com.callready.data.local.CallReadyDatabase
import au.com.callready.data.local.ReadTransactionRunner
import au.com.callready.data.local.WriteTransactionRunner
import au.com.callready.data.local.dao.ApplicationDao
import au.com.callready.data.local.dao.CallLogDao
import au.com.callready.data.local.dao.ContactDao
import au.com.callready.data.local.dao.LinkedDocumentDao
import au.com.callready.data.local.dao.LinkedMeetingDao
import au.com.callready.data.local.dao.PhoneNumberDao
import au.com.callready.data.local.dao.PrepCardDao
import au.com.callready.data.local.dao.SyncStateDao
import dagger.hilt.EntryPoint
import dagger.hilt.InstallIn
import dagger.hilt.components.SingletonComponent

/**
 * Exposes the database bindings from the app's singleton component.
 *
 * Dagger only checks bindings that something requests. Until repositories inject the DAOs, this
 * entry point is that request: the build fails if any binding below cannot be satisfied, and
 * DatabaseModuleTest fetches every one from the real application graph at run time.
 *
 * Production code should use constructor injection, not this entry point.
 */
@EntryPoint
@InstallIn(SingletonComponent::class)
interface DatabaseEntryPoint {
    fun database(): CallReadyDatabase
    fun readTransactionRunner(): ReadTransactionRunner
    fun writeTransactionRunner(): WriteTransactionRunner
    fun applicationDao(): ApplicationDao
    fun contactDao(): ContactDao
    fun phoneNumberDao(): PhoneNumberDao
    fun prepCardDao(): PrepCardDao
    fun linkedDocumentDao(): LinkedDocumentDao
    fun linkedMeetingDao(): LinkedMeetingDao
    fun callLogDao(): CallLogDao
    fun syncStateDao(): SyncStateDao
}
