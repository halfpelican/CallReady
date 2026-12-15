package au.com.callready.di

import au.com.callready.data.appinfo.AppInfoRepository
import au.com.callready.data.appinfo.BuildConfigAppInfoRepository
import au.com.callready.data.applications.ApplicationRepository
import au.com.callready.data.applications.RoomApplicationRepository
import au.com.callready.data.auth.AuthRepository
import au.com.callready.data.auth.DefaultAuthRepository
import au.com.callready.data.caller.CallerMatcher
import au.com.callready.data.caller.LocalCallerMatcher
import au.com.callready.data.demo.DemoDataRepository
import au.com.callready.data.demo.RoomDemoDataRepository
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

    /** Incoming-call matching over the local database (S1-3). Used by the screening service (S5-3). */
    @Binds
    abstract fun bindCallerMatcher(impl: LocalCallerMatcher): CallerMatcher

    /** Loads and clears the bundled demo set (S1-5). Used by demo mode on the phone (S4-5). */
    @Binds
    abstract fun bindDemoDataRepository(impl: RoomDemoDataRepository): DemoDataRepository

    /** Device-token sign-in, sign-out and rejection handling (CR-06, S4-2). */
    @Binds
    abstract fun bindAuthRepository(impl: DefaultAuthRepository): AuthRepository

    /** Read-only applications list and detail queries over the Room cache (CR-01, S4-4). */
    @Binds
    abstract fun bindApplicationRepository(impl: RoomApplicationRepository): ApplicationRepository
}
