package au.com.callready.di

import au.com.callready.data.appinfo.AppInfoRepository
import au.com.callready.data.appinfo.BuildConfigAppInfoRepository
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
}
