package au.com.callready.di

import android.util.Log
import au.com.callready.data.sync.DefaultOutboxRetryRunner
import au.com.callready.data.sync.DefaultSyncRepository
import au.com.callready.data.sync.OutboxNoteSender
import au.com.callready.data.sync.OutboxRetryRunner
import au.com.callready.data.sync.SyncCoordinator
import au.com.callready.data.sync.SyncRepository
import au.com.callready.data.sync.SyncSessionLifecycle
import au.com.callready.data.sync.SyncWorkScheduler
import au.com.callready.data.sync.UnconfiguredOutboxNoteSender
import au.com.callready.data.sync.WorkManagerSyncScheduler
import dagger.Binds
import dagger.Module
import dagger.Provides
import dagger.hilt.InstallIn
import dagger.hilt.components.SingletonComponent
import javax.inject.Qualifier
import javax.inject.Singleton
import kotlinx.coroutines.CoroutineExceptionHandler
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob

/** Process-wide [CoroutineScope] for lifecycle-triggered background sync triggers. */
@Qualifier
@Retention(AnnotationRetention.BINARY)
annotation class ApplicationScope

/** Hilt bindings for cache sync, outbox retry engine, WorkManager scheduler and app scope. */
@Module
@InstallIn(SingletonComponent::class)
abstract class SyncModule {

    @Binds
    abstract fun bindSyncRepository(impl: DefaultSyncRepository): SyncRepository

    @Binds
    abstract fun bindOutboxRetryRunner(impl: DefaultOutboxRetryRunner): OutboxRetryRunner

    @Binds
    abstract fun bindOutboxNoteSender(impl: UnconfiguredOutboxNoteSender): OutboxNoteSender

    @Binds
    abstract fun bindSyncWorkScheduler(impl: WorkManagerSyncScheduler): SyncWorkScheduler

    @Binds
    abstract fun bindSyncSessionLifecycle(impl: SyncCoordinator): SyncSessionLifecycle

    companion object {
        @Provides
        @Singleton
        @ApplicationScope
        fun provideApplicationScope(): CoroutineScope {
            val exceptionHandler = CoroutineExceptionHandler { _, throwable ->
                try {
                    Log.w("ApplicationScope", "Uncaught coroutine failure: ${throwable::class.java.simpleName}")
                } catch (_: Throwable) {
                    // Plain-JVM unit tests without Robolectric stub out android.util.Log.
                }
            }
            return CoroutineScope(SupervisorJob() + Dispatchers.Default + exceptionHandler)
        }
    }
}
