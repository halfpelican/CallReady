package au.com.callready.di

import au.com.callready.data.appinfo.AppInfoRepository
import au.com.callready.data.appinfo.BuildConfigAppInfoRepository
import au.com.callready.data.caller.CallerMatcher
import au.com.callready.data.caller.LocalCallerMatcher
import dagger.Binds
import dagger.Module
import dagger.hilt.InstallIn
import dagger.hilt.components.SingletonComponent

/** Tells Hilt which implementation to inject for each repository interface. */
@Module
@InstallIn(SingletonComponent::class)
abstract class RepositoryModule {

    @Binds
    abstract fun bindAppInfoRepository(impl: BuildConfigAppInfoRepository): AppInfoRepository

    /** Incoming-call matching over the local database (S1-3). Used by the screening service (S4-3). */
    @Binds
    abstract fun bindCallerMatcher(impl: LocalCallerMatcher): CallerMatcher
}
