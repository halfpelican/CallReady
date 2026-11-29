package au.com.callready.di

import au.com.callready.data.demo.AssetDemoDataSource
import au.com.callready.data.demo.DemoDataSource
import dagger.Binds
import dagger.Module
import dagger.hilt.InstallIn
import dagger.hilt.components.SingletonComponent

/** Demo mode (F6): the demo files are read from the APK's assets. */
@Module
@InstallIn(SingletonComponent::class)
abstract class DemoDataModule {

    @Binds
    abstract fun bindDemoDataSource(impl: AssetDemoDataSource): DemoDataSource
}
